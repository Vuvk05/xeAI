"""
network/ws_client.py
WebSocket client chay tren thread rieng, dung thu vien websocket-client.
Cung cap:
  - send(dict): day lenh JSON vao queue, gui khong block main thread (pygame
    loop khong duoc block boi I/O mang).
  - on_event(callback): dang ky callback(event_name:str, data:dict) duoc
    goi moi khi nhan duoc message tu ESP32. Callback duoc goi tu thread
    WS, nen application.py phai tu dam bao thread-safety khi cap nhat
    state dung chia se voi main thread (dung Queue de truyen ve main loop).
  - tu dong reconnect khi mat ket noi (cau hinh duoc so lan retry/khoang
    cach), vi day la ket noi qua WiFi co the chap chon.
"""
import json
import queue
import threading
import time

try:
    import websocket  # tu package websocket-client
except ImportError:
    websocket = None


class WSClient(object):
    def __init__(self, url="ws://192.168.4.1:81/", reconnect_interval_s=2.0):
        self.url = url
        self.reconnect_interval_s = reconnect_interval_s
        self._ws = None
        self._send_queue = queue.Queue()
        self._event_queue = queue.Queue()  # (event_name, data) -> doc tu main loop
        self._running = False
        self._connected = False
        self._thread = None
        self._sender_thread = None
        self._event_callbacks = []

    # ------------------------------------------------------------
    # API cong khai
    # ------------------------------------------------------------
    def start(self):
        if websocket is None:
            raise RuntimeError(
                "Thieu thu vien websocket-client. Chay: pip install websocket-client"
            )
        self._running = True
        self._thread = threading.Thread(target=self._run_forever, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass

    def set_url(self, url):
        """Doi dia chi WS (vd sau khi ESP32 chuyen sang STA voi IP moi).
        Se dong ket noi hien tai, vong lap reconnect se tu noi lai dia
        chi moi."""
        self.url = url
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass

    def send(self, payload):
        """payload: dict -> day vao queue de gui di (non-blocking)."""
        self._send_queue.put(payload)

    def is_connected(self):
        return self._connected

    def on_event(self, callback):
        """callback(event_name:str, data:dict). Co the dang ky nhieu."""
        self._event_callbacks.append(callback)

    def poll_events(self, max_events=50):
        """
        Goi tu main loop (pygame) moi frame de lay cac event da nhan duoc
        tu thread WS, xu ly an toan tren main thread. Tra ve list[(event,data)].
        """
        events = []
        for _ in range(max_events):
            try:
                events.append(self._event_queue.get_nowait())
            except queue.Empty:
                break
        return events

    # ------------------------------------------------------------
    # Noi bo
    # ------------------------------------------------------------
    def _run_forever(self):
        while self._running:
            try:
                self._connect_and_listen()
            except Exception as e:
                print("WSClient error:", e)
            self._connected = False
            if not self._running:
                break
            time.sleep(self.reconnect_interval_s)

    def _connect_and_listen(self):
        ws = websocket.WebSocketApp(
            self.url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
        )
        self._ws = ws
        # run_forever block thread nay (khong phai main thread) cho toi khi
        # dong ket noi; ping de phat hien mat ket noi nhanh hon
        ws.run_forever(ping_interval=10, ping_timeout=5)

    def _on_open(self, ws):
        print("WS connected:", self.url)
        self._connected = True
        # khoi dong thread rieng de gui queue (tranh block on_message)
        self._sender_thread = threading.Thread(
            target=self._sender_loop, args=(ws,), daemon=True
        )
        self._sender_thread.start()
        self._event_queue.put(("ws_open", {}))

    def _sender_loop(self, ws):
        while self._running and self._connected:
            try:
                payload = self._send_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                ws.send(json.dumps(payload))
            except Exception as e:
                print("WS send error:", e)
                break

    def _on_message(self, ws, message):
        try:
            data = json.loads(message)
        except ValueError:
            print("WS invalid JSON:", message)
            return
        event = data.pop("event", "unknown")
        self._event_queue.put((event, data))
        for cb in self._event_callbacks:
            try:
                cb(event, data)
            except Exception as e:
                print("WS event callback error:", e)

    def _on_error(self, ws, error):
        print("WS error:", error)

    def _on_close(self, ws, close_status_code, close_msg):
        print("WS closed:", close_status_code, close_msg)
        self._connected = False
        self._event_queue.put(("ws_closed", {}))
