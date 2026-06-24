"""
core/input.py
Mo rong tu Input goc trong 05.zip: giu nguyen viec bat event QUIT, them
theo doi cac phim dang nhan (keys_pressed) va list event ban phim tuc thi
(key_down_events) cho 1 frame - dung cho:
  - Dieu huong menu bang ban phim (mui ten + Enter)
  - Che do thu cong: WASD / mui ten de gui lenh forward/backward/left/right
"""
import pygame

# Mapping phim -> lenh thu cong.
# Chi dung phim MUI TEN de tranh xung dot voi phim tat cua man hinh khac
# (K_s duoc dung trong menu de mo Settings, K_w/a/d it xung dot hon nhung
# de an toan nhat chi giu mui ten trong MANUAL_KEY_MAP).
MANUAL_KEY_MAP = {
    pygame.K_UP:    "forward",
    pygame.K_DOWN:  "backward",
    pygame.K_LEFT:  "left",
    pygame.K_RIGHT: "right",
    # WASD bo sung (K_s duoc loai vi xung dot voi phim tat Settings o menu)
    pygame.K_w: "forward",
    pygame.K_a: "left",
    pygame.K_d: "right",
}


class Input(object):

    def __init__(self):
        # has the user quit the application?
        self.quit = False
        # cac phim dang giu (set cua pygame key code)
        self.keys_pressed = set()
        # cac event KEYDOWN xay ra trong frame nay (list cua key code)
        self.key_down_events = []
        self.mouse_clicked = False
        self.mouse_pos = (0, 0)
        # toan bo raw pygame event cua frame nay (vi pygame.event.get() chi
        # doc duoc 1 lan/frame, cac module khac nhu SettingsScreen can
        # duyet lai danh sach nay thay vi tu goi pygame.event.get())
        self.raw_events = []

    def update(self):
        self.key_down_events = []
        self.mouse_clicked = False
        self.raw_events = pygame.event.get()
        # iterate over all user input events (such as keyboard or mouse) that occured since the last time events were checked
        for event in self.raw_events:
            if event.type == pygame.QUIT:
                self.quit = True
            elif event.type == pygame.KEYDOWN:
                self.keys_pressed.add(event.key)
                self.key_down_events.append(event.key)
            elif event.type == pygame.KEYUP:
                self.keys_pressed.discard(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.mouse_clicked = True
                self.mouse_pos = event.pos

    def getManualCommand(self):
        """Tra ve lenh dau tien dang duoc nhan ('forward'/'backward'/'left'/
        'right') hoac None neu khong co phim dieu khien nao dang nhan."""
        for key in self.keys_pressed:
            if key in MANUAL_KEY_MAP:
                return MANUAL_KEY_MAP[key]
        return None
