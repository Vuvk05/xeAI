# AMR Robot — Desktop App (pygame)

Desktop app điều khiển robot thực qua WiFi/WebSocket, 3 chế độ: thủ công,
tự động tránh vật cản, tự động tìm đường trong mê cung.

## 1. Cài đặt

```bash
cd desktop_app
pip install -r requirements.txt
```

## 2. Chạy

Trước tiên cắm điện ESP32, đợi nó vào `AP_MODE` (xem README firmware), rồi
kết nối WiFi máy tính vào AP `AMR-Robot` (mật khẩu mặc định `12345678`).

```bash
python main.py
# hoặc chỉ định IP khác (sau khi ESP32 đã chuyển sang STA_MODE):
python main.py --url ws://192.168.1.50:81/
python main.py --width 1600 --height 900
```

## 3. Cấu trúc

```
desktop_app/
├── main.py                    # entrypoint, parse --url/--width/--height
├── core/
│   ├── application.py          # SCREEN STATE MACHINE: Menu/Manual/Avoid/Maze/Settings
│   ├── map.py                  # Maps (từ 05.zip) + isSolvable (BFS) + generateMaze
│   ├── graphic.py               # Graphics (từ 05.zip) + button/panel/goal/title
│   ├── amr.py                   # Amrs (từ 05.zip) + setGridPos/setPixelPos
│   ├── input.py                 # Input (từ 05.zip) + bàn phím WASD/mũi tên + raw_events
│   └── pathfinding.py            # A* + pathToActions (path -> forward/left/right/backward)
├── component/
│   ├── sensor.py                 # (từ 05.zip, không đổi - dùng nội bộ nếu cần mô phỏng)
│   ├── processor.py               # (từ 05.zip, không đổi)
│   └── actuator.py                # gửi lệnh JSON qua ws_client
├── network/
│   └── ws_client.py               # WebSocket client (thread riêng + queue + callback)
├── ui/
│   ├── settings_screen.py          # màn hình Settings: WiFi/GPIO/Thông số
│   └── control_panel.py            # nút Bắt đầu/Tạm dừng/Tiếp tục + panel đổi kích cỡ ma trận (Avoid/Maze/Manual)
└── utils/
    └── utils.py                    # (từ 05.zip, không đổi)
```

## 4. Luồng màn hình (đúng theo sơ đồ thuật toán)

```
Bắt đầu -> Khởi động WebSocket -> Chọn chế độ Điều khiển
    ├── Thủ công   (WASD/mũi tên gửi manual_command, ESC quay lại)
    ├── Tránh vật cản (nút Bắt đầu/Tạm dừng điều khiển ESP32 tự chủ,
    │                   nút Đặt lại vị trí, desktop xem telemetry)
    └── Mê cung    (sinh map có lời giải (BFS) -> A* -> nút Bắt đầu để
                     gửi từng bước, đợi step_done mới gửi bước tiếp -
                     handshake; nút Tạm dừng ngừng gửi bước mới, robot
                     dừng đúng vị trí đang đứng)
-> Quay lại Giao diện Chọn chế độ điều khiển (phím ESC ở bất kỳ chế độ nào)
```

Mỗi chế độ Manual/Avoid/Maze đều có thêm ở cột bên phải (dưới khung
thông tin telemetry):
- **Avoid/Maze**: nút **Bắt đầu/Tạm dừng** + nút phụ (Đặt lại vị trí /
  Mê cung mới)
- **Panel "Kích cỡ ma trận"**: nhập số dòng x số cột mới rồi bấm
  **Áp dụng kích cỡ** để tạo lại ma trận với kích thước khác (tối thiểu
  5x5, tối đa 99x99), dùng được cho cả 3 chế độ.

Khi chuyển giữa các chế độ (vd Mê cung -> Thủ công), ma trận **luôn được
tạo lại sạch** (chỉ còn viền, không còn sót vật cản/mê cung của chế độ
trước) để tránh hiển thị nhầm.

Phím tắt:
- **Menu**: mũi tên lên/xuống để chọn, Enter để vào, `S` mở Settings, hoặc click chuột
- **Thủ công**: `W/A/S/D` hoặc mũi tên (forward/left/backward/right), `ESC` quay menu
- **Tránh vật cản**: click "Bắt đầu"/"Tạm dừng" để điều khiển, `ESC` quay menu
- **Mê cung**: click "Bắt đầu"/"Tạm dừng", `R` hoặc nút "Mê cung mới" để sinh mê cung mới, `ESC` quay menu
- **Settings**: click tab để đổi nhóm, click vào ô để gõ, `ESC` quay menu

## 5. Điểm quan trọng về kiến trúc

### Heading & vị trí robot — KHÔNG dùng cộng dồn pixel
Vì đây là robot thật (không có encoder/compass tuyệt đối), vị trí robot
trên màn hình được desktop **tự giữ** dưới dạng `(row, col)` trên lưới nội
bộ, cập nhật **chỉ khi ESP32 xác nhận đã thực hiện xong 1 hành động**
(qua event `telemetry` hoặc `step_done`). Desktop tự tính heading tuyệt
đối bằng cách xoay tương đối (`+90`/`-90`/`+180`) dựa trên **lệnh nó tự
gửi**, KHÔNG tin vào giá trị `heading` mà ESP32 trả về (ESP32 chỉ gửi một
giá trị heading nội bộ mang tính tham khảo/log, không phải nguồn sự thật
tuyệt đối — robot thật không có cách nào tự biết hướng tuyệt đối).

### Hệ quy ước heading (giống bản mô phỏng `05.zip`)
`0` = Đông (phải, col+1), `90` = Bắc (lên, row-1), `180` = Tây (trái,
col-1), `270` = Nam (xuống, row+1). Rẽ trái = `+90` (CCW), rẽ phải = `-90`
(CW). Đã verify khớp 100% với `component/sensor.py` và `core/amr.py` gốc.

### Mê cung: handshake từng bước
`core/pathfinding.py` chạy A* trên `core/map.py` (đã đảm bảo có lời giải
bằng BFS), chuyển path thành list hành động tương đối. Desktop gửi **1
bước tại 1 thời điểm** (`maze_step`), đợi event `step_done` từ ESP32 rồi
mới gửi bước tiếp theo — đúng như mũi tên "không" lặp lại trong sơ đồ
thuật toán, đảm bảo robot không bao giờ "đi trước lệnh" nếu mạng lag.

### WebSocket client chạy thread riêng
`network/ws_client.py` dùng thread riêng (không block pygame loop), đẩy
lệnh gửi đi qua `queue.Queue`, nhận event qua callback rồi đẩy vào
`event_queue` để main thread đọc an toàn bằng `poll_events()` mỗi frame
(tránh race condition khi cập nhật state pygame từ thread khác).

## 6. Test nhanh không cần robot thật

Có thể dựng 1 server WebSocket giả lập (dùng chính
`esp32_firmware/ws_server.py` chạy bằng CPython thường, không cần
MicroPython) để test toàn bộ desktop app trước khi đem ra robot thật.
