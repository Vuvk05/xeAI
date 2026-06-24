"""
state_machine.py
3 che do dieu khien robot, dung theo dung so do thuat toan:
  - MANUAL : nhan lenh tu desktop (di thang/re trai/re phai/lui), L298 thuc
             thi truc tiep tung lenh, ESP32 khong tu chu.
  - AVOID  : ESP32 tu chu hoan toan (khong phu thuoc WiFi). Servo quet
             phia truoc -> phai -> trai theo dung thu tu trong flowchart,
             ra quyet dinh, dieu khien motor, dinh ky gui telemetry ve
             desktop de hien thi (khong cho lenh dieu khien).
  - MAZE   : Desktop chay A* va gui tung buoc mot (forward/left/right),
             ESP32 thuc thi 1 buoc, bao "step_done", cho buoc ke tiep.
             Robot khong bao gio "di truoc lenh" neu mang lag.

state_machine khong tu lam WiFi/JSON - no nhan lenh da parse tu ws_server
(qua main.py) va goi callback gui telemetry nguoc ve desktop.
"""
import uasyncio as asyncio

MODE_MANUAL = "manual"
MODE_AVOID = "avoid"
MODE_MAZE = "maze"
MODE_IDLE = "idle"


class StateMachine(object):
    def __init__(self, config, motor, ultrasonic, servo, send_event):
        """
        send_event: async def(event:str, data:dict) -> gui JSON telemetry/
                    thong bao ve desktop qua WebSocket.
        """
        self.config = config
        self.motor = motor
        self.ultrasonic = ultrasonic
        self.servo = servo
        self.send_event = send_event

        self.mode = MODE_IDLE
        self._avoid_task = None
        self._running = False
        # task gui telemetry dinh ky trong luc giu lenh manual (xem
        # handle_manual_command / _manual_repeat_loop)
        self._manual_repeat_task = None

        # heading kieu sim: 0=phai(dong), 90=tien(xuong), 180=trai, 270=lui(len)
        self.heading = 90
        self.last_decision = 90

    # ----------------------------------------------------------------
    # Dieu khien chuyen mode tu lenh "set_mode" cua desktop
    # ----------------------------------------------------------------
    async def set_mode(self, new_mode):
        await self.stop_current_mode()
        self.mode = new_mode
        if new_mode == MODE_AVOID:
            self._running = True
            self._avoid_task = asyncio.create_task(self._avoid_loop())
        await self.send_event("mode_changed", {"mode": self.mode})

    async def stop_current_mode(self):
        self._running = False
        if self._avoid_task is not None:
            try:
                self._avoid_task.cancel()
            except Exception:
                pass
            self._avoid_task = None
        await self._stop_manual_repeat()
        self.motor.stop()

    # ----------------------------------------------------------------
    # MANUAL MODE
    # Flowchart: Nhan lenh -> L298 nhan lenh va thuc thi -> Tinh heading
    # va toc do -> Cap nhat ma tran duong di -> Dung che do?
    # ----------------------------------------------------------------
    async def handle_manual_command(self, command):
        """command: 'forward' | 'backward' | 'left' | 'right' | 'stop'"""
        if self.mode != MODE_MANUAL:
            return
        # Huy vong lap telemetry dinh ky cua lenh truoc (neu co) truoc khi
        # thuc thi lenh moi - tranh 2 task chay song song bao sai du lieu.
        await self._stop_manual_repeat()

        # L298 nhan lenh va thuc thi
        self.motor.execute(command)
        # Tinh heading va toc do
        heading_map = {"forward": 90, "backward": 270, "left": 180, "right": 0}
        if command in heading_map:
            self.heading = heading_map[command]
        # Cap nhat ma tran duong di -> bao ve desktop de desktop tu cap nhat
        # ma tran/hien thi (desktop giu state ma tran, ESP32 chi bao dong thai)
        await self.send_event(
            "telemetry",
            {"mode": MODE_MANUAL, "command": command, "heading": self.heading},
        )

        # Xe thuc chay LIEN TUC (motor.execute khong block, khong tu dung)
        # cho den khi co lenh moi (vd buong phim -> "stop"). Neu chi bao
        # telemetry 1 lan duy nhat luc bam phim, luoi ao chi nhich 1 o/1
        # goc 90 do roi dung yen, trong khi xe thuc van di/quay tiep ->
        # lech vi tri rat nhanh khi giu phim lau. -> Tu lap lai telemetry
        # moi "1 don vi" di chuyen (1 o voi forward/backward, 90 do voi
        # left/right) cho toi khi nhan lenh khac, de luoi ao "dem" dung
        # so o/goc xe thuc da di duoc theo thoi gian giu phim.
        if command in ("forward", "backward", "left", "right"):
            self._manual_repeat_task = asyncio.create_task(
                self._manual_repeat_loop(command))

    async def _stop_manual_repeat(self):
        if self._manual_repeat_task is not None:
            try:
                self._manual_repeat_task.cancel()
            except Exception:
                pass
            self._manual_repeat_task = None

    async def _manual_repeat_loop(self, command):
        params  = self.config.get("params")
        cell_ms = params.get("cell_travel_ms", 700)
        turn_ms = params.get("turn90_ms", 350)
        interval_ms = cell_ms if command in ("forward", "backward") else turn_ms
        try:
            while True:
                await asyncio.sleep_ms(interval_ms)
                if self.mode != MODE_MANUAL:
                    return
                await self.send_event(
                    "telemetry",
                    {"mode": MODE_MANUAL, "command": command, "heading": self.heading},
                )
        except asyncio.CancelledError:
            pass

    # ----------------------------------------------------------------
    # AVOID MODE (tu chu, vong lap nen rieng)
    # Flowchart:
    #   Quet phia truoc -> co vat can?
    #     khong -> Di thang
    #     co -> Quet ben phai -> co vat can?
    #         khong -> Re phai
    #         dung(co) -> Quet ben trai -> co vat can?
    #             khong -> Re trai
    #             dung(co) -> Quay xe
    #   -> Tinh heading va toc do -> Cap nhat ma tran duong di -> Dung che do?
    #      khong -> lap lai "Quet phia truoc"
    # ----------------------------------------------------------------
    async def _avoid_loop(self):
        gpio_params = self.config.get("params")
        cell_ms = gpio_params.get("cell_travel_ms", 700)
        turn90_ms = gpio_params.get("turn90_ms", 350)
        turn180_ms = gpio_params.get("turn180_ms", 700)

        while self._running and self.mode == MODE_AVOID:
            # --- Quet phia truoc ---
            await self.servo.scan_async(self.servo.angle_center)
            front_d = self.ultrasonic.distance_cm()
            front_blocked = (front_d is not None and front_d <= self.ultrasonic.threshold_cm)
            print("[avoid] quet GIUA  goc={} -> distance={} blocked={}".format(
                self.servo.angle_center, front_d, front_blocked))

            action = None
            if not front_blocked:
                action = "forward"
            else:
                # --- Quet ben phai ---
                await self.servo.scan_async(self.servo.angle_right)
                right_d = self.ultrasonic.distance_cm()
                right_blocked = (right_d is not None and right_d <= self.ultrasonic.threshold_cm)
                print("[avoid] quet PHAI  goc={} -> distance={} blocked={}".format(
                    self.servo.angle_right, right_d, right_blocked))
                if not right_blocked:
                    action = "right"
                else:
                    # --- Quet ben trai ---
                    await self.servo.scan_async(self.servo.angle_left)
                    left_d = self.ultrasonic.distance_cm()
                    left_blocked = (left_d is not None and left_d <= self.ultrasonic.threshold_cm)
                    print("[avoid] quet TRAI  goc={} -> distance={} blocked={}".format(
                        self.servo.angle_left, left_d, left_blocked))
                    if not left_blocked:
                        action = "left"
                    else:
                        action = "turn_around"

            # dua servo ve giua de lan quet sau bat dau dung huong
            await self.servo.scan_async(self.servo.angle_center, settle_ms=100)

            # --- Thuc thi hanh dong + Tinh heading va toc do ---
            heading_map = {"forward": 90, "right": 0, "left": 180, "turn_around": 270}
            self.heading = heading_map[action]

            if action == "forward":
                self.motor.forward()
                await asyncio.sleep_ms(cell_ms)
            elif action == "right":
                self.motor.turn_right()
                await asyncio.sleep_ms(turn90_ms)
            elif action == "left":
                self.motor.turn_left()
                await asyncio.sleep_ms(turn90_ms)
            elif action == "turn_around":
                self.motor.turn_right()
                await asyncio.sleep_ms(turn180_ms)
            self.motor.stop()

            # --- Cap nhat ma tran duong di: bao telemetry ve desktop ---
            await self.send_event(
                "telemetry",
                {
                    "mode": MODE_AVOID,
                    "action": action,
                    "heading": self.heading,
                    "front_blocked": front_blocked,
                },
            )

            # --- Dung che do? --- kiem tra o dau vong lap ke tiep (self._running)
            await asyncio.sleep_ms(20)

    # ----------------------------------------------------------------
    # MAZE MODE
    # Flowchart: Nhap du lieu ban do (desktop A* xong, gui tung buoc) ->
    #   Xac dinh buoc di chuyen (lenh tu desktop) -> Thuc hien hanh dong
    #   (di thang/re trai/re phai) -> Tinh heading va toc do -> Cap nhat
    #   ma tran -> Buoc cuoi cung? dung -> Thong bao hoan thanh
    #            khong -> lap lai Xac dinh buoc di chuyen (desktop gui tiep)
    # ESP32 chi thuc thi 1 buoc roi bao step_done, cho lenh ke tiep tu
    # desktop (handshake, khong di truoc lenh).
    # ----------------------------------------------------------------
    async def handle_maze_step(self, step, is_last=False):
        """
        step: dict {'action': 'forward'|'left'|'right', ...}
        Thuc hien 1 buoc, gui 'step_done' (va 'maze_completed' neu is_last).
        """
        if self.mode != MODE_MAZE:
            return

        gpio_params = self.config.get("params")
        cell_ms = gpio_params.get("cell_travel_ms", 700)
        turn90_ms = gpio_params.get("turn90_ms", 350)
        turn180_ms = gpio_params.get("turn180_ms", 700)

        action = step.get("action", "forward")
        heading_map = {"forward": 90, "right": 0, "left": 180, "backward": 270}
        self.heading = heading_map.get(action, self.heading)

        # --- Thuc hien hanh dong ---
        if action == "forward":
            self.motor.forward()
            await asyncio.sleep_ms(cell_ms)
        elif action == "right":
            self.motor.turn_right()
            await asyncio.sleep_ms(turn90_ms)
            self.motor.forward()
            await asyncio.sleep_ms(cell_ms)
        elif action == "left":
            self.motor.turn_left()
            await asyncio.sleep_ms(turn90_ms)
            self.motor.forward()
            await asyncio.sleep_ms(cell_ms)
        elif action == "backward":
            # Quay 180 do roi tien 1 o (quay dau an toan hon lui mu vi
            # servo/sensor huong ve phia truoc).
            self.motor.turn_right()
            await asyncio.sleep_ms(turn180_ms)
            self.motor.forward()
            await asyncio.sleep_ms(cell_ms)
        self.motor.stop()

        # --- Tinh heading va toc do + Cap nhat ma tran: bao ve desktop ---
        await self.send_event(
            "step_done",
            {"mode": MODE_MAZE, "action": action, "heading": self.heading},
        )

        # --- Buoc cuoi cung? ---
        if is_last:
            await self.send_event("maze_completed", {})
