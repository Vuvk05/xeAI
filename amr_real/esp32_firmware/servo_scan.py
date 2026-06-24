"""
servo_scan.py
class ServoScanner: dieu khien servo SG90 de quay cam bien sieu am
quet 3 huong: trai / giua (phia truoc) / phai.
Doc pin/goc tu config.
"""
import time
from machine import Pin, PWM

SERVO_FREQ = 50  # SG90 chuan 50Hz


def _angle_to_duty_u16(angle):
    # SG90: 0.5ms (~0 do) -> 2.5ms (~180 do) trong chu ky 20ms
    # duty_u16 = (pulse_ms / 20ms) * 65535
    pulse_ms = 0.5 + (angle / 180.0) * 2.0
    duty = int((pulse_ms / 20.0) * 65535)
    return duty


class ServoScanner(object):
    def __init__(self, config):
        gpio = config.get("gpio")
        self.pwm = PWM(Pin(gpio["servo"]), freq=SERVO_FREQ)
        self.reload_angles(config)
        self.current_angle = self.angle_center
        self.center()

    def reload_angles(self, config):
        self.angle_left = config.get("params", "servo_angle_left", 150)
        self.angle_center = config.get("params", "servo_angle_center", 90)
        self.angle_right = config.get("params", "servo_angle_right", 30)

    def set_angle(self, angle):
        self.pwm.duty_u16(_angle_to_duty_u16(angle))
        self.current_angle = angle

    def center(self):
        self.set_angle(self.angle_center)

    def left(self):
        self.set_angle(self.angle_left)

    def right(self):
        self.set_angle(self.angle_right)

    async def scan_async(self, angle, settle_ms=300):
        """Quay servo den goc va doi on dinh truoc khi cam bien do."""
        import uasyncio as asyncio
        self.set_angle(angle)
        await asyncio.sleep_ms(settle_ms)

    def deinit(self):
        self.pwm.deinit()
