# ESP32 Firmware — AMR Robot

Firmware MicroPython cho ESP32, điều khiển robot 3 chế độ (thủ công / tránh
vật cản / mê cung), giao tiếp với Desktop app qua WebSocket.

## 1. Cấu trúc file

```
esp32_firmware/
├── boot.py            # tối giản, chạy đầu tiên khi ESP32 khởi động
├── main.py             # entrypoint chính: khởi tạo mọi thứ, vòng lặp uasyncio
├── config.py           # đọc/ghi config.json trên flash (tự sinh nếu chưa có)
├── motor.py            # MotorDriver - điều khiển L298 (2 motor DC)
├── ultrasonic.py        # Ultrasonic - đo khoảng cách bằng SFR05
├── servo_scan.py         # ServoScanner - quay servo SG90 quét trái/giữa/phải
├── wifi_manager.py       # AP_MODE -> STA_CONNECTING -> STA_MODE + fallback
├── ws_server.py          # WebSocket server viết bằng uasyncio thuần
└── state_machine.py      # logic 3 chế độ: manual / avoid / maze
```

> **Lưu ý quan trọng:** thay vì dùng thư viện ngoài `microdot`/`microdot_ws`
> (vốn thay đổi API qua từng version và không tối ưu cho MicroPython), mình
> tự viết `ws_server.py` — một WebSocket server tối giản chạy trực tiếp trên
> `uasyncio`. Vẫn đúng chuẩn giao thức WebSocket (RFC 6455), đã test kỹ
> handshake + framing, nhẹ hơn và dễ kiểm soát/debug hơn nhiều so với việc
> phải patch lại thư viện ngoài cho từng bản ESP32 MicroPython.

## 2. Yêu cầu phần cứng (theo sơ đồ ghép nối)

| Thiết bị      | Chân ESP32 | Ghi chú                  |
|---------------|-----------|---------------------------|
| SFR05 Trig    | D18       |                            |
| SFR05 Echo    | D19       |                            |
| SG90 Signal   | D15       |                            |
| L298 ENA      | D33       | PWM tốc độ motor trái      |
| L298 INA      | D26       | hướng motor trái           |
| L298 INB      | D25       | hướng motor trái           |
| L298 ENB      | D32       | PWM tốc độ motor phải      |
| L298 INC      | D14       | hướng motor phải           |
| L298 IND      | D27       | hướng motor phải           |

> **Lưu ý:** mapping GPIO ở trên đã khớp với cách đấu dây thực tế của bộ
> khung robot này: OUTA/OUTB của L298 nối ra bánh **phải**, OUTC/OUTD nối
> ra bánh **trái**. Vì vậy "motor trái" trong code (`ena/ina/inb`) được
> gán cho cặp pin D33/D26/D25 (vốn nối tới OUTB - bánh trái), còn
> "motor phải" (`enb/inc/ind`) gán cho D32/D14/D27 (OUTA - bánh phải).
> Nếu bạn build lại khung xe khác và OUTA/OUTB nối đúng ra bánh trái như
> số đồ chuẩn của L298, hãy đổi lại 2 cặp GPIO này cho khớp.

Tất cả pin đều cấu hình được lại qua `config.json` / lệnh `update_config`
(section `"gpio"`), không cần sửa code.

## 3. Cài đặt MicroPython lên ESP32

Nếu ESP32 chưa có firmware MicroPython:

```bash
pip install esptool --break-system-packages
# tải firmware MicroPython phù hợp tại micropython.org/download/ESP32_GENERIC/
esptool.py --chip esp32 --port /dev/ttyUSB0 erase_flash
esptool.py --chip esp32 --port /dev/ttyUSB0 write_flash -z 0x1000 ESP32_GENERIC-xxxxxx.bin
```

## 4. Nạp firmware bằng `mpremote`

```bash
pip install mpremote --break-system-packages

# (tùy chọn) kiểm tra board đang kết nối
mpremote connect /dev/ttyUSB0 ls

# copy toàn bộ file .py vào board
mpremote connect /dev/ttyUSB0 cp boot.py :boot.py
mpremote connect /dev/ttyUSB0 cp config.py :config.py
mpremote connect /dev/ttyUSB0 cp motor.py :motor.py
mpremote connect /dev/ttyUSB0 cp ultrasonic.py :ultrasonic.py
mpremote connect /dev/ttyUSB0 cp servo_scan.py :servo_scan.py
mpremote connect /dev/ttyUSB0 cp wifi_manager.py :wifi_manager.py
mpremote connect /dev/ttyUSB0 cp ws_server.py :ws_server.py
mpremote connect /dev/ttyUSB0 cp state_machine.py :state_machine.py
mpremote connect /dev/ttyUSB0 cp main.py :main.py

# khởi động lại board và xem log trực tiếp
mpremote connect /dev/ttyUSB0 reset
mpremote connect /dev/ttyUSB0 repl
```

Hoặc copy 1 lệnh cho cả thư mục (mpremote >= 1.20 hỗ trợ `cp -r`):

```bash
mpremote connect /dev/ttyUSB0 cp -r . :
mpremote connect /dev/ttyUSB0 reset
```

Sau khi reset, log REPL sẽ in:
```
AP started: AMR-Robot ('192.168.4.1', '255.255.255.0', ...)
WebSocket server listening on port 81
Ready. Connect to AP and open ws://192.168.4.1:81/
```

## 5. Kết nối từ máy tính

1. Kết nối WiFi máy tính vào AP `AMR-Robot` (mật khẩu mặc định `12345678`,
   đổi được qua `config.json` hoặc Settings sau này).
2. Desktop app mở WebSocket tới `ws://192.168.4.1:81/`.

## 6. Giao thức WebSocket (JSON)

### Desktop → ESP32 (field `"type"`)

| type             | Field thêm                              | Mô tả |
|------------------|-------------------------------------------|-------|
| `wifi_connect`     | `ssid`, `password`                          | Yêu cầu ESP32 chuyển sang STA, kết nối WiFi nhà |
| `update_config`    | `section` (`gpio`\|`wifi`\|`params`), `data` | Cập nhật config |
| `save_and_reboot`  | —                                           | Lưu config hiện tại + reboot |
| `set_mode`         | `mode` (`manual`\|`avoid`\|`maze`\|`idle`)    | Chuyển chế độ điều khiển |
| `manual_command`   | `command` (`forward`\|`backward`\|`left`\|`right`\|`stop`) | Lệnh thủ công (chỉ có tác dụng ở mode `manual`) |
| `maze_step`        | `step: {"action": "forward"\|"left"\|"right"}`, `is_last` | 1 bước trong mê cung (chỉ có tác dụng ở mode `maze`) |
| `get_status`       | —                                           | Yêu cầu trạng thái hiện tại |

### ESP32 → Desktop (field `"event"`)

| event              | Field thêm                          | Khi nào gửi |
|--------------------|---------------------------------------|--------------|
| `wifi_connecting`    | `ssid`                                | Bắt đầu thử kết nối STA |
| `wifi_connected`     | `ip`, `ssid`                          | Kết nối STA thành công (AP vẫn bật ~3s rồi tắt) |
| `wifi_failed`        | `reason` (`timeout`\|`no_ssid`\|`connect_error`) | Kết nối STA thất bại, đã fallback AP |
| `wifi_fallback_ap`   | —                                     | Đang ở STA nhưng mất kết nối quá lâu, tự quay về AP |
| `config_saved`       | `requires_reboot` (bool)              | Sau khi `update_config` |
| `rebooting`          | —                                     | Trước khi `machine.reset()` |
| `mode_changed`       | `mode`                                | Sau khi `set_mode` |
| `telemetry`          | tuỳ mode (xem `state_machine.py`)     | Mỗi lần có hành động ở mode `manual`/`avoid` |
| `step_done`          | `mode`, `action`, `heading`           | Sau mỗi bước ở mode `maze` |
| `maze_completed`     | —                                     | Sau bước cuối ở mode `maze` |
| `status`             | `data: {state, ip/ap_ip, mode}`        | Lúc connect hoặc khi `get_status` |
| `error`              | `message`                             | Lệnh lỗi/không hợp lệ |

## 7. Lưu ý khi test

- Chế độ `avoid` chạy hoàn toàn tự chủ trên ESP32 (không cần lệnh từ
  Desktop), chỉ gửi `telemetry` để Desktop hiển thị — đúng theo mô tả
  "tay chân + phản xạ nhanh" trong tài liệu gốc.
- Chế độ `maze` luôn đợi `step_done` gửi xong rồi mới chờ `maze_step` kế
  tiếp — Desktop phải đợi `step_done` trước khi gửi bước mới, không gửi
  dồn nhiều bước cùng lúc.
- File `config.json` tự sinh ở lần boot đầu nếu chưa tồn tại, có thể xoá để
  reset về mặc định:
  ```bash
  mpremote connect /dev/ttyUSB0 rm :config.json
  mpremote connect /dev/ttyUSB0 reset
  ```
