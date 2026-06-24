"""
ultrasonic.py
class Ultrasonic: do khoang cach bang cam bien SFR05 (Trig/Echo).
SFR05 tuong tu HC-SR04, dung chung 1 chan Trig kich xung, doc do rong xung Echo.
Doc pin/nguong tu config.
"""
import time
from machine import Pin, time_pulse_us

# Toc do am thanh ~343 m/s -> 1cm khoang 58us (round-trip)
US_TO_CM = 1 / 58.0
TIMEOUT_US = 30000  # ~5m max range, tranh treo lau khi mat tin hieu


class Ultrasonic(object):
    def __init__(self, config):
        gpio = config.get("gpio")
        self.trig = Pin(gpio["trig"], Pin.OUT)
        self.echo = Pin(gpio["echo"], Pin.IN)
        self.trig.value(0)
        self.threshold_cm = config.get("params", "obstacle_threshold_cm", 20)

    def reload_threshold(self, config):
        self.threshold_cm = config.get("params", "obstacle_threshold_cm", 20)

    def distance_cm(self):
        """Tra ve khoang cach (cm) hoac None neu doc loi/timeout."""
        self.trig.value(0)
        time.sleep_us(2)
        self.trig.value(1)
        time.sleep_us(10)
        self.trig.value(0)
        try:
            duration = time_pulse_us(self.echo, 1, TIMEOUT_US)
        except OSError as e:
            # In log de phan biet "khong co vat can" voi "doc cam bien
            # bi loi" (vd day Echo sai/hong, GPIO sai, mat nguon SFR05).
            # Truoc day loi nay bi nuot im lang -> tuong nham la "cam
            # bien khong hoat dong" trong khi thuc ra la luon bao gia
            # "an toan" do doc loi.
            print("Ultrasonic: OSError khi doc Echo ->", e)
            return None
        if duration < 0:
            print("Ultrasonic: timeout (khong nhan duoc xung Echo, "
                  "kiem tra day Trig/Echo va nguon SFR05)")
            return None
        return duration * US_TO_CM

    def has_obstacle(self):
        """True neu phat hien vat can gan hon threshold.

        Luu y: neu cam bien doc loi/timeout lien tuc (xem log "Ultrasonic:
        ..." o tren), ham nay van tra False (coi nhu khong vat can) de
        robot khong bi "dung hinh" vinh vien khi mat cam bien tam thoi -
        nhung loi se duoc IN RA REPL de debug, khong con bi an di nua."""
        d = self.distance_cm()
        if d is None:
            return False
        return d <= self.threshold_cm
