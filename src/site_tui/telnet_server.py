"""Minimal Telnet server that hosts classic site-tui sessions.

Implements enough option negotiation for real terminals and modern clients:
  - WILL ECHO / WILL SGA  (server-side echo, suppress go-ahead)
  - DO NAWS              (negotiate about window size)
  - DO TTYPE             (terminal type)
"""

from __future__ import annotations

import logging
import socket
import threading

from site_tui.backend import PageBackend
from site_tui.classic import ClassicConfig, ClassicSession

log = logging.getLogger("site_tui.telnet")

IAC = 255
DONT, DO, WONT, WILL = 254, 253, 252, 251
SB, SE = 250, 240
ECHO, SGA, TTYPE, NAWS = 1, 3, 24, 31
IS = 0


class TelnetStream:
    """Socket wrapper that strips IAC sequences and tracks NAWS/TTYPE."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.cols = 80
        self.rows = 24
        self.term = "vt100"
        self._buf = bytearray()
        self._closed = False

    def fileno(self) -> int:
        return self.sock.fileno()

    def close(self) -> None:
        self._closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def write(self, data: bytes) -> int:
        # Escape raw IAC bytes in payload
        payload = data.replace(bytes([IAC]), bytes([IAC, IAC]))
        try:
            self.sock.sendall(payload)
        except OSError:
            self._closed = True
            raise BrokenPipeError("telnet client gone")
        return len(data)

    def flush(self) -> None:
        return

    def read(self, n: int = 1) -> bytes:
        """Read up to n application data bytes (IAC processed)."""
        out = bytearray()
        while len(out) < n and not self._closed:
            if self._buf:
                take = min(n - len(out), len(self._buf))
                out.extend(self._buf[:take])
                del self._buf[:take]
                continue
            try:
                chunk = self.sock.recv(4096)
            except OSError:
                self._closed = True
                break
            if not chunk:
                self._closed = True
                break
            self._ingest(chunk)
        return bytes(out)

    def _ingest(self, chunk: bytes) -> None:
        i = 0
        while i < len(chunk):
            b = chunk[i]
            if b != IAC:
                self._buf.append(b)
                i += 1
                continue
            if i + 1 >= len(chunk):
                # Incomplete IAC — push back by reading more later; stash
                # For simplicity, treat lone IAC at end as literal skip.
                break
            cmd = chunk[i + 1]
            if cmd == IAC:
                self._buf.append(IAC)
                i += 2
                continue
            if cmd in (DO, DONT, WILL, WONT):
                if i + 2 >= len(chunk):
                    break
                opt = chunk[i + 2]
                self._on_option(cmd, opt)
                i += 3
                continue
            if cmd == SB:
                # Subnegotiation: IAC SB <opt> ... IAC SE
                end = None
                j = i + 2
                while j + 1 < len(chunk):
                    if chunk[j] == IAC and chunk[j + 1] == SE:
                        end = j
                        break
                    j += 1
                if end is None:
                    break
                self._on_sb(chunk[i + 2 : end])
                i = end + 2
                continue
            # Other IAC commands (NOP, BRK, etc.) — ignore
            i += 2

    def _send_cmd(self, *bytes_: int) -> None:
        try:
            self.sock.sendall(bytes(bytes_))
        except OSError:
            self._closed = True

    def negotiate(self) -> None:
        # Server echoes, suppress GA — classic full-duplex terminal mode
        self._send_cmd(IAC, WILL, ECHO)
        self._send_cmd(IAC, WILL, SGA)
        self._send_cmd(IAC, DO, SGA)
        self._send_cmd(IAC, DO, NAWS)
        self._send_cmd(IAC, DO, TTYPE)
        # Ask for terminal type
        self._send_cmd(IAC, SB, TTYPE, 1, IAC, SE)  # SEND

    def _on_option(self, cmd: int, opt: int) -> None:
        if cmd == DO and opt in (ECHO, SGA):
            return  # we already WILL'd
        if cmd == DONT and opt in (ECHO, SGA):
            self._send_cmd(IAC, WONT, opt)
            return
        if cmd == WILL and opt in (NAWS, TTYPE, SGA):
            self._send_cmd(IAC, DO, opt)
            if opt == TTYPE:
                self._send_cmd(IAC, SB, TTYPE, 1, IAC, SE)
            return
        if cmd == WONT:
            return
        # Refuse anything else
        if cmd == DO:
            self._send_cmd(IAC, WONT, opt)
        elif cmd == WILL:
            self._send_cmd(IAC, DONT, opt)

    def _on_sb(self, body: bytes) -> None:
        if not body:
            return
        opt = body[0]
        if opt == NAWS and len(body) >= 5:
            self.cols = max(40, (body[1] << 8) | body[2])
            self.rows = max(12, (body[3] << 8) | body[4])
            log.info("NAWS %sx%s", self.cols, self.rows)
        elif opt == TTYPE and len(body) >= 3 and body[1] == IS:
            term = body[2:].decode("ascii", errors="ignore").strip() or "vt100"
            self.term = term.lower()
            log.info("TTYPE %s", self.term)


class _SocketFile:
    """BinaryIO-ish adapter around TelnetStream for ClassicSession."""

    def __init__(self, stream: TelnetStream, mode: str) -> None:
        self._stream = stream
        self._mode = mode

    def read(self, n: int = -1) -> bytes:
        if "r" not in self._mode:
            raise OSError("not readable")
        return self._stream.read(1 if n is None or n < 0 else n)

    def write(self, data: bytes) -> int:
        if "w" not in self._mode:
            raise OSError("not writable")
        return self._stream.write(data)

    def flush(self) -> None:
        self._stream.flush()


def _handle_client(
    sock: socket.socket,
    addr: tuple,
    url: str,
    base_config: ClassicConfig,
    backend: PageBackend | None = None,
) -> None:
    peer = f"{addr[0]}:{addr[1]}"
    log.info("connect %s", peer)
    stream = TelnetStream(sock)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except OSError:
        pass
    try:
        stream.negotiate()
        # Give the client a moment to reply with NAWS/TTYPE
        sock.settimeout(0.4)
        try:
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                stream._ingest(chunk)
                if stream._buf:
                    break
        except socket.timeout:
            pass
        sock.settimeout(None)

        cfg = ClassicConfig(
            cols=stream.cols or base_config.cols,
            rows=stream.rows or base_config.rows,
            color=base_config.color,
            baud_hint=base_config.baud_hint,
            term=stream.term or base_config.term,
        )
        session = ClassicSession(
            start_url=url,
            reader=_SocketFile(stream, "rb"),  # type: ignore[arg-type]
            writer=_SocketFile(stream, "wb"),  # type: ignore[arg-type]
            config=cfg,
            backend=backend,
            log=lambda m: log.info("[%s] %s", peer, m),
        )
        session.run()
    except Exception:
        log.exception("session error %s", peer)
    finally:
        stream.close()
        log.info("disconnect %s", peer)


def serve_telnet(
    url: str,
    host: str = "0.0.0.0",
    port: int = 2323,
    config: ClassicConfig | None = None,
    backend: PageBackend | None = None,
) -> None:
    """Block forever, accepting telnet clients."""
    config = config or ClassicConfig()
    engine = getattr(backend, "name", "http") if backend else "http"
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((host, port))
    server.listen(5)
    log.info("telnet listening on %s:%s  start=%s backend=%s", host, port, url, engine)
    print(f"site-tui telnet server on {host}:{port}  [{engine}]  (Ctrl-C to stop)", flush=True)
    print(f"  from the retro box:  telnet <linux-host> {port}", flush=True)
    if engine == "chrome":
        print("  Chrome on this Linux box mirrors every navigation.", flush=True)
    try:
        while True:
            sock, addr = server.accept()
            t = threading.Thread(
                target=_handle_client,
                args=(sock, addr, url, config, backend),
                daemon=True,
            )
            t.start()
    except KeyboardInterrupt:
        print("\nStopping.", flush=True)
    finally:
        server.close()
        if backend is not None:
            backend.close()


def parse_bind(value: str) -> tuple[str, int]:
    """Parse ``2323`` or ``0.0.0.0:2323`` or ``[::1]:2323``."""
    value = value.strip()
    if value.startswith("["):
        # [ipv6]:port
        host, _, rest = value[1:].partition("]")
        port = int(rest.lstrip(":") or "2323")
        return host, port
    if value.count(":") == 1:
        host, port_s = value.split(":")
        return (host or "0.0.0.0"), int(port_s)
    if value.isdigit():
        return "0.0.0.0", int(value)
    return value, 2323
