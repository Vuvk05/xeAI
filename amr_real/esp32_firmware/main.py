"""
main.py (ESP32 firmware entrypoint)
Khoi tao hardware tu config -> khoi tao WifiManager (AP_MODE truoc) ->
khoi tao WebSocketServer -> route JSON command toi wifi_manager/config/
state_machine -> chay vong lap uasyncio vinh vien.

Giao thuc JSON (tu Desktop -> ESP32), field "type":
  {"type": "wifi_connect", "ssid": "...", "password": "..."}
  {"type": "update_config", "section": "gpio"|"params"|"wifi", "data": {...}}
  {"type": "save_and_reboot"}
  {"type": "set_mode", "mode": "manual"|"avoid"|"maze"}
  {"type": "manual_command", "command": "forward"|"backward"|"left"|"right"|"stop"}
  {"type": "maze_step", "step": {"action": "forward"|"left"|"right"}, "is_last": false}
  {"type": "get_status"}

Tu ESP32 -> Desktop ("event"):
  {"event": "wifi_connecting"|"wifi_connected"|"wifi_failed"|"wifi_fallback_ap", ...}
  {"event": "config_saved", "requires_reboot": true/false}
  {"event": "mode_changed", "mode": "..."}
  {"event": "telemetry", ...}
  {"event": "step_done", ...}
  {"event": "maze_completed"}
  {"event": "status", ...}
  {"event": "error", "message": "..."}
"""
import machine
import uasyncio as asyncio
import ujson as json

from config import Config
from motor import MotorDriver
from ultrasonic import Ultrasonic
from servo_scan import ServoScanner
from wifi_manager import WifiManager
from state_machine import StateMachine
from ws_server import WebSocketServer

config = Config()
motor = MotorDriver(config)
ultrasonic = Ultrasonic(config)
servo = ServoScanner(config)

ws_server = WebSocketServer(port=81)
wifi = WifiManager(config)


async def send_event(event, data=None):
    payload = {"event": event}
    if data:
        payload.update(data)
    await ws_server.broadcast(payload)


wifi.set_notifier(send_event)
state_machine = StateMachine(config, motor, ultrasonic, servo, send_event)


# ----------------------------------------------------------------------
# Routing lenh JSON nhan tu desktop
# ----------------------------------------------------------------------
async def on_message(ws, raw_text):
    try:
        msg = json.loads(raw_text)
    except ValueError:
        await ws.send_json({"event": "error", "message": "invalid_json"})
        return

    mtype = msg.get("type")

    try:
        if mtype == "wifi_connect":
            asyncio.create_task(
                wifi.connect_sta(msg.get("ssid"), msg.get("password"))
            )

        elif mtype == "update_config":
            section = msg.get("section")
            data = msg.get("data", {})
            if section in ("gpio", "wifi"):
                # gpio/wifi can luu va reboot de ap dung an toan
                config.update(section, data)
                await ws.send_json(
                    {"event": "config_saved", "requires_reboot": True}
                )
            elif section == "params":
                config.update(section, data)
                # ap dung ngay khong can reboot
                motor.reload_duty(config)
                ultrasonic.reload_threshold(config)
                servo.reload_angles(config)
                await ws.send_json(
                    {"event": "config_saved", "requires_reboot": False}
                )
            else:
                await ws.send_json(
                    {"event": "error", "message": "unknown_config_section"}
                )

        elif mtype == "save_and_reboot":
            config.save()
            await ws.send_json({"event": "rebooting"})
            await asyncio.sleep_ms(500)
            machine.reset()

        elif mtype == "set_mode":
            mode = msg.get("mode")
            if mode in ("manual", "avoid", "maze", "idle"):
                await state_machine.set_mode(mode)
            else:
                await ws.send_json({"event": "error", "message": "unknown_mode"})

        elif mtype == "manual_command":
            await state_machine.handle_manual_command(msg.get("command"))

        elif mtype == "maze_step":
            await state_machine.handle_maze_step(
                msg.get("step", {}), is_last=msg.get("is_last", False)
            )

        elif mtype == "get_status":
            status = wifi.status()
            status["mode"] = state_machine.mode
            # GUI TOAN BO config de desktop hien thi "gia tri hien tai"
            # trong man hinh Settings (muc wifi/gpio/params)
            status["config"] = config.to_dict()
            await ws.send_json({"event": "status", "data": status})

        else:
            await ws.send_json({"event": "error", "message": "unknown_type"})

    except Exception as e:
        print("on_message error:", e)
        await ws.send_json({"event": "error", "message": str(e)})


async def on_connect(ws):
    print("Desktop connected")
    status = wifi.status()
    status["mode"] = state_machine.mode
    # gui config de Settings hien "gia tri hien tai" ngay khi ket noi
    status["config"] = config.to_dict()
    await ws.send_json({"event": "status", "data": status})


async def on_disconnect(_):
    print("Desktop disconnected")


ws_server.on_connect = on_connect
ws_server.on_message = on_message
ws_server.on_disconnect = on_disconnect


async def main():
    # luon vao AP_MODE truoc
    wifi.start_ap()
    await ws_server.start()
    print("Ready. Connect to AP and open ws://192.168.4.1:81/")

    while True:
        await asyncio.sleep(1)


asyncio.run(main())
