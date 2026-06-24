"""
main.py (desktop entrypoint)
Chay desktop app dieu khien robot thuc qua WebSocket.

Cach dung:
    python main.py
    python main.py --url ws://192.168.4.1:81/
    python main.py --url ws://192.168.1.50:81/ --width 1600 --height 900

Mac dinh: thu lai IP STA cuoi cung da ket noi thanh cong (luu trong
last_connection.json canh file nay) neu co; neu chua tung ket noi STA
lan nao thi dung dia chi AP cua ESP32 (ws://192.168.4.1:81/) - dung luc
ESP32 dang o AP_MODE (truoc khi cau hinh WiFi nha qua man hinh Settings).
App van tu dong fallback ve AP IP neu khong ket noi duoc dia chi da luu
sau vai giay (xem Application._check_connect_fallback).
"""
import argparse

from core.application import Application
from network.conn_store import load_last_url

AP_DEFAULT_URL = "ws://192.168.4.1:81/"


class AmrApp(Application):
    def initialize(self):
        print("AMR Robot Desktop App - dang khoi dong WebSocket...")

    def update(self):
        # hook cho logic bo sung moi frame neu can (vd log, auto-save...)
        pass


def parse_args():
    parser = argparse.ArgumentParser(description="AMR Robot Desktop Controller")
    parser.add_argument(
        "--url", default=None,
        help=(
            "Dia chi WebSocket cua ESP32. Khong truyen -> tu dong dung IP "
            "STA da luu lan truoc (neu co), neu khong co thi dung "
            f"{AP_DEFAULT_URL} (AP_MODE)."
        ),
    )
    parser.add_argument("--width", type=int, default=1400, help="Chieu rong cua so")
    parser.add_argument("--height", type=int, default=800, help="Chieu cao cua so")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    if args.url:
        url = args.url
    else:
        url = load_last_url() or AP_DEFAULT_URL
    app = AmrApp(screenSize=[args.width, args.height], ws_url=url, ap_url=AP_DEFAULT_URL)
    app.run()
