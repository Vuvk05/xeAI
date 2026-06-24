"""
motor.py
class MotorDriver: dieu khien 2 motor DC qua L298 (ENA/INA/INB cho motor trai,
ENB/INC/IND cho motor phai). Doc pin va PWM duty tu config.

"""
from machine import Pin, PWM

PWM_FREQ = 1000


class MotorDriver(object):
    def __init__(self, config):
        gpio = config.get("gpio")
        self.duty = config.get("params", "motor_pwm", 700)

        # Motor trai (A/B) - dieu khien toc do bang ENA, huong bang INA/INB
        self.ena = PWM(Pin(gpio["ena"]), freq=PWM_FREQ)
        self.ena.duty(0)
        self.ina = Pin(gpio["ina"], Pin.OUT)
        self.inb = Pin(gpio["inb"], Pin.OUT)

        # Motor phai (C/D) - dieu khien toc do bang ENB, huong bang INC/IND
        self.enb = PWM(Pin(gpio["enb"]), freq=PWM_FREQ)
        self.enb.duty(0)
        self.inc = Pin(gpio["inc"], Pin.OUT)
        self.ind = Pin(gpio["ind"], Pin.OUT)

        self.stop()

    def reload_duty(self, config):
        self.duty = config.get("params", "motor_pwm", 700)

    # ---- dieu khien tung ben ----
    # NOTE: neu xe rieng tay tro thanh "re trai thuc te" khi bam "re phai"
    # (va nguoc lai) ma GPIO da noi DUNG theo config/so do -> nguyen nhan la
    # 1 ben dong co DC bi dau nguoc cuc (2 day OUT cam doi cho). Sua bang
    # cach dao gia tri logic INA/INB (hoac INC/IND) cho dung BEN BI SAI,
    # khong sua ca 2 ben (sua ca 2 se khong giai quyet duoc gi vi turn_left/
    # turn_right luon dung 2 ben nguoc nhau).
    # Doi MOTOR_A_INVERTED = True neu xac dinh motor trai (A) la ben bi dao.
    MOTOR_A_INVERTED = False

    def _left(self, direction):
        # direction: 1 = tien, -1 = lui, 0 = dung (thang/khong cap PWM)
        if self.MOTOR_A_INVERTED:
            direction = -direction if direction != 0 else 0
        if direction == 1:
            self.ina.value(1)
            self.inb.value(0)
            self.ena.duty(self.duty)
        elif direction == -1:
            self.ina.value(0)
            self.inb.value(1)
            self.ena.duty(self.duty)
        else:
            self.ina.value(0)
            self.inb.value(0)
            self.ena.duty(0)

    # Doi MOTOR_B_INVERTED = True neu xac dinh motor phai (B) la ben bi dao.
    MOTOR_B_INVERTED = False

    def _right(self, direction):
        if self.MOTOR_B_INVERTED:
            direction = -direction if direction != 0 else 0
        if direction == 1:
            self.inc.value(1)
            self.ind.value(0)
            self.enb.duty(self.duty)
        elif direction == -1:
            self.inc.value(0)
            self.ind.value(1)
            self.enb.duty(self.duty)
        else:
            self.inc.value(0)
            self.ind.value(0)
            self.enb.duty(0)

    # ---- lenh cap cao ----
    def forward(self):
        self._left(1)
        self._right(1)

    def backward(self):
        self._left(-1)
        self._right(-1)

    def turn_left(self):
        # quay tai cho: trai lui, phai tien
        self._left(-1)
        self._right(1)

    def turn_right(self):
        # quay tai cho: trai tien, phai lui
        self._left(1)
        self._right(-1)

    def stop(self):
        self._left(0)
        self._right(0)

    def execute(self, command):
        """command: 'forward' | 'backward' | 'left' | 'right' | 'stop'"""
        if command == "forward":
            self.forward()
        elif command == "backward":
            self.backward()
        elif command == "left":
            self.turn_left()
        elif command == "right":
            self.turn_right()
        else:
            self.stop()
