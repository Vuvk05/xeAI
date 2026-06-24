"""
core/application.py
Sua doi:
1. Them wifi_log (list thong bao WiFi) + bang thong bao hien thi tren moi man hinh.
2. Khi nhan wifi_connected: desktop tu dong doi WS URL sang IP moi cua STA
   -> khong bi mat ket noi sau khi ESP32 tat AP.
3. Cac sua loi cu: visited_cells, K_s conflict, cell_w/cell_h, status parsing.
4. Sua bug ma tran me cung khong duoc reset khi chuyen sang Manual/Avoid:
   moi lan _enter_mode() vao Manual/Avoid se tao lai map "sach" (chi vien,
   khong vat can ngau nhien/me cung con sot lai); vao Maze se tu sinh
   me cung moi voi kich thuoc hien tai.
5. Them nut Bat dau / Tam dung / Tiep tuc cho Avoid va Maze (duoi telemetry
   panel). Tam dung Avoid -> gui set_mode("idle") de dung dong co thuc,
   Tiep tuc -> gui lai set_mode("avoid"). Tam dung Maze -> ngung gui buoc
   maze_step ke tiep (robot dung tai cho vi khong co lenh moi).
6. Bang thong bao WiFi: chuyen tu goc duoi-trai (de len ma tran) sang cot
   thong so ben phai, duoi cung (duoi cac nut dieu khien / panel kich co).
7. Them panel chinh kich co ma tran (so dong x so cot) trong cot thong so
   ben phai ma tran, dung chung MapSizePanel cho Manual/Avoid/Maze.
"""
import sys
import time
import pygame

from core.input import Input
from core.map import Maps
from core.graphic import Graphics
from core.amr import Amrs
from core.pathfinding import astar, pathToActions
from component.sensor import Sensors
from component.processor import Processors
from component.actuator import Actuators
from network.ws_client import WSClient
from network.conn_store import save_last_url
from ui.settings_screen import SettingsScreen
from ui.control_panel import RunControlButtons, MapSizePanel
from utils.utils import turn2pixel

SCREEN_MENU     = "menu"
SCREEN_MANUAL   = "manual"
SCREEN_AVOID    = "avoid"
SCREEN_MAZE     = "maze"
SCREEN_SETTINGS = "settings"

DEFAULT_MAP_SIZE = [21, 21]

_HEADING_TO_DELTA = {0: (0, 1), 90: (-1, 0), 180: (0, -1), 270: (1, 0)}

# So dong toi da trong bang thong bao WiFi
WIFI_LOG_MAX = 8


class Application(object):
    def __init__(self, screenSize=[1400, 800], ws_url="ws://192.168.4.1:81/",
                 ap_url=None, connect_fallback_timeout_s=8.0):
        self.graphic = Graphics(screenSize)
        self.running = True
        self.clock   = pygame.time.Clock()
        self.input   = Input()

        self._ws_base_url = ws_url   # luu URL goc de co the doi sau
        # Dia chi AP "cuoi cung" de fallback ve khi ket noi dia chi da
        # luu/STA khong duoc (vd ESP32 da bi reset/doi mang). Neu khong
        # truyen rieng, coi ws_url ban dau la dia chi AP luon (hanh vi cu).
        self._ap_url = ap_url or ws_url
        self._connect_fallback_timeout_s = connect_fallback_timeout_s
        self._connect_attempt_started_at = time.time()
        self._connect_fallback_done = False
        self.ws       = WSClient(url=ws_url)
        self.ws.start()
        self.actuator = Actuators(ws_client=self.ws)

        self.screen_state      = SCREEN_MENU
        self.connection_status = {"state": "connecting", "mode": "idle"}

        # ---- Bang thong bao WiFi ----
        # Moi phan tu: {"time": str, "msg": str, "color": (r,g,b)}
        self.wifi_log = []
        self._wifi_log_visible = True   # co the an/hien bang
        self._add_wifi_log(f"Dang ket noi {ws_url}", (150, 150, 150))

        # ---- Kich co ma tran (co the doi runtime qua MapSizePanel) ----
        self.map_size  = list(DEFAULT_MAP_SIZE)
        self.map       = Maps(mapSize=self.map_size)
        self.amr       = None
        self.sensor    = Sensors()
        self.processor = Processors()

        # ---- visited cells ----
        self.manual_visited = set()
        self.avoid_visited  = set()
        self.maze_visited   = set()

        # ---- MAZE ----
        self.maze_start              = (1, 1)
        self.maze_goal               = (self.map_size[0] - 2, self.map_size[1] - 2)
        self.maze_path               = []
        self.maze_actions            = []
        self.maze_action_index       = 0
        self.maze_waiting_step_done  = False
        self.maze_completed          = False
        self.maze_robot_grid         = list(self.maze_start)
        self.maze_robot_heading      = 90
        self.maze_running            = False   # True = dang chay tu dong gui buoc

        # ---- MANUAL ----
        self.manual_last_command  = None
        self.manual_robot_grid    = [self.map_size[0] // 2, self.map_size[1] // 2]
        self.manual_robot_heading = 90

        # ---- AVOID ----
        self.avoid_robot_grid    = [self.map_size[0] // 2, self.map_size[1] // 2]
        self.avoid_robot_heading = 90
        self.avoid_last_action   = None
        self.avoid_front_blocked = None
        self.avoid_running       = False   # True = ESP32 dang chay vong lap avoid

        # ---- Nut Bat dau/Tam dung/Tiep tuc + panel kich co (dung chung) ----
        self.avoid_run_buttons = RunControlButtons(self.graphic, reset_label="Dat lai vi tri")
        self.maze_run_buttons  = RunControlButtons(self.graphic, reset_label="Me cung moi")
        self.avoid_size_panel  = MapSizePanel(self.graphic, initial_size=tuple(self.map_size))
        self.maze_size_panel   = MapSizePanel(self.graphic, initial_size=tuple(self.map_size))
        self.manual_size_panel = MapSizePanel(self.graphic, initial_size=tuple(self.map_size))

        self._build_menu_layout()
        self.settings_screen = SettingsScreen(self.graphic, self.actuator)
        self._init_amr_for_screen(SCREEN_MENU)

    # ------------------------------------------------------------------
    # WiFi log helpers
    # ------------------------------------------------------------------
    def _add_wifi_log(self, msg, color=(30, 30, 30)):
        ts = time.strftime("%H:%M:%S")
        self.wifi_log.append({"time": ts, "msg": msg, "color": color})
        if len(self.wifi_log) > WIFI_LOG_MAX:
            self.wifi_log.pop(0)
        print(f"[WiFi] {ts} {msg}")   # cung in ra console de debug

    # ------------------------------------------------------------------
    def _build_menu_layout(self):
        w = self.graphic.screen.get_width()
        h = self.graphic.screen.get_height()
        btn_w, btn_h = 380, 70
        gap = 30
        start_y = h // 2 - btn_h - gap
        cx = w // 2
        self.menu_buttons = [
            {"label": "Che do Dieu khien thu cong",
             "mode": SCREEN_MANUAL,
             "rect": pygame.Rect(cx - btn_w // 2, start_y, btn_w, btn_h)},
            {"label": "Che do Tu dong Tranh vat can",
             "mode": SCREEN_AVOID,
             "rect": pygame.Rect(cx - btn_w // 2, start_y + (btn_h + gap), btn_w, btn_h)},
            {"label": "Che do Tu dong Tim duong (Me cung)",
             "mode": SCREEN_MAZE,
             "rect": pygame.Rect(cx - btn_w // 2, start_y + 2 * (btn_h + gap), btn_w, btn_h)},
        ]
        self.settings_button_rect = pygame.Rect(w - 170, 20, 140, 44)
        self.menu_selected_index  = 0

    # ------------------------------------------------------------------
    def _init_amr_for_screen(self, screen_state):
        if screen_state == SCREEN_MANUAL:
            grid    = self.manual_robot_grid
            heading = self.manual_robot_heading
        elif screen_state == SCREEN_AVOID:
            grid    = self.avoid_robot_grid
            heading = self.avoid_robot_heading
        elif screen_state == SCREEN_MAZE:
            grid    = list(self.maze_start)
            heading = self.maze_robot_heading
        else:
            grid    = [self.map_size[0] // 2, self.map_size[1] // 2]
            heading = 90
        pixel    = self._grid_to_pixel(grid[0], grid[1])
        self.amr = Amrs(position=list(pixel), orientation=heading)
        self.amr.setGridPos(grid[0], grid[1])

    def _grid_to_pixel(self, row, col):
        return turn2pixel(
            self.map.map,
            self.graphic.screen.get_height(),
            self.graphic.screen.get_width(),
            row, col,
        )

    # ------------------------------------------------------------------
    def initialize(self):
        pass

    def update(self):
        pass

    def run(self):
        self.initialize()
        while self.running:
            self.input.update()
            if self.input.quit:
                self.running = False

            self._handle_resize_events()
            self._process_ws_events()
            self._check_connect_fallback()
            self.update()

            if self.screen_state == SCREEN_MENU:
                self._update_menu()
            elif self.screen_state == SCREEN_MANUAL:
                self._update_manual()
            elif self.screen_state == SCREEN_AVOID:
                self._update_avoid()
            elif self.screen_state == SCREEN_MAZE:
                self._update_maze()
            elif self.screen_state == SCREEN_SETTINGS:
                self._update_settings()

            self._draw()
            pygame.display.flip()
            self.clock.tick(30)

        self.ws.stop()
        pygame.quit()
        sys.exit()

    def _handle_resize_events(self):
        for event in self.input.raw_events:
            if event.type == pygame.VIDEORESIZE:
                self.graphic.screen = pygame.display.set_mode(
                    (event.w, event.h), pygame.RESIZABLE
                )
                self._build_menu_layout()
                if self.screen_state == SCREEN_SETTINGS:
                    self.settings_screen._build_layout()

    # ------------------------------------------------------------------
    def _check_connect_fallback(self):
        """Neu dia chi WS hien tai (vd IP STA da luu lan truoc) khong ket
        noi duoc trong _connect_fallback_timeout_s giay, tu dong thu lai
        dia chi AP (ESP32 luon boot vao AP_MODE truoc). Chi chay 1 lan moi
        lan khoi dong/doi URL de tranh lap vo han."""
        if self._connect_fallback_done:
            return
        if self.ws.is_connected():
            self._connect_fallback_done = True
            return
        if self.ws.url == self._ap_url:
            # dang thu dung dia chi AP roi, khong can fallback them
            return
        elapsed = time.time() - self._connect_attempt_started_at
        if elapsed >= self._connect_fallback_timeout_s:
            self._connect_fallback_done = True
            self._add_wifi_log(
                f"Khong ket noi duoc {self.ws.url} sau {int(elapsed)}s, "
                f"thu lai dia chi AP {self._ap_url}", (200, 100, 0))
            self.ws.set_url(self._ap_url)

    # ------------------------------------------------------------------
    # WS events
    # ------------------------------------------------------------------
    def _process_ws_events(self):
        for event, data in self.ws.poll_events():
            if event == "status":
                inner = data.get("data", data)
                self.connection_status.update(inner)
                status_config = inner.get("config")
                if status_config:
                    self.settings_screen.set_config(status_config)
                ws_state = inner.get("state", "")
                if ws_state:
                    self.settings_screen.set_wifi_state(ws_state)

            elif event == "wifi_connecting":
                ssid = data.get("ssid", "?")
                self.connection_status["state"] = "wifi_connecting"
                self._add_wifi_log(
                    f"Dang ket noi toi '{ssid}'...", (200, 150, 0))
                self.settings_screen.set_wifi_state("STA_CONNECTING")

            elif event == "wifi_connected":
                ip   = data.get("ip", "?")
                ssid = data.get("ssid", "?")
                self.connection_status["state"] = "STA_MODE"
                self.connection_status["ip"]    = ip
                self._add_wifi_log(
                    f"Da ket noi STA! IP: {ip} ('{ssid}')", (0, 160, 0))
                self.settings_screen.set_wifi_state(f"STA_MODE  IP: {ip}")
                # ---- Doi WS URL sang IP moi de reconnect sau khi AP tat ----
                # ESP32 se tat AP sau ~3s -> ket noi WS hien tai se bi cat.
                # WSClient.set_url() se dong ket noi cu, vong lap reconnect
                # tu dong noi lai voi IP moi.
                port = self._ws_base_url.split(":")[-1].rstrip("/")
                new_url = f"ws://{ip}:{port}/"
                self._add_wifi_log(
                    f"Doi WS -> {new_url} (cho AP tat...)", (100, 100, 200))
                self.ws.set_url(new_url)
                self._connect_attempt_started_at = time.time()
                self._connect_fallback_done = False
                # ---- Luu IP STA xuong dia de lan khoi dong sau tu dung lai ----
                if save_last_url(new_url):
                    self._add_wifi_log(
                        f"Da luu {new_url} cho lan khoi dong sau", (120, 120, 120))

            elif event == "wifi_failed":
                reason = data.get("reason", "?")
                self.connection_status["state"] = "AP_MODE"
                self._add_wifi_log(
                    f"Ket noi WiFi that bai ({reason}). Van o AP_MODE.", (200, 0, 0))
                self.settings_screen.set_wifi_state("AP_MODE (ket noi that bai)")

            elif event == "wifi_fallback_ap":
                self.connection_status["state"] = "AP_MODE"
                self._add_wifi_log(
                    "Mat STA -> fallback ve AP_MODE. Doi URL ve mac dinh.", (200, 80, 0))
                self.settings_screen.set_wifi_state("AP_MODE (fallback)")
                # Quay lai URL AP goc
                self.ws.set_url(self._ws_base_url)
                self._add_wifi_log(
                    f"Reconnect ve {self._ws_base_url}", (150, 150, 150))

            elif event == "ws_open":
                cur_url = self.ws.url
                self._add_wifi_log(f"WS ket noi: {cur_url}", (0, 150, 0))
                self.actuator.requestStatus()
                self._connect_fallback_done = True

            elif event == "ws_closed":
                self._add_wifi_log("WS bi ngat ket noi, dang thu lai...", (180, 100, 0))

            elif event == "mode_changed":
                self.connection_status["mode"] = data.get("mode")
            elif event == "telemetry":
                self._apply_telemetry(data)
            elif event == "step_done":
                self._apply_step_done(data)
            elif event == "maze_completed":
                self.maze_completed = True
                self.maze_waiting_step_done = False
            elif event == "error":
                msg = data.get("message", str(data))
                self._add_wifi_log(f"ESP32 loi: {msg}", (200, 0, 0))

    # ------------------------------------------------------------------
    def _apply_telemetry(self, data):
        mode = data.get("mode")
        if mode == "manual":
            command = data.get("command")
            if command == "left":
                # Quay trai (CCW vat ly) = giam goc trong he toa do pygame (Y huong xuong)
                self.manual_robot_heading = (self.manual_robot_heading - 90) % 360
            elif command == "right":
                # Quay phai (CW vat ly) = tang goc trong he toa do pygame (Y huong xuong)
                self.manual_robot_heading = (self.manual_robot_heading + 90) % 360
            elif command in ("forward", "backward"):
                self._advance_grid(self.manual_robot_grid, self.manual_robot_heading, command)
            self.manual_visited.add(tuple(self.manual_robot_grid))
        elif mode == "avoid":
            action = data.get("action")
            self.avoid_last_action   = action
            self.avoid_front_blocked = data.get("front_blocked")
            # FIX: truoc day front_blocked chi duoc luu de hien thi text
            # trong panel telemetry, KHONG he danh dau len ma tran (self.map)
            # -> o tren luoi avoid khong bao gio xuat hien diem do (vat can)
            # du cam bien co bao "co tuong". Tai day, neu phia truoc dang bi
            # chan, tinh ra o ke ngay truoc mui xe (theo heading hien tai,
            # TRUOC khi xe re/quay dau o duoi) va danh dau o do la vat can
            # tren self.map.map de drawMap() ve cham do len luoi.
            if self.avoid_front_blocked:
                self._mark_obstacle_ahead(self.avoid_robot_grid, self.avoid_robot_heading)
            if action == "left":
                # Quay trai (CCW vat ly) = giam goc trong pygame (Y huong xuong)
                self.avoid_robot_heading = (self.avoid_robot_heading - 90) % 360
            elif action == "right":
                # Quay phai (CW vat ly) = tang goc trong pygame (Y huong xuong)
                self.avoid_robot_heading = (self.avoid_robot_heading + 90) % 360
            elif action == "turn_around":
                self.avoid_robot_heading = (self.avoid_robot_heading + 180) % 360
            elif action == "forward":
                self._advance_grid(self.avoid_robot_grid, self.avoid_robot_heading, "forward")
            self.avoid_visited.add(tuple(self.avoid_robot_grid))

    def _apply_step_done(self, data):
        if self.maze_action_index < len(self.maze_actions):
            planned_heading = self.maze_actions[self.maze_action_index]["heading"]
            self._advance_grid(self.maze_robot_grid, planned_heading, "forward")
            self.maze_robot_heading = planned_heading
        self.maze_visited.add(tuple(self.maze_robot_grid))
        self.maze_waiting_step_done = False
        self.maze_action_index += 1
        # Chi tu dong gui buoc ke tiep neu dang o trang thai "chay" (khong
        # bi tam dung). Neu nguoi dung da bam Tam dung trong luc cho
        # step_done nay, dung lai tai day - robot dung dung vi tri.
        if self.maze_running:
            self._send_next_maze_step()

    def _advance_grid(self, grid, heading, command):
        delta = _HEADING_TO_DELTA.get(heading, (0, 0))
        sign  = 1 if command == "forward" else -1
        grid[0] += delta[0] * sign
        grid[1] += delta[1] * sign
        grid[0] = max(1, min(len(self.map.map) - 2, grid[0]))
        grid[1] = max(1, min(len(self.map.map[0]) - 2, grid[1]))

    def _mark_obstacle_ahead(self, grid, heading):
        """Danh dau o ngay phia truoc 'grid' (theo 'heading' hien tai) la
        vat can (map[r][c] = 1) de drawMap() ve cham do len luoi. Dung khi
        cam bien sieu am bao 'co tuong/vat can' o che do tranh vat can.
        Khong de bi de len chinh o robot dang dung (an toan du logic
        khong nen xay ra) va luon kep trong bien hop le cua map."""
        delta = _HEADING_TO_DELTA.get(heading, (0, 0))
        r = grid[0] + delta[0]
        c = grid[1] + delta[1]
        r = max(0, min(len(self.map.map) - 1, r))
        c = max(0, min(len(self.map.map[0]) - 1, c))
        if (r, c) != tuple(grid):
            self.map.map[r][c] = 1

    # ------------------------------------------------------------------
    # MENU
    # ------------------------------------------------------------------
    def _update_menu(self):
        mouse_pos = pygame.mouse.get_pos()
        for key in self.input.key_down_events:
            if key == pygame.K_DOWN:
                self.menu_selected_index = (self.menu_selected_index + 1) % len(self.menu_buttons)
            elif key == pygame.K_UP:
                self.menu_selected_index = (self.menu_selected_index - 1) % len(self.menu_buttons)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._enter_mode(self.menu_buttons[self.menu_selected_index]["mode"])
            elif key == pygame.K_s:
                self._enter_settings()

        if self.input.mouse_clicked:
            if self.settings_button_rect.collidepoint(mouse_pos):
                self._enter_settings()
            else:
                for btn in self.menu_buttons:
                    if btn["rect"].collidepoint(mouse_pos):
                        self._enter_mode(btn["mode"])

    def _enter_mode(self, mode_screen):
        self.screen_state = mode_screen
        if mode_screen == SCREEN_MANUAL:
            self._reset_clean_map()
            self._clamp_grid(self.manual_robot_grid)
            self.actuator.setMode("manual")
            self.manual_last_command = None
            self.manual_visited = {tuple(self.manual_robot_grid)}
            self.manual_size_panel.set_current_size(tuple(self.map_size))
        elif mode_screen == SCREEN_AVOID:
            self._reset_clean_map()
            self._clamp_grid(self.avoid_robot_grid)
            self.avoid_last_action   = None
            self.avoid_front_blocked = None
            self.avoid_visited = {tuple(self.avoid_robot_grid)}
            self.avoid_running = False   # cho nguoi dung bam "Bat dau"
            self.actuator.setMode("idle")
            self.avoid_size_panel.set_current_size(tuple(self.map_size))
        elif mode_screen == SCREEN_MAZE:
            self.maze_running = False    # cho nguoi dung bam "Bat dau"
            self._start_new_maze(auto_run=False)
            self.maze_size_panel.set_current_size(tuple(self.map_size))
        # Goi sau khi map da duoc tao/reset, de tinh pixel dung kich thuoc
        # map hien tai (tranh sai vi tri 1 frame neu map_size vua doi).
        self._init_amr_for_screen(mode_screen)

    def _clamp_grid(self, grid):
        """Dam bao grid [row, col] luon nam trong bien hop le cua map_size
        hien tai (vd robot dang o (18,18) nhung map vua bi thu nho ve
        15x15 tu mode khac)."""
        grid[0] = max(1, min(self.map_size[0] - 2, grid[0]))
        grid[1] = max(1, min(self.map_size[1] - 2, grid[1]))

    def _reset_clean_map(self):
        """Sua bug: tao lai ma tran 'sach' (chi vien, khong vat can/me cung
        con sot lai tu che do Maze truoc do) voi kich thuoc hien tai.
        Goi moi khi vao Manual hoac Avoid de dam bao 2 che do nay khong
        bao gio hien thi nham me cung cua che do Maze."""
        self.map = Maps(mapSize=self.map_size)

    def _enter_settings(self):
        self.screen_state = SCREEN_SETTINGS
        self.actuator.requestStatus()

    def _back_to_menu(self):
        self.actuator.setMode("idle")
        self.avoid_running = False
        self.maze_running  = False
        self.screen_state = SCREEN_MENU

    # ------------------------------------------------------------------
    # Doi kich co ma tran (dung chung cho Manual/Avoid/Maze)
    # ------------------------------------------------------------------
    def _apply_new_map_size(self, new_size):
        """new_size: (rows, cols). Tao lai map + dat lai vi tri robot/dich
        cho phu hop kich thuoc moi, cho man hinh dang mo."""
        self.map_size = [new_size[0], new_size[1]]
        self.maze_start = (1, 1)
        self.maze_goal  = (self.map_size[0] - 2, self.map_size[1] - 2)

        if self.screen_state == SCREEN_MAZE:
            self.maze_running = False
            self._start_new_maze(auto_run=False)
        else:
            self._reset_clean_map()
            center = [self.map_size[0] // 2, self.map_size[1] // 2]
            if self.screen_state == SCREEN_MANUAL:
                self.manual_robot_grid = list(center)
                self.manual_visited = {tuple(self.manual_robot_grid)}
            elif self.screen_state == SCREEN_AVOID:
                self.avoid_robot_grid = list(center)
                self.avoid_visited = {tuple(self.avoid_robot_grid)}
                self.avoid_running = False
                self.actuator.setMode("idle")

        # dong bo lai text hien thi tren ca 3 panel (vd doi o Avoid thi
        # Manual/Maze cung nen thay gia tri moi lan sau vao)
        for panel in (self.manual_size_panel, self.avoid_size_panel, self.maze_size_panel):
            panel.active_field = None
            panel.set_current_size(tuple(self.map_size))
        self._init_amr_for_screen(self.screen_state)

    # ------------------------------------------------------------------
    # MANUAL
    # ------------------------------------------------------------------
    def _update_manual(self):
        for event in self.input.raw_events:
            result = self.manual_size_panel.handle_event(event)
            if result and result[0] == "apply":
                self._apply_new_map_size(result[1])
                return

        for key in self.input.key_down_events:
            if key == pygame.K_ESCAPE:
                self._back_to_menu()
                return
        command = self.input.getManualCommand()
        if command is None:
            command = "stop"
        if command != self.manual_last_command:
            self.actuator.manualCommand(command)
            self.manual_last_command = command

    # ------------------------------------------------------------------
    # AVOID
    # ------------------------------------------------------------------
    def _update_avoid(self):
        for event in self.input.raw_events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.avoid_run_buttons.handle_click(event.pos)
                if action == "toggle":
                    self._toggle_avoid_running()
                    continue
                elif action == "reset":
                    self._reset_avoid_position()
                    continue
            result = self.avoid_size_panel.handle_event(event)
            if result and result[0] == "apply":
                self._apply_new_map_size(result[1])
                return

        for key in self.input.key_down_events:
            if key == pygame.K_ESCAPE:
                self._back_to_menu()
                return

    def _toggle_avoid_running(self):
        """Bat dau / Tam dung che do tranh vat can. Tam dung gui set_mode
        'idle' thuc su (dung dong co ngay) de dong bo ma tran ao tren
        desktop voi vi tri thuc te cua robot; Tiep tuc gui lai set_mode
        'avoid' de ESP32 chay lai vong lap tu chu."""
        self.avoid_running = not self.avoid_running
        if self.avoid_running:
            self.actuator.setMode("avoid")
        else:
            self.actuator.setMode("idle")

    def _reset_avoid_position(self):
        self.avoid_running = False
        self.actuator.setMode("idle")
        self.avoid_robot_grid    = [self.map_size[0] // 2, self.map_size[1] // 2]
        self.avoid_robot_heading = 90
        self.avoid_last_action   = None
        self.avoid_front_blocked = None
        self.avoid_visited = {tuple(self.avoid_robot_grid)}
        self._init_amr_for_screen(SCREEN_AVOID)

    # ------------------------------------------------------------------
    # MAZE
    # ------------------------------------------------------------------
    def _start_new_maze(self, auto_run=True):
        """Sinh me cung moi voi kich thuoc self.map_size hien tai.
        auto_run=True: bat dau gui buoc ngay (dung khi nguoi dung bam
        nut 'Me cung moi' luc dang chay). auto_run=False: chi tinh duong
        di va cho nguoi dung bam 'Bat dau' (dung khi vua vao man hinh
        Maze hoac vua doi kich co ma tran)."""
        self.map = Maps(mapSize=self.map_size)
        solvable = self.map.generateMaze(self.maze_start, self.maze_goal, max_retry=300)
        if not solvable:
            self.map.map[self.maze_start[0]][self.maze_start[1]] = 0
            self.map.map[self.maze_goal[0]][self.maze_goal[1]]   = 0

        path = astar(self.map, self.maze_start, self.maze_goal)
        self.maze_path               = path or []
        # QUAN TRONG: reset heading ve gia tri ban dau (90 = huong "tien"
        # mac dinh luc robot duoc dat lai vi tri xuat phat) TRUOC khi tinh
        # pathToActions. Neu khong reset, me cung moi se ke thua heading
        # cuoi cung cua me cung truoc (vd 180 neu vua quay trai o buoc
        # cuoi) -> toan bo chuoi lenh re trai/phai duoc tinh sai ngay tu
        # buoc dau, vi pathToActions dung initial_heading de suy ra goc
        # quay tuong doi cho tung buoc.
        self.maze_robot_heading      = 90
        self.maze_actions            = pathToActions(path, initial_heading=self.maze_robot_heading) if path else []
        self.maze_action_index       = 0
        self.maze_waiting_step_done  = False
        self.maze_completed          = False
        self.maze_robot_grid         = list(self.maze_start)
        self.maze_visited            = {self.maze_start}

        self.actuator.setMode("maze")
        self.maze_running = auto_run
        if auto_run:
            self._send_next_maze_step()

    def _send_next_maze_step(self):
        if self.maze_waiting_step_done:
            return
        if self.maze_action_index >= len(self.maze_actions):
            return
        action_data = self.maze_actions[self.maze_action_index]
        is_last = self.maze_action_index == len(self.maze_actions) - 1
        self.actuator.mazeStep(action_data["action"], is_last=is_last)
        self.maze_waiting_step_done = True

    def _toggle_maze_running(self):
        """Bat dau / Tam dung che do me cung. Vi ESP32 cho 1 buoc roi moi
        cho lenh tiep (handshake step_done), Tam dung chi can ngung gui
        buoc moi - robot tu dung lai dung vi tri sau khi hoan tat buoc
        dang chay (khong bi cat ngang giua duong)."""
        if self.maze_completed:
            return
        self.maze_running = not self.maze_running
        if self.maze_running:
            self._send_next_maze_step()

    def _update_maze(self):
        for event in self.input.raw_events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.maze_run_buttons.handle_click(event.pos)
                if action == "toggle":
                    self._toggle_maze_running()
                    continue
                elif action == "reset":
                    self._start_new_maze(auto_run=False)
                    continue
            result = self.maze_size_panel.handle_event(event)
            if result and result[0] == "apply":
                self._apply_new_map_size(result[1])
                return

        for key in self.input.key_down_events:
            if key == pygame.K_ESCAPE:
                self._back_to_menu()
                return
            elif key == pygame.K_r:
                self._start_new_maze(auto_run=False)

    # ------------------------------------------------------------------
    # SETTINGS
    # ------------------------------------------------------------------
    def _update_settings(self):
        for event in self.input.raw_events:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.settings_screen.handle_reboot_click(event.pos):
                    continue
            result = self.settings_screen.handle_event(event)
            if result == "back":
                self.screen_state = SCREEN_MENU
                return
        self.settings_screen.update()

    # ------------------------------------------------------------------
    # DRAW
    # ------------------------------------------------------------------
    def _draw(self):
        self.graphic.screen.fill((255, 255, 255))
        if self.screen_state == SCREEN_MENU:
            self._draw_menu()
        elif self.screen_state == SCREEN_MANUAL:
            self._draw_manual()
        elif self.screen_state == SCREEN_AVOID:
            self._draw_avoid()
        elif self.screen_state == SCREEN_MAZE:
            self._draw_maze()
        elif self.screen_state == SCREEN_SETTINGS:
            self._draw_settings()
        # Bang thong bao WiFi hien thi tren moi man hinh
        self._draw_wifi_log_panel()

    # ------------------------------------------------------------------
    # Bang thong bao WiFi
    # Sua: truoc day dat o goc duoi-trai -> de len ma tran. Gio luon dat
    # trong cot thong so ben phai (duoi cung, duoi cac panel/nut khac) khi
    # dang o Manual/Avoid/Maze; o Menu/Settings (khong co ma tran) van
    # dat goc duoi-phai nhu cu.
    # ------------------------------------------------------------------
    def _draw_wifi_log_panel(self):
        if not self.wifi_log:
            return
        screen  = self.graphic.screen
        font    = self.graphic.font_small
        sw, sh  = screen.get_width(), screen.get_height()

        has_map_screen = self.screen_state in (SCREEN_MANUAL, SCREEN_AVOID, SCREEN_MAZE)

        row_h    = 18
        padding  = 8
        n_lines  = len(self.wifi_log)
        panel_h  = n_lines * row_h + padding * 2 + 22  # 22 = header

        if has_map_screen:
            # Cot ben phai: cung be rong voi panel/nut khac (260), dat
            # ngay duoi panel cuoi cung da ve (_right_col_bottom), khong
            # bao gio de len vung ma tran ben trai.
            panel_w = 260
            panel_x = sw - 280 + 10
            panel_y = getattr(self, "_right_col_bottom", 10) + 16
            # Neu khong du cho phia duoi man hinh, cho cuon len (van giu
            # trong cot phai, khong tran sang vung ma tran)
            max_y = sh - panel_h - 10
            if panel_y > max_y:
                panel_y = max(10, max_y)
        else:
            panel_w = min(580, sw - 20)
            panel_x = sw - panel_w - 10
            panel_y = sh - panel_h - 10

        # Nen ban trong
        surf = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        surf.fill((20, 20, 20, 190))
        screen.blit(surf, (panel_x, panel_y))

        # Vien ngoai
        pygame.draw.rect(screen, (80, 80, 80),
                         pygame.Rect(panel_x, panel_y, panel_w, panel_h), 1)

        # Tieu de
        title_surf = font.render("  Trang thai WiFi / WS", True, (200, 200, 200))
        screen.blit(title_surf, (panel_x + padding, panel_y + padding))

        # Duong ke ngang duoi tieu de
        pygame.draw.line(screen, (80, 80, 80),
                         (panel_x, panel_y + 22),
                         (panel_x + panel_w, panel_y + 22), 1)

        # Cac dong log (moi nhat o duoi)
        y = panel_y + 22 + padding
        for entry in self.wifi_log:
            line = f"[{entry['time']}] {entry['msg']}"
            # Cat bo neu qua dai
            max_chars = (panel_w - padding * 2) // 8
            if len(line) > max_chars:
                line = line[:max_chars - 1] + "…"
            txt = font.render(line, True, entry["color"])
            screen.blit(txt, (panel_x + padding, y))
            y += row_h

    # ------------------------------------------------------------------
    def _draw_connection_badge(self):
        """Badge nho o goc duoi phai (van giu cho man hinh khong co panel)."""
        state = self.connection_status.get("state", "connecting")
        color = {
            "AP_MODE":        (200, 150, 0),
            "STA_MODE":       (0, 150, 0),
            "wifi_connecting":(200, 150, 0),
            "wifi_connected": (0, 150, 0),
            "wifi_failed":    (200, 0, 0),
            "connecting":     (150, 150, 150),
        }.get(state, (150, 150, 150))
        ip_str = ""
        if self.connection_status.get("ip"):
            ip_str = f"  {self.connection_status['ip']}"
        text = self.graphic.font_small.render(
            f"WS: {state}{ip_str}", True, color)
        sw = self.graphic.screen.get_width()
        sh = self.graphic.screen.get_height()
        self.graphic.screen.blit(text, (sw - text.get_width() - 10, sh - 24))

    def _draw_menu(self):
        self.graphic.drawTitle("AMR Robot - Chon che do Dieu khien")
        mouse_pos = pygame.mouse.get_pos()
        for index, btn in enumerate(self.menu_buttons):
            hovered  = btn["rect"].collidepoint(mouse_pos)
            selected = index == self.menu_selected_index
            self.graphic.drawButton(btn["rect"], btn["label"],
                                    hovered=hovered, selected=selected)
        self.graphic.drawButton(self.settings_button_rect, "Settings")
        self._draw_connection_badge()

    def _draw_back_hint(self):
        text = self.graphic.font_small.render("ESC: quay lai Menu", True, (100, 100, 100))
        sh = self.graphic.screen.get_height()
        self.graphic.screen.blit(text, (20, sh - 24))

    def _draw_manual(self):
        map_w = self.graphic.screen.get_width() - 280
        self.graphic.drawMap(self.map.map, area_width=map_w,
                             visited_cells=self.manual_visited)
        self.amr.setGridPos(*self.manual_robot_grid)
        self.amr.pos     = list(self._grid_to_pixel_area(*self.manual_robot_grid, map_w))
        self.amr.heading = self.manual_robot_heading
        self.graphic.drawAmr(self.amr)

        panel_rect = pygame.Rect(map_w + 10, 10, 260, 220)
        lines = [
            "CHE DO: Dieu khien thu cong",
            "Phim: WASD / Mui ten",
            f"Lenh: {self.manual_last_command or '-'}",
            f"Heading: {self.manual_robot_heading}",
            f"Vi tri: {tuple(self.manual_robot_grid)}",
            f"Da di: {len(self.manual_visited)} o",
            "",
            f"WS: {self.connection_status.get('state')}",
        ]
        self.graphic.drawTelemetryPanel(panel_rect, lines)
        self.graphic.drawVisitedLegend(map_w + 22, panel_rect.bottom + 8)

        # ---- Panel kich co ma tran (duoi legend) ----
        size_rect = self.manual_size_panel.build(map_w + 10, panel_rect.bottom + 34, 260)
        self.manual_size_panel.draw()
        self._right_col_bottom = size_rect.bottom

    def _draw_avoid(self):
        map_w = self.graphic.screen.get_width() - 280
        self.graphic.drawMap(self.map.map, area_width=map_w,
                             visited_cells=self.avoid_visited)
        self.amr.setGridPos(*self.avoid_robot_grid)
        self.amr.pos     = list(self._grid_to_pixel_area(*self.avoid_robot_grid, map_w))
        self.amr.heading = self.avoid_robot_heading
        self.graphic.drawAmr(self.amr)

        panel_rect = pygame.Rect(map_w + 10, 10, 260, 220)
        run_label = "Dang chay (ESP32 tu chu)" if self.avoid_running else "Da tam dung"
        lines = [
            "CHE DO: Tranh vat can",
            run_label,
            f"Hanh dong: {self.avoid_last_action or '-'}",
            f"Phia truoc: {self.avoid_front_blocked}",
            f"Heading: {self.avoid_robot_heading}",
            f"Da di: {len(self.avoid_visited)} o",
            "",
            f"WS: {self.connection_status.get('state')}",
        ]
        self.graphic.drawTelemetryPanel(panel_rect, lines)
        self.graphic.drawVisitedLegend(map_w + 22, panel_rect.bottom + 8)

        # ---- Nut Bat dau/Tam dung + Dat lai (duoi legend) ----
        btn_top = panel_rect.bottom + 34
        btn_rect = self.avoid_run_buttons.build(map_w + 10, btn_top, 260)
        self.avoid_run_buttons.draw(self.avoid_running)

        # ---- Panel kich co ma tran (duoi nut) ----
        size_rect = self.avoid_size_panel.build(map_w + 10, btn_rect.bottom + 16, 260)
        self.avoid_size_panel.draw()
        self._right_col_bottom = size_rect.bottom

    def _draw_maze(self):
        map_w = self.graphic.screen.get_width() - 280
        self.graphic.drawMap(self.map.map, area_width=map_w,
                             visited_cells=self.maze_visited)
        self.graphic.drawGoal(self.map.map, self.maze_goal[0], self.maze_goal[1],
                              area_width=map_w)
        self.amr.setGridPos(*self.maze_robot_grid)
        self.amr.pos     = list(self._grid_to_pixel_area(*self.maze_robot_grid, map_w))
        self.amr.heading = self.maze_robot_heading
        self.graphic.drawAmr(self.amr)

        panel_rect = pygame.Rect(map_w + 10, 10, 260, 240)
        status_text = (
            "DA HOAN THANH" if self.maze_completed else
            "Cho ESP32..."  if self.maze_waiting_step_done else
            "Dang chay"     if self.maze_running else
            "Da tam dung"
        )
        lines = [
            "CHE DO: Me cung",
            f"Buoc: {self.maze_action_index}/{len(self.maze_actions)}",
            f"Trang thai: {status_text}",
            f"Vi tri: {tuple(self.maze_robot_grid)}",
            f"Dich: {self.maze_goal}",
            f"Da di: {len(self.maze_visited)} o",
        ]
        self.graphic.drawTelemetryPanel(panel_rect, lines)
        self.graphic.drawVisitedLegend(map_w + 22, panel_rect.bottom + 8)

        # ---- Nut Bat dau/Tam dung + Me cung moi (duoi legend) ----
        btn_top = panel_rect.bottom + 34
        btn_rect = self.maze_run_buttons.build(map_w + 10, btn_top, 260)
        self.maze_run_buttons.draw(self.maze_running)

        # ---- Panel kich co ma tran (duoi nut) ----
        size_rect = self.maze_size_panel.build(map_w + 10, btn_rect.bottom + 16, 260)
        self.maze_size_panel.draw()
        self._right_col_bottom = size_rect.bottom

    def _draw_settings(self):
        self.settings_screen.draw()

    def _grid_to_pixel_area(self, row, col, area_width):
        return turn2pixel(
            self.map.map,
            self.graphic.screen.get_height(),
            area_width,
            row, col,
        )
