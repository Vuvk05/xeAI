"""
ws_server.py
WebSocket server toi gian chay tren uasyncio thuan (khong phu thuoc thu vien
ngoai microdot/microdot_ws de tranh rui ro version/license tren MicroPython).
Ho tro: handshake HTTP Upgrade, frame TEXT (gui/nhan JSON), frame PING/PONG,
frame CLOSE. Du dung cho giao tiep lenh JSON giua Desktop app va ESP32.

route lenh JSON toi wifi_manager / config / state_machine duoc thuc hien o
day thong qua callback on_message(ws, msg_dict) trong main.py.
"""
import uasyncio as asyncio
import ubinascii
import uhashlib
import ujson as json

WS_MAGIC = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _sec_websocket_accept(key):
    sha1 = uhashlib.sha1(key.encode() + WS_MAGIC)
    digest = sha1.digest()
    return ubinascii.b2a_base64(digest).decode().strip()


class WebSocket(object):
    """Mot ket noi WebSocket don le."""

    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.open = True

    async def _read_exact(self, n):
        data = b""
        while len(data) < n:
            chunk = await self.reader.read(n - len(data))
            if not chunk:
                raise OSError("connection closed")
            data += chunk
        return data

    async def recv(self):
        """Nhan 1 message text (str) hoac None neu ket noi dong."""
        while True:
            try:
                hdr = await self._read_exact(2)
            except OSError:
                self.open = False
                return None
            b0, b1 = hdr[0], hdr[1]
            opcode = b0 & 0x0F
            masked = b1 & 0x80
            length = b1 & 0x7F

            if length == 126:
                ext = await self._read_exact(2)
                length = (ext[0] << 8) | ext[1]
            elif length == 127:
                ext = await self._read_exact(8)
                length = 0
                for byte in ext:
                    length = (length << 8) | byte

            mask_key = None
            if masked:
                mask_key = await self._read_exact(4)

            payload = await self._read_exact(length) if length > 0 else b""
            if masked and mask_key:
                payload = bytes(
                    payload[i] ^ mask_key[i % 4] for i in range(len(payload))
                )

            if opcode == 0x8:  # close
                self.open = False
                try:
                    await self._send_frame(b"", opcode=0x8)
                except OSError:
                    pass
                return None
            elif opcode == 0x9:  # ping
                await self._send_frame(payload, opcode=0xA)  # pong
                continue
            elif opcode == 0xA:  # pong
                continue
            elif opcode == 0x1:  # text frame
                try:
                    return payload.decode()
                except UnicodeError:
                    return None
            else:
                # frame khong ho tro (binary,...) -> bo qua
                continue

    async def _send_frame(self, data, opcode=0x1):
        length = len(data)
        header = bytearray()
        header.append(0x80 | opcode)  # FIN + opcode
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header.append((length >> 8) & 0xFF)
            header.append(length & 0xFF)
        else:
            header.append(127)
            for shift in (56, 48, 40, 32, 24, 16, 8, 0):
                header.append((length >> shift) & 0xFF)
        self.writer.write(bytes(header) + data)
        await self.writer.drain()

    async def send(self, message):
        if not self.open:
            return
        if isinstance(message, (dict, list)):
            message = json.dumps(message)
        try:
            await self._send_frame(message.encode())
        except OSError:
            self.open = False

    async def send_json(self, obj):
        await self.send(json.dumps(obj))

    async def close(self):
        if self.open:
            try:
                await self._send_frame(b"", opcode=0x8)
            except OSError:
                pass
            self.open = False


class WebSocketServer(object):
    """
    Server WS don gian: 1 client dieu khien tai 1 thoi diem (du cho 1 desktop
    app dieu khien 1 robot). Goi on_connect/on_message/on_disconnect.
    """

    def __init__(self, port=81):
        self.port = port
        self.on_connect = None      # async def(ws)
        self.on_message = None      # async def(ws, text)
        self.on_disconnect = None   # async def(ws)
        self.current_ws = None
        self._server = None

    async def _handle_client(self, reader, writer):
        ws = None
        try:
            request_line = await reader.readline()
            if not request_line:
                writer.close()
                return
            headers = {}
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n", b""):
                    break
                line = line.decode().strip()
                if ":" in line:
                    key, _, value = line.partition(":")
                    headers[key.strip().lower()] = value.strip()

            ws_key = headers.get("sec-websocket-key")
            if not ws_key:
                writer.write(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                await writer.drain()
                writer.close()
                return

            accept = _sec_websocket_accept(ws_key)
            response = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                "Sec-WebSocket-Accept: {}\r\n\r\n"
            ).format(accept)
            writer.write(response.encode())
            await writer.drain()

            ws = WebSocket(reader, writer)

            # chi giu 1 client dieu khien tai 1 thoi diem: dong client cu
            if self.current_ws is not None and self.current_ws.open:
                await self.current_ws.close()
            self.current_ws = ws

            if self.on_connect:
                await self.on_connect(ws)

            while ws.open:
                msg = await ws.recv()
                if msg is None:
                    break
                if self.on_message:
                    await self.on_message(ws, msg)

        except OSError as e:
            print("ws client error:", e)
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
            if ws is not None and self.current_ws is ws:
                self.current_ws = None
            if self.on_disconnect:
                try:
                    await self.on_disconnect(None)
                except Exception:
                    pass

    async def broadcast(self, obj):
        """Gui JSON toi client dang ket noi (neu co)."""
        if self.current_ws is not None and self.current_ws.open:
            await self.current_ws.send_json(obj)

    async def start(self):
        self._server = await asyncio.start_server(
            self._handle_client, "0.0.0.0", self.port
        )
        print("WebSocket server listening on port", self.port)
        return self._server
