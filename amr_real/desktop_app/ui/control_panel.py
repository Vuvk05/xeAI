"""
ui/control_panel.py
Cac thanh phan UI dung chung cho man hinh Avoid va Maze:
  - RunControlButtons : 3 nut "Bat dau" / "Tam dung" / "Tiep tuc" (1 nut
    doi nhan/mau theo trang thai dang chay hay khong, dat ngay duoi
    telemetry panel).
  - MapSizePanel       : khung nho cho phep nhap so dong/cot moi cua ma
    tran + nut "Ap dung" (tao lai ma tran voi kich thuoc moi).

Tach rieng module nay de core/application.py khong bi phinh to qua muc.
"""
import pygame


class RunControlButtons(object):
    """
    Mot nut duy nhat doi nhan theo trang thai:
      - dang_chay=False  -> hien "Bat dau" (mau xanh la)
      - dang_chay=True   -> hien "Tam dung" (mau cam)
    Va luon co nut "Reset" canh ben (vd: "Me cung moi" o Maze, hoac
    chi don gian la dat lai vi tri o Avoid).
    Goi build(rect_top) de dat vi tri ngay duoi mot rect cho (vd telemetry
    panel), tra ve rect cuoi cung de panel ke tiep (MapSizePanel) dat duoi.
    """

    def __init__(self, graphic, reset_label="Lam moi"):
        self.graphic = graphic
        self.reset_label = reset_label
        self.start_pause_rect = pygame.Rect(0, 0, 0, 0)
        self.reset_rect = pygame.Rect(0, 0, 0, 0)

    def build(self, x, y, width):
        btn_h = 44
        gap = 10
        half_w = (width - gap) // 2
        self.start_pause_rect = pygame.Rect(x, y, half_w, btn_h)
        self.reset_rect = pygame.Rect(x + half_w + gap, y, width - half_w - gap, btn_h)
        return pygame.Rect(x, y, width, btn_h)

    def draw(self, is_running):
        label = "Tam dung" if is_running else "Bat dau"
        if is_running:
            self.graphic.drawButton(
                self.start_pause_rect, label,
                base_color=(200, 120, 0), hover_color=(220, 140, 20),
                selected_color=(170, 95, 0),
            )
        else:
            self.graphic.drawButton(
                self.start_pause_rect, label,
                base_color=(0, 150, 70), hover_color=(20, 175, 90),
                selected_color=(0, 120, 55),
            )
        self.graphic.drawButton(self.reset_rect, self.reset_label)

    def handle_click(self, pos):
        """Tra ve 'toggle' | 'reset' | None."""
        if self.start_pause_rect.collidepoint(pos):
            return "toggle"
        if self.reset_rect.collidepoint(pos):
            return "reset"
        return None


class MapSizePanel(object):
    """
    Khung nho: 2 o nhap (So dong / So cot) + nut "Ap dung kich co".
    Dat ngay duoi RunControlButtons trong cot thong so ben phai ma tran.
    """

    def __init__(self, graphic, initial_size=(21, 21)):
        self.graphic = graphic
        self.rows_text = str(initial_size[0])
        self.cols_text = str(initial_size[1])
        self.active_field = None  # "rows" | "cols" | None
        self.rows_rect = pygame.Rect(0, 0, 0, 0)
        self.cols_rect = pygame.Rect(0, 0, 0, 0)
        self.apply_rect = pygame.Rect(0, 0, 0, 0)
        self.error_message = ""

    def set_current_size(self, size):
        """Cap nhat lai text hien thi (vd sau khi doi mode lam tron lai gia
        tri thuc te dang dung), chi khi khong co o nao dang active."""
        if self.active_field is None:
            self.rows_text = str(size[0])
            self.cols_text = str(size[1])

    def build(self, x, y, width):
        label_h = 20
        input_h = 32
        gap = 8
        input_w = (width - gap) // 2

        self.label_y = y
        self.rows_rect = pygame.Rect(x, y + label_h, input_w, input_h)
        self.cols_rect = pygame.Rect(x + input_w + gap, y + label_h, input_w, input_h)
        apply_y = y + label_h + input_h + gap
        self.apply_rect = pygame.Rect(x, apply_y, width, 38)
        self.error_y = apply_y + 38 + 6
        self._x = x
        self._width = width
        bottom = self.error_y + 18
        return pygame.Rect(x, y, width, bottom - y)

    def draw(self):
        screen = self.graphic.screen
        font_s = self.graphic.font_small

        title = font_s.render("Kich co ma tran (so dong x so cot)", True, (60, 60, 60))
        screen.blit(title, (self._x, self.label_y))

        for rect, text, field in (
            (self.rows_rect, self.rows_text, "rows"),
            (self.cols_rect, self.cols_text, "cols"),
        ):
            active = self.active_field == field
            bg = (255, 255, 255) if active else (235, 235, 235)
            border = (70, 130, 180) if active else (180, 180, 180)
            pygame.draw.rect(screen, bg, rect)
            pygame.draw.rect(screen, border, rect, 2)
            txt_surf = font_s.render(text, True, (20, 20, 20))
            screen.blit(txt_surf, (rect.x + 8, rect.y + (rect.height - txt_surf.get_height()) // 2))

        self.graphic.drawButton(self.apply_rect, "Ap dung kich co",
                                base_color=(70, 130, 180))

        if self.error_message:
            err_surf = font_s.render(self.error_message, True, (180, 0, 0))
            screen.blit(err_surf, (self._x, self.error_y))

    def handle_event(self, event):
        """Tra ve ("apply", (rows, cols)) khi nguoi dung bam Ap dung va gia
        tri hop le, None neu khong co gi xay ra."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            if self.rows_rect.collidepoint(pos):
                self.active_field = "rows"
                return None
            if self.cols_rect.collidepoint(pos):
                self.active_field = "cols"
                return None
            if self.apply_rect.collidepoint(pos):
                return self._try_apply()
            self.active_field = None
            return None

        if event.type == pygame.KEYDOWN and self.active_field is not None:
            target = "rows_text" if self.active_field == "rows" else "cols_text"
            current = getattr(self, target)
            if event.key == pygame.K_BACKSPACE:
                setattr(self, target, current[:-1])
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB):
                return self._try_apply()
            elif event.unicode and event.unicode.isdigit() and len(current) < 3:
                setattr(self, target, current + event.unicode)
            return None

        return None

    def _try_apply(self):
        self.active_field = None
        try:
            rows = int(self.rows_text)
            cols = int(self.cols_text)
        except ValueError:
            self.error_message = "Loi: nhap so nguyen hop le"
            return None
        if rows < 5 or cols < 5:
            self.error_message = "Loi: kich co toi thieu 5 x 5"
            return None
        if rows > 99 or cols > 99:
            self.error_message = "Loi: kich co toi da 99 x 99"
            return None
        self.error_message = ""
        return ("apply", (rows, cols))
