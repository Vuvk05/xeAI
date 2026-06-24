"""
component/actuator.py
Mo rong tu class Actuators rong trong 05.zip. Actuator that su gui lenh
JSON qua WebSocket client (network/ws_client.py) toi ESP32, thay vi dieu
khien motor truc tiep (do la viec cua ESP32/motor.py firmware).

Day la lop "dich" giua logic dieu khien cap cao (state cua tung che do)
va giao thuc JSON cu the gui qua WS - giup core/application.py khong
can biet chi tiet format JSON.
"""


class Actuators(object):
    def __init__(self, ws_client=None):
        self.ws_client = ws_client

    def setClient(self, ws_client):
        self.ws_client = ws_client

    def _send(self, payload):
        if self.ws_client is not None:
            self.ws_client.send(payload)

    # ---------------- Che do thu cong ----------------
    def manualCommand(self, command):
        """command: 'forward' | 'backward' | 'left' | 'right' | 'stop'"""
        self._send({"type": "manual_command", "command": command})

    # ---------------- Che do me cung ----------------
    def mazeStep(self, action, is_last=False):
        """action: 'forward' | 'left' | 'right' | 'backward'"""
        self._send(
            {"type": "maze_step", "step": {"action": action}, "is_last": is_last}
        )

    # ---------------- Dieu khien chung ----------------
    def setMode(self, mode):
        """mode: 'manual' | 'avoid' | 'maze' | 'idle'"""
        self._send({"type": "set_mode", "mode": mode})

    def requestStatus(self):
        self._send({"type": "get_status"})

    def wifiConnect(self, ssid, password):
        self._send({"type": "wifi_connect", "ssid": ssid, "password": password})

    def updateConfig(self, section, data):
        self._send({"type": "update_config", "section": section, "data": data})

    def saveAndReboot(self):
        self._send({"type": "save_and_reboot"})
