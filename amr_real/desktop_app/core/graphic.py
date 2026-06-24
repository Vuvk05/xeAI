import pygame
import math
import numpy
from utils.utils import *


class Graphics(object):

    def __init__(self, screenSize):
        pygame.init()
        displayFlags = pygame.RESIZABLE
        self.screen = pygame.display.set_mode(screenSize, displayFlags)
        pygame.display.set_caption("AMR Robot Control")
        self.font_small  = pygame.font.SysFont("consolas", 16)
        self.font_medium = pygame.font.SysFont("consolas", 22)
        self.font_large  = pygame.font.SysFont("consolas", 32)

    # ------------------------------------------------------------------
    def drawDottedLine(self, color, start_pos, end_pos, dot_length=5, space_length=15):
        dx = end_pos[0] - start_pos[0]
        dy = end_pos[1] - start_pos[1]
        distance = math.hypot(dx, dy)
        if distance == 0:
            return
        dx /= distance
        dy /= distance
        num_dots = int(distance // (dot_length + space_length))
        for i in range(num_dots + 1):
            sx = start_pos[0] + (dot_length + space_length) * i * dx
            sy = start_pos[1] + (dot_length + space_length) * i * dy
            ex = sx + dot_length * dx
            ey = sy + dot_length * dy
            pygame.draw.line(self.screen, color, (sx, sy), (ex, ey), 2)

    # ------------------------------------------------------------------
    def drawMap(self, map, color=(107, 107, 105), area_width=None, area_height=None,
                visited_cells=None):
        """
        Ve ban do luoi.
        visited_cells: tap hop (row, col) da di qua -> to mau xanh la cay.
        """
        area_width  = area_width  or self.screen.get_width()
        area_height = area_height or self.screen.get_height()

        # To mau o da di (truoc khi ve luoi de luoi hien len tren)
        if visited_cells:
            # turn2pixel dung (N-1) segment -> khoang cach giua 2 cell lien ke
            # = area / (N-1). Dung cung cong thuc de o mau xanh khop luoi.
            n_rows = len(map)
            n_cols = len(map[0]) if n_rows > 0 else 1
            cell_w = area_width  / max(n_cols - 1, 1)
            cell_h = area_height / max(n_rows - 1, 1)
            for (r, c) in visited_cells:
                px, py = turn2pixel(map, area_height, area_width, r, c)
                rect = pygame.Rect(
                    int(px - cell_w / 2), int(py - cell_h / 2),
                    max(1, int(cell_w)),  max(1, int(cell_h))
                )
                pygame.draw.rect(self.screen, (100, 200, 120), rect)  # xanh la cay nhat

        # Ve luoi
        for row in range(len(map)):
            p1 = turn2pixel(map, area_height, area_width, row, 0)
            p2 = turn2pixel(map, area_height, area_width, row, len(map[row]) - 1)
            pygame.draw.line(self.screen, color, p1, p2, 1)
        for col in range(len(map[0])):
            p1 = turn2pixel(map, area_height, area_width, 0, col)
            p2 = turn2pixel(map, area_height, area_width, len(map) - 1, col)
            pygame.draw.line(self.screen, color, p1, p2, 1)

        # Ve vat can
        for row in range(len(map)):
            for col in range(len(map[row])):
                if map[row][col] != 0:
                    pixelPos = turn2pixel(map, area_height, area_width, row, col)
                    pygame.draw.circle(self.screen, (255, 0, 0), pixelPos, 6)

    # ------------------------------------------------------------------
    def drawAmr(self, amr):
        points = numpy.array([[-amr.width / 2, -amr.height / 2],
                               [ amr.width / 2, -amr.height / 2],
                               [ amr.width / 2,  amr.height / 2],
                               [-amr.width / 2,  amr.height / 2]])
        # NOTE (FIX): truoc day co doan hoan doi angle khi heading==90/270,
        # khien mui ten chi SAI huong len/xuong (tien<->lui dao nguoc tren
        # man hinh) o moi che do dung drawAmr (avoid/maze/manual). Voi quy
        # uoc heading: 0=phai, 90=tien(xuong man hinh), 180=trai,
        # 270=lui(len man hinh), va transformationMatrix2d xoay theo he toa
        # do pygame (Y huong xuong), dung thang angle = amr.heading la cho
        # ra huong ve mat thi giac CHINH XAC cho ca 4 gia tri - khong can
        # hoan doi gi them.
        angle = amr.heading
        tMatrix = transformationMatrix2d(rotation_deg=angle, translation=amr.pos)
        tPoints = apply_transformation(points, tMatrix)
        pygame.draw.lines(self.screen, (200, 100, 50), True, tPoints, 3)

        # ---- Mui ten chi huong dau xe (huong di chuyen hien tai) ----
        # Dinh mui ten nhon ra phia truoc (vuot khoi than xe mot doan),
        # 2 canh sau tao hinh tam giac -> de nhin ngay xe dang quay ve dau.
        half_w = amr.width / 2
        tip_x  = half_w + 10
        arrow_local = numpy.array([
            [tip_x,            0],
            [half_w - 6,      -7],
            [half_w - 6,       7],
        ])
        arrowPoints = apply_transformation(arrow_local, tMatrix)
        pygame.draw.polygon(self.screen, (230, 30, 30), arrowPoints)

        pygame.draw.circle(self.screen, amr.color, amr.pos, 3)
        if len(amr.path_points) > 1:
            for i in range(len(amr.path_points) - 1):
                self.drawDottedLine((245, 149, 5), amr.path_points[i], amr.path_points[i + 1])

    # ------------------------------------------------------------------
    def drawGoal(self, map, goal_row, goal_col, area_width=None, area_height=None):
        area_width  = area_width  or self.screen.get_width()
        area_height = area_height or self.screen.get_height()
        pixelPos = turn2pixel(map, area_height, area_width, goal_row, goal_col)
        pygame.draw.circle(self.screen, (0, 150, 255), (int(pixelPos[0]), int(pixelPos[1])), 10, 3)
        label = self.font_small.render("GOAL", True, (0, 100, 200))
        self.screen.blit(label, (pixelPos[0] - 18, pixelPos[1] - 30))

    # ------------------------------------------------------------------
    def drawTelemetryPanel(self, rect, lines, bg_color=(245, 245, 245), border_color=(180, 180, 180)):
        pygame.draw.rect(self.screen, bg_color, rect)
        pygame.draw.rect(self.screen, border_color, rect, 2)
        y = rect.top + 12
        for line in lines:
            text = self.font_small.render(line, True, (30, 30, 30))
            self.screen.blit(text, (rect.left + 12, y))
            y += 22

    # ------------------------------------------------------------------
    def drawButton(self, rect, label, hovered=False, selected=False,
                   base_color=(70, 130, 180), hover_color=(100, 160, 210),
                   selected_color=(40, 100, 150), text_color=(255, 255, 255)):
        if selected:
            color = selected_color
        elif hovered:
            color = hover_color
        else:
            color = base_color
        pygame.draw.rect(self.screen, color, rect, border_radius=8)
        pygame.draw.rect(self.screen, (255, 255, 255), rect, 2, border_radius=8)
        text      = self.font_medium.render(label, True, text_color)
        text_rect = text.get_rect(center=rect.center)
        self.screen.blit(text, text_rect)

    def drawTitle(self, text, top=30, color=(30, 30, 30)):
        rendered = self.font_large.render(text, True, color)
        rect = rendered.get_rect(centerx=self.screen.get_width() // 2, top=top)
        self.screen.blit(rendered, rect)
        return rect

    # ------------------------------------------------------------------
    def drawVisitedLegend(self, x, y):
        """Ve chu giai mau xanh 'Da di qua' (goi trong panel telemetry)."""
        pygame.draw.rect(self.screen, (100, 200, 120), pygame.Rect(x, y, 14, 14))
        lbl = self.font_small.render("Da di qua", True, (30, 30, 30))
        self.screen.blit(lbl, (x + 18, y))
