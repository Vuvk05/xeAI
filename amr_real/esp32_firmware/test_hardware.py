"""
test_hardware.py
Script test DOC LAP, chay truc tiep tren ESP32 qua REPL (KHONG dung WiFi/
WebSocket/state_machine), de xac dinh servo va cam bien hoat dong dung
hay khong, truoc khi nghi den loi logic phan mem.

Cach dung:
  1. Copy file nay len ESP32 (mpremote connect /dev/ttyUSB0 cp test_hardware.py :test_hardware.py)
     hoac mo REPL roi copy-paste tung doan.
  2. Trong REPL: import test_hardware  (hoac exec(open('test_hardware.py').read()))
  3. Doc ket qua in ra. So sanh voi mong doi o moi buoc.

DEBUG servo khong quay du da co nguon 5V on dinh + GND chung + Signal
dung GPIO: doi GPIO_SERVO sang 1 chan khac (vd 13 hoac 4) de loai tru kha
nang GPIO15 (strapping pin tren ESP32) co van de dac thu o board cu the.
"""
import time
from machine import Pin, PWM, time_pulse_us

# ----- Doi gia tri nay cho dung config.json dang dung tren board -----
GPIO_SERVO = 13   # << doi thanh 13 (hoac 4, 16, 17) de test loai tru GPIO15
GPIO_TRIG  = 18
GPIO_ECHO  = 19
# -----------------------------------------------------------------------


def angle_to_duty_u16(angle):
    pulse_ms = 0.5 + (angle / 180.0) * 2.0
    return int((pulse_ms / 20.0) * 65535)


print("=== TEST SERVO (GPIO {}) ===".format(GPIO_SERVO))
print("Servo se quay: 30 -> 90 -> 150 -> 90, moi goc dung 1 giay.")
print("QUAN SAT bang mat: servo co thuc su xoay khong?")
servo_pwm = PWM(Pin(GPIO_SERVO), freq=50)
for angle in (30, 90, 150, 90):
    duty = angle_to_duty_u16(angle)
    print("  -> goc={}  duty_u16={}".format(angle, duty))
    servo_pwm.duty_u16(duty)
    time.sleep(1)
servo_pwm.deinit()
print("Servo test xong. Neu KHONG thay servo nhich chut nao -> kiem tra:")
print("  - Day Signal servo co thuc su cam vao GPIO {} khong (do lai bang VOM/quan sat tan)".format(GPIO_SERVO))
print("  - Servo co duoc cap nguon 5V rieng du dong khong (KHONG lay tu chan 3V3 ESP32)")
print("  - GND servo va GND ESP32 co noi chung khong (rat quan trong, thieu se khong chay)")
print()

print("=== TEST ULTRASONIC SFR05/HC-SR04 (Trig={}, Echo={}) ===".format(GPIO_TRIG, GPIO_ECHO))
trig = Pin(GPIO_TRIG, Pin.OUT)
echo = Pin(GPIO_ECHO, Pin.IN)
trig.value(0)
time.sleep_ms(100)

US_TO_CM = 1 / 58.0
TIMEOUT_US = 30000

for i in range(10):
    trig.value(0)
    time.sleep_us(2)
    trig.value(1)
    time.sleep_us(10)
    trig.value(0)
    try:
        duration = time_pulse_us(echo, 1, TIMEOUT_US)
    except OSError as e:
        print("  lan {}: OSError -> {} (Echo khong nhan duoc xung HIGH -> kiem tra day/nguon)".format(i, e))
        duration = None
    if duration is None:
        pass
    elif duration < 0:
        print("  lan {}: duration<0 (timeout, khong co echo) -> {}".format(i, duration))
    else:
        dist = duration * US_TO_CM
        print("  lan {}: {:.1f} cm".format(i, dist))
    time.sleep_ms(200)

print()
print("Neu TAT CA lan deu bao 'OSError' hoac 'timeout':")
print("  - Kiem tra SFR05 co cap nguon 5V (VCC) chua - thieu nguon se khong bao gio co Echo")
print("  - Kiem tra day Echo dung GPIO {} , Trig dung GPIO {} (khong bi cam doi cho)".format(GPIO_ECHO, GPIO_TRIG))
print("  - Neu SFR05/HC-SR04 dung 5V loi logic cho Echo, ESP32 chi chiu 3.3V o input")
print("    -> nen co cau phan ap (dien tro keo xuong hoac IC chia ap) cho day Echo")
print("    -> neu dau truc tiep 5V vao GPIO Echo co the da LAM HONG GPIO do tren ESP32!")
print("Neu khoang cach luon ra mot so RAT NHO/0 hoac am bat thuong, kiem tra cap nguon co du dong khong.")
