"""
wifi_manager.py
Quan ly WiFi: AP_MODE -> STA_CONNECTING -> STA_MODE, co fallback ve AP_MODE.

Logic (theo dung mo ta trong tai lieu):
- Luc khoi dong: luon vao AP_MODE truoc (SSID/password mac dinh, doi duoc sau).
- Desktop gui "wifi_connect" {ssid, password} qua WS dang noi o AP.
- Chuyen sang STA_CONNECTING: AP VAN BAT, WS van song de con bao ket qua.
  Cho toi da connect_timeout_s (cau hinh duoc).
    + Thanh cong: gui "wifi_connected" + IP qua WS. Doi ~3s cho desktop nhan,
      roi TAT AP -> chi con STA_MODE.
    + Het timeout khong lay duoc IP: gui "wifi_failed", huy STA, o lai AP_MODE.
- Trong luc dang STA_MODE, neu mat ket noi lien tuc qua fallback_ap_timeout_s,
  tu dong BAT lai AP, TAT STA -> quay ve AP_MODE.
- AP chi tat sau khi da xac nhan STA thanh cong VA da kip bao cho desktop,
  nen kenh lenh (WS) khong bao gio chet nua chung.

State duoc dung boi ws_server de gui thong bao status_changed cho desktop.
"""
import network
import uasyncio as asyncio
import time

STATE_AP = "AP_MODE"
STATE_CONNECTING = "STA_CONNECTING"
STATE_STA = "STA_MODE"


class WifiManager(object):
    def __init__(self, config, on_status_change=None):
        """
        on_status_change: callback(event:str, data:dict) duoc goi de gui
        thong bao qua WebSocket toi desktop (vd "wifi_connected", "wifi_failed").
        Co the la None luc khoi tao som, gan sau bang set_notifier().
        """
        self.config = config
        self.ap = network.WLAN(network.AP_IF)
        self.sta = network.WLAN(network.STA_IF)
        self.state = STATE_AP
        self.notifier = on_status_change
        self._connect_task = None
        self._monitor_task = None
        self._last_connected_time = None

    def set_notifier(self, fn):
        self.notifier = fn

    async def _notify(self, event, data=None):
        if self.notifier:
            try:
                await self.notifier(event, data or {})
            except Exception as e:
                print("notify error:", e)

    # ---------------- AP control ----------------
    def start_ap(self):
        wifi_cfg = self.config.get("wifi")
        self.ap.active(True)
        self.ap.config(
            essid=wifi_cfg["ap_ssid"],
            password=wifi_cfg["ap_password"],
            authmode=network.AUTH_WPA2_PSK if wifi_cfg["ap_password"] else network.AUTH_OPEN,
        )
        print("AP started:", wifi_cfg["ap_ssid"], self.ap.ifconfig())
        self.state = STATE_AP

    def stop_ap(self):
        self.ap.active(False)
        print("AP stopped")

    # ---------------- STA control ----------------
    def _apply_static_ip(self):
        wifi_cfg = self.config.get("wifi")
        ip = wifi_cfg.get("static_ip", "")
        if ip:
            subnet = wifi_cfg.get("static_subnet") or "255.255.255.0"
            gateway = wifi_cfg.get("static_gateway") or ip
            try:
                self.sta.ifconfig((ip, subnet, gateway, gateway))
            except Exception as e:
                print("static ip config error:", e)

    async def connect_sta(self, ssid=None, password=None):
        """
        Bat dau ket noi STA. AP van duoc giu bat trong qua trinh nay.
        Tra ve True neu thanh cong, False neu fail (da fallback AP).
        """
        wifi_cfg = self.config.get("wifi")
        ssid = ssid or wifi_cfg.get("sta_ssid", "")
        password = password if password is not None else wifi_cfg.get("sta_password", "")
        if not ssid:
            await self._notify("wifi_failed", {"reason": "no_ssid"})
            return False

        # huy task connecting cu neu co
        if self._connect_task is not None:
            try:
                self._connect_task.cancel()
            except Exception:
                pass

        self.state = STATE_CONNECTING
        await self._notify("wifi_connecting", {"ssid": ssid})

        self.sta.active(True)
        # neu co static ip, ap dung truoc khi connect (de DHCP khong ghi de)
        use_static = bool(wifi_cfg.get("static_ip"))

        self.sta.disconnect()
        try:
            self.sta.connect(ssid, password)
        except OSError as e:
            print("sta connect error:", e)
            self.sta.active(False)
            self.state = STATE_AP
            await self._notify("wifi_failed", {"reason": "connect_error"})
            return False

        timeout_s = wifi_cfg.get("connect_timeout_s", 30)
        start = time.time()
        connected = False
        while time.time() - start < timeout_s:
            if self.sta.isconnected():
                connected = True
                break
            await asyncio.sleep_ms(300)

        if not connected:
            # het timeout -> huy STA, o lai AP_MODE
            self.sta.disconnect()
            self.sta.active(False)
            self.state = STATE_AP
            await self._notify("wifi_failed", {"reason": "timeout"})
            return False

        if use_static:
            self._apply_static_ip()

        ip = self.sta.ifconfig()[0]
        self.state = STATE_STA
        self._last_connected_time = time.time()
        # gui ket qua qua WS (AP van bat luc nay)
        await self._notify("wifi_connected", {"ip": ip, "ssid": ssid})
        # cho desktop nhan thong bao, roi moi tat AP (giai quyet van de
        # "con ga - qua trung": AP chi tat sau khi STA thanh cong VA da
        # bao cho desktop xong)
        await asyncio.sleep_ms(3000)
        self.stop_ap()
        # bat dau giam sat mat ket noi de fallback
        self._start_monitor()
        return True

    def _start_monitor(self):
        if self._monitor_task is not None:
            try:
                self._monitor_task.cancel()
            except Exception:
                pass
        self._monitor_task = asyncio.create_task(self._monitor_connection())

    async def _monitor_connection(self):
        """Giam sat STA; neu mat ket noi lien tuc qua fallback_ap_timeout_s
        thi tu dong bat lai AP va tat STA."""
        wifi_cfg = self.config.get("wifi")
        disconnected_since = None
        while self.state == STATE_STA:
            await asyncio.sleep_ms(1000)
            if self.sta.isconnected():
                disconnected_since = None
                continue
            if disconnected_since is None:
                disconnected_since = time.time()
            fallback_timeout = self.config.get("wifi", "fallback_ap_timeout_s", 30)
            if time.time() - disconnected_since >= fallback_timeout:
                print("STA mat ket noi qua lau -> fallback AP_MODE")
                self.sta.active(False)
                self.start_ap()
                await self._notify("wifi_fallback_ap", {})
                break

    def status(self):
        info = {"state": self.state}
        if self.state == STATE_STA and self.sta.isconnected():
            info["ip"] = self.sta.ifconfig()[0]
        elif self.state == STATE_AP:
            wifi_cfg = self.config.get("wifi")
            info["ap_ssid"] = wifi_cfg["ap_ssid"]
            info["ap_ip"] = self.ap.ifconfig()[0]
        return info
