"""
network/conn_store.py
Luu/doc IP STA cuoi cung ma desktop app da ket noi thanh cong, de lan
khoi dong sau co the thu lai dia chi do truoc (thay vi luon mac dinh
ve IP AP 192.168.4.1 - day la nguyen nhan loi "khong ket noi duoc sau
khi ESP32 da chuyen sang STA_MODE va tat AP").

File duoc luu canh main.py (desktop_app/last_connection.json), khong
anh huong gi den firmware/config tren ESP32.
"""
import json
import os

_STORE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "last_connection.json",
)


def load_last_url():
    """Tra ve url WS da luu lan truoc (str) hoac None neu chua co/loi."""
    try:
        with open(_STORE_PATH, "r") as f:
            data = json.load(f)
        url = data.get("ws_url")
        if isinstance(url, str) and url.startswith("ws://"):
            return url
    except (OSError, ValueError):
        pass
    return None


def save_last_url(url):
    """Luu url WS hien tai (vd sau khi nhan wifi_connected) xuong dia."""
    try:
        with open(_STORE_PATH, "w") as f:
            json.dump({"ws_url": url}, f)
        return True
    except OSError as e:
        print("conn_store save error:", e)
        return False
