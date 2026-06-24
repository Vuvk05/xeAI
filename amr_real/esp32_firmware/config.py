"""
config.py
Quan ly cau hinh luu tren flash (config.json).
Doc luc boot, co gia tri mac dinh neu file chua ton tai (tu sinh lan dau).
Pin mac dinh theo so do dau noi (README):
  Trig=16, Echo=17, Servo=14
  L298: ENA=27, INA=26, INB=25, ENB=13, INC=33, IND=32
"""
import ujson as json

CONFIG_FILE = "config.json"

DEFAULT_CONFIG = {
    "wifi": {
        "ap_ssid": "AMR-Robot",
        "ap_password": "12345678",
        "sta_ssid": "",
        "sta_password": "",
        "static_ip": "",      # de trong -> dung DHCP
        "static_subnet": "",
        "static_gateway": "",
        "connect_timeout_s": 30,
        "fallback_ap_timeout_s": 30,
    },
    "gpio": {
        "trig": 18,
        "echo": 19,
        "servo": 15,
        # FIX (re trai/phai bi dao): thuc te OUTA/OUTB (L298) noi ra banh
        # PHAI, OUTC/OUTD noi ra banh TRAI - nguoc voi gia dinh ban dau
        # (ena/ina/inb = "motor trai", enb/inc/ind = "motor phai" trong
        # motor.py). Doi cho 2 cap GPIO duoi day (KHONG dau lai day dien)
        # de "motor trai" trong code tro dung GPIO dang noi banh trai thuc.
        # Truoc day (sai): ena=32, ina=14, inb=27, enb=33, inc=26, ind=25
        "ena": 33,
        "ina": 26,
        "inb": 25,
        "enb": 32,
        "inc": 14,
        "ind": 27,
    },
    "params": {
        "obstacle_threshold_cm": 20,
        "cell_travel_ms": 2000,
        "turn90_ms": 350,
        "turn180_ms": 700,
        "motor_pwm": 700,        # 0..1023 (duty_u10)
        "servo_angle_left": 150,
        "servo_angle_center": 90,
        "servo_angle_right": 30,
    },
}


def _deep_merge(default, loaded):
    """Merge loaded dict into default dict (keep default keys missing in loaded)."""
    result = dict(default)
    for key, value in default.items():
        if isinstance(value, dict) and isinstance(loaded.get(key), dict):
            result[key] = _deep_merge(value, loaded[key])
        elif key in loaded:
            result[key] = loaded[key]
    return result


class Config(object):
    def __init__(self, path=CONFIG_FILE):
        self.path = path
        self.data = {}
        self.load()

    def load(self):
        try:
            with open(self.path, "r") as f:
                loaded = json.load(f)
            self.data = _deep_merge(DEFAULT_CONFIG, loaded)
        except (OSError, ValueError):
            # file khong ton tai hoac loi -> dung mac dinh va tu sinh file
            self.data = json.loads(json.dumps(DEFAULT_CONFIG))
            self.save()
        return self.data

    def save(self):
        try:
            with open(self.path, "w") as f:
                json.dump(self.data, f)
            return True
        except OSError as e:
            print("Config save error:", e)
            return False

    def get(self, section, key=None, default=None):
        sec = self.data.get(section, {})
        if key is None:
            return sec
        return sec.get(key, default)

    def update(self, section, updates):
        """Update mot section voi dict updates (shallow merge)."""
        if section not in self.data:
            self.data[section] = {}
        self.data[section].update(updates)
        return self.save()

    def to_dict(self):
        return self.data
