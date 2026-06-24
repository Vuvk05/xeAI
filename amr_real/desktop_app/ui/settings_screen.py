"""
ui/settings_screen.py
Man hinh Settings (pygame).

Sua:
1. Them cot "Gia tri hien tai" ben canh o nhap de nguoi dung biet gia tri dang chay.
2. Them nut "Ket noi WiFi" (wifi tab) de gui lenh wifi_connect -> ho tro chuyen AP->STA.
3. Hien thi trang thai WiFi hien tai (AP_MODE / STA_MODE) ro rang.
4. Them cot "Mac dinh (code)" - gia tri DEFAULT_CONFIG khai bao trong
   esp32_firmware/config.py, doc thang tu source nen luon dong bo voi code.
   Phan biet ro voi cot "Trong flash (ESP32)" - gia tri dang thuc su luu/
   chay tren thiet bi (co the da bi sua qua Settings truoc do va khac voi
   default trong code).
"""
import pygame

from utils.firmware_defaults import load_firmware_defaults

GROUP_WIFI = "wifi"
GROUP_GPIO = "gpio"
GROUP_PARAMS = "params"

GROUPS = [GROUP_WIFI, GROUP_GPIO, GROUP_PARAMS]
GROUP_LABELS = {
    GROUP_WIFI: "WiFi",
    GROUP_GPIO: "GPIO",
    GROUP_PARAMS: "Thong so",
}

WIFI_FIELDS = [
    ("sta_ssid",              "SSID WiFi nha",               "str"),
    ("sta_password",          "Mat khau WiFi nha",           "str"),
    ("static_ip",             "Static IP (de trong = DHCP)", "str"),
    ("static_subnet",         "Subnet mask",                 "str"),
    ("static_gateway",        "Gateway",                     "str"),
    ("connect_timeout_s",     "Timeout ket noi (s)",         "int"),
    ("fallback_ap_timeout_s", "Timeout fallback AP (s)",     "int"),
]

GPIO_FIELDS = [
    ("trig",  "Trig (SFR05)",   "int"),
    ("echo",  "Echo (SFR05)",   "int"),
    ("servo", "Servo signal (SG90)", "int"),
    ("ena",   "ENA (L298)",     "int"),
    ("ina",   "INA (L298)",     "int"),
    ("inb",   "INB (L298)",     "int"),
    ("enb",   "ENB (L298)",     "int"),
    ("inc",   "INC (L298)",     "int"),
    ("ind",   "IND (L298)",     "int"),
]

PARAMS_FIELDS = [
    ("obstacle_threshold_cm", "Nguong vat can (cm)",       "int"),
    ("cell_travel_ms",        "Thoi gian di 1 o (ms)",     "int"),
    ("turn90_ms",             "Thoi gian quay 90 do (ms)", "int"),
    ("turn180_ms",            "Thoi gian quay 180 do (ms)","int"),
    ("motor_pwm",             "Toc do PWM motor (0-1023)", "int"),
    ("servo_angle_left",      "Goc servo trai",            "int"),
    ("servo_angle_center",    "Goc servo giua",            "int"),
    ("servo_angle_right",     "Goc servo phai",            "int"),
]

FIELDS_BY_GROUP = {
    GROUP_WIFI:   WIFI_FIELDS,
    GROUP_GPIO:   GPIO_FIELDS,
    GROUP_PARAMS: PARAMS_FIELDS,
}


class TextInputBox(object):
    """O nhap text don gian."""

    def __init__(self, rect, initial_text=""):
        self.rect = rect
        self.text = str(initial_text)
        self.active = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            self.active = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                self.active = False
            elif event.unicode and event.unicode.isprintable():
                self.text += event.unicode

    def draw(self, surface, font):
        color  = (255, 255, 255) if self.active else (235, 235, 235)
        border = (70, 130, 180)  if self.active else (180, 180, 180)
        pygame.draw.rect(surface, color,  self.rect)
        pygame.draw.rect(surface, border, self.rect, 2)
        text_surf = font.render(self.text, True, (20, 20, 20))
        surface.blit(text_surf, (self.rect.x + 8,
                                  self.rect.y + (self.rect.height - text_surf.get_height()) // 2))


class SettingsScreen(object):
    """
    Man hinh Settings voi 3 tab: WiFi / GPIO / Thong so.
    Moi dong field gom: [Label] [O nhap] [Gia tri hien tai]
    Tab WiFi co them nut "Ket noi WiFi" de chuyen AP->STA.
    """

    # Chieu rong cac cot trong layout
    LABEL_W   = 220
    INPUT_W   = 180
    DEFAULT_W = 160  # cot "mac dinh (code)"
    CURRENT_W = 180  # cot "trong flash (ESP32)"
    COL_GAP   = 16
    ROW_H     = 44

    def __init__(self, graphic, actuator, initial_config=None):
        self.graphic   = graphic
        self.actuator  = actuator
        self.config    = initial_config or {GROUP_WIFI: {}, GROUP_GPIO: {}, GROUP_PARAMS: {}}
        # luu gia tri hien tai nhan duoc tu ESP32 (doc-only, chi de hien thi)
        self._current_values = {g: {} for g in GROUPS}

        self.active_group   = GROUP_WIFI
        self.status_message = ""
        self.inputs         = {}   # group -> {field_key: TextInputBox}
        self.reboot_button  = None
        self.wifi_connect_button = None   # nut "Ket noi WiFi" rieng
        self._wifi_state    = ""          # "AP_MODE" / "STA_MODE" / ...

        # gia tri DEFAULT_CONFIG doc thang tu esp32_firmware/config.py (chi
        # doc 1 lan, day la hang so trong code - khong doi theo thiet bi)
        self._firmware_defaults = load_firmware_defaults()

        self._build_inputs()
        self._build_layout()

    # ------------------------------------------------------------------
    # Khoi tao / cap nhat
    # ------------------------------------------------------------------
    def _build_inputs(self):
        for group in GROUPS:
            self.inputs[group] = {}
            group_data = self.config.get(group, {})
            for key, _, _ in FIELDS_BY_GROUP[group]:
                value = group_data.get(key, "")
                self.inputs[group][key] = TextInputBox(pygame.Rect(0, 0, 10, 10), value)

    def set_config(self, config):
        """Nhan config moi tu ESP32 -> cap nhat o nhap (neu khong dang active)
        VA cap nhat cot 'gia tri hien tai'."""
        self.config = config
        for group in GROUPS:
            group_data = config.get(group, {})
            self._current_values[group] = dict(group_data)
            for key, _, _ in FIELDS_BY_GROUP[group]:
                box = self.inputs[group][key]
                if not box.active and key in group_data:
                    box.text = str(group_data[key])

    def set_wifi_state(self, state: str):
        """Goi tu application._process_ws_events khi nhan duoc thong bao WiFi."""
        self._wifi_state = state

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_layout(self):
        w = self.graphic.screen.get_width()
        h = self.graphic.screen.get_height()

        self.back_button = pygame.Rect(20, 20, 130, 44)

        tab_w = 150
        self.tab_buttons = {}
        for i, group in enumerate(GROUPS):
            self.tab_buttons[group] = pygame.Rect(200 + i * (tab_w + 10), 20, tab_w, 44)

        start_y = 90
        row_h   = self.ROW_H

        # x bat dau cho tung cot
        x_label   = 30
        x_input   = x_label   + self.LABEL_W   + self.COL_GAP
        x_default = x_input   + self.INPUT_W   + self.COL_GAP
        x_current = x_default + self.DEFAULT_W + self.COL_GAP

        self.field_rows = []
        for key, label, kind in FIELDS_BY_GROUP[self.active_group]:
            y = start_y + len(self.field_rows) * row_h
            input_rect = pygame.Rect(x_input, y + 5, self.INPUT_W, 34)
            self.inputs[self.active_group][key].rect = input_rect
            self.field_rows.append((key, label, kind, input_rect, x_label, x_default, x_current, y))

        after_fields_y = start_y + len(self.field_rows) * row_h + 20

        # Nut Luu / Ap dung
        self.save_button = pygame.Rect(x_label, after_fields_y, 220, 46)

        # Nut Luu & Khoi dong lai (chi group khong phai PARAMS)
        if self.active_group != GROUP_PARAMS:
            self.reboot_button = pygame.Rect(
                self.save_button.right + 16, after_fields_y, 240, 46)
        else:
            self.reboot_button = None

        # Nut "Ket noi WiFi" (chi tab WiFi) - de chuyen AP->STA
        if self.active_group == GROUP_WIFI:
            self.wifi_connect_button = pygame.Rect(
                (self.reboot_button.right if self.reboot_button else self.save_button.right) + 16,
                after_fields_y, 180, 46)
        else:
            self.wifi_connect_button = None

        # dong header cot
        self._header_y   = start_y - 28
        self._x_label    = x_label
        self._x_input    = x_input
        self._x_default  = x_default
        self._x_current  = x_current

    # ------------------------------------------------------------------
    # Su kien
    # ------------------------------------------------------------------
    def _switch_group(self, group):
        self.active_group = group
        self._build_layout()

    def handle_event(self, event):
        if event.type == pygame.VIDEORESIZE:
            self._build_layout()
            return None

        # chuyen event den cac o nhap cua tab hien tai
        for box in self.inputs[self.active_group].values():
            box.handle_event(event)

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self.back_button.collidepoint(pos):
                return "back"
            for group, rect in self.tab_buttons.items():
                if rect.collidepoint(pos):
                    self._switch_group(group)
                    return None
            if self.save_button.collidepoint(pos):
                self._save_current_group()
            if self.wifi_connect_button and self.wifi_connect_button.collidepoint(pos):
                self._do_wifi_connect()

        elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"

        return None

    def handle_reboot_click(self, pos):
        if self.reboot_button is not None and self.reboot_button.collidepoint(pos):
            self.request_reboot()
            return True
        return False

    # ------------------------------------------------------------------
    # Logic luu / ket noi
    # ------------------------------------------------------------------
    def _save_current_group(self):
        group = self.active_group
        data  = {}
        for key, label, kind in FIELDS_BY_GROUP[group]:
            raw = self.inputs[group][key].text.strip()
            if kind == "int":
                if raw == "":
                    continue
                try:
                    data[key] = int(raw)
                except ValueError:
                    self.status_message = f"Loi: '{label}' phai la so nguyen"
                    return
            else:
                data[key] = raw

        if group == GROUP_PARAMS:
            self.actuator.updateConfig(GROUP_PARAMS, data)
            self.status_message = "Da gui thong so moi (ap dung ngay, khong can reboot)"
        else:
            self.actuator.updateConfig(group, data)
            self.status_message = (
                f"Da gui cau hinh {GROUP_LABELS[group]}. "
                "Nhan 'Luu & Khoi dong lai' de ap dung."
            )

    def _do_wifi_connect(self):
        """Doc SSID/password tu o nhap, gui lenh wifi_connect de chuyen AP->STA."""
        ssid_box = self.inputs[GROUP_WIFI].get("sta_ssid")
        pw_box   = self.inputs[GROUP_WIFI].get("sta_password")
        ssid     = ssid_box.text.strip() if ssid_box else ""
        password = pw_box.text.strip()   if pw_box   else ""
        if not ssid:
            self.status_message = "Loi: can nhap SSID WiFi truoc khi ket noi"
            return
        self.actuator.wifiConnect(ssid, password)
        self.status_message = f"Dang ket noi toi '{ssid}'... vui long doi"

    def request_reboot(self):
        self.actuator.saveAndReboot()
        self.status_message = "Dang luu va khoi dong lai ESP32..."

    def update(self):
        pass

    # ------------------------------------------------------------------
    # Ve
    # ------------------------------------------------------------------
    def draw(self):
        screen = self.graphic.screen
        font_s = self.graphic.font_small

        self.graphic.drawTitle("Settings", top=20)
        self.graphic.drawButton(self.back_button, "< Back")

        # --- tab buttons ---
        for group, rect in self.tab_buttons.items():
            self.graphic.drawButton(
                rect, GROUP_LABELS[group], selected=(group == self.active_group)
            )

        # --- trang thai WiFi (goc tren phai) ---
        if self._wifi_state:
            wifi_color = (0, 140, 0) if "STA" in self._wifi_state else (180, 100, 0)
            ws_surf = font_s.render(f"WiFi: {self._wifi_state}", True, wifi_color)
            screen.blit(ws_surf, (screen.get_width() - ws_surf.get_width() - 20, 28))

        # --- header cot ---
        hdr_color = (80, 80, 80)
        screen.blit(font_s.render("Truong",            True, hdr_color), (self._x_label,   self._header_y))
        screen.blit(font_s.render("Gia tri moi",        True, hdr_color), (self._x_input,   self._header_y))
        screen.blit(font_s.render("Mac dinh (code)",    True, hdr_color), (self._x_default, self._header_y))
        screen.blit(font_s.render("Trong flash (ESP32)",True, hdr_color), (self._x_current, self._header_y))
        # ke duong ngang nho duoi header
        pygame.draw.line(screen, (180, 180, 180),
                         (self._x_label, self._header_y + 20),
                         (self._x_current + self.CURRENT_W, self._header_y + 20), 1)

        # --- cac dong field ---
        for key, label, kind, input_rect, x_lbl, x_def, x_cur, row_y in self.field_rows:
            # label
            lbl_surf = font_s.render(label, True, (40, 40, 40))
            screen.blit(lbl_surf, (x_lbl, row_y + 13))

            # o nhap
            self.inputs[self.active_group][key].draw(screen, font_s)

            # mac dinh trong code (doc tu esp32_firmware/config.py, hang so)
            def_val = self._firmware_defaults.get(self.active_group, {}).get(key, "")
            def_text = str(def_val) if def_val != "" else "—"
            def_surf = font_s.render(def_text, True, (90, 90, 160))
            screen.blit(def_surf, (x_def, row_y + 13))

            # gia tri dang thuc su nam trong flash/chay tren ESP32 (tu _current_values)
            cur_val = self._current_values.get(self.active_group, {}).get(key, "")
            cur_text = str(cur_val) if cur_val != "" else "—"
            cur_color = (0, 120, 0) if cur_val != "" else (160, 160, 160)
            cur_surf = font_s.render(cur_text, True, cur_color)
            screen.blit(cur_surf, (x_cur, row_y + 13))

        # --- nut Luu / Ap dung ---
        save_label = "Ap dung ngay" if self.active_group == GROUP_PARAMS else "Luu cau hinh"
        self.graphic.drawButton(self.save_button, save_label)

        # --- nut Luu & Khoi dong lai ---
        if self.reboot_button:
            self.graphic.drawButton(self.reboot_button, "Luu & Khoi dong lai")

        # --- nut Ket noi WiFi ---
        if self.wifi_connect_button:
            self.graphic.drawButton(
                self.wifi_connect_button, "Ket noi WiFi",
                base_color=(0, 140, 80), hover_color=(0, 170, 100), selected_color=(0, 100, 60)
            )

        # --- status message ---
        if self.status_message:
            msg_color = (180, 0, 0) if "Loi" in self.status_message else (0, 100, 0)
            st_surf = font_s.render(self.status_message, True, msg_color)
            screen.blit(st_surf, (30, self.save_button.bottom + 18))
