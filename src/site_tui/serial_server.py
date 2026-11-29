"""Serve a classic site-tui session over a serial port.

Typical wiring on the Linux box:

    USB-serial adapter  <->  null-modem  <->  retro machine RS-232

Then:

    site-tui --serial /dev/ttyUSB0 --baud 9600 https://example.com

The session restarts after the client quits (or DTR drop), so the retro
machine can dial back in without restarting the Linux process.
"""

from __future__ import annotations

import logging
import time

from site_tui.backend import PageBackend
from site_tui.classic import ClassicConfig, ClassicSession

log = logging.getLogger("site_tui.serial")


def serve_serial(
    url: str,
    device: str,
    baud: int = 9600,
    config: ClassicConfig | None = None,
    backend: PageBackend | None = None,
    restart: bool = True,
) -> None:
    try:
        import serial
        from serial import SerialException
    except ImportError as exc:
        raise SystemExit(
            "pyserial is required for --serial.\n"
            "  pip install 'site-tui[serial]'   or   pip install pyserial"
        ) from exc

    config = config or ClassicConfig()
    config.baud_hint = baud

    engine = getattr(backend, "name", "http") if backend else "http"
    print(
        f"site-tui serial on {device} @ {baud} baud  [{engine}]  (Ctrl-C to stop)",
        flush=True,
    )
    print(f"  TERM profile: {config.term}  {config.cols}x{config.rows}", flush=True)
    if engine == "chrome":
        print("  Chrome on this Linux box mirrors every navigation.", flush=True)

    try:
        _serial_loop(url, device, baud, config, backend, restart)
    finally:
        if backend is not None:
            backend.close()


def _serial_loop(
    url: str,
    device: str,
    baud: int,
    config: ClassicConfig,
    backend: PageBackend | None,
    restart: bool,
) -> None:
    while True:
        try:
            ser = serial.Serial(
                port=device,
                baudrate=baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=None,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
            )
        except SerialException as exc:
            raise SystemExit(f"Cannot open {device}: {exc}") from exc

        log.info("opened %s @ %s", device, baud)
        # Clear any junk in buffers from cable attach
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        # Wake the remote with a CR and short banner
        try:
            ser.write(b"\r\n\r\nsite-tui ready\r\n")
            ser.flush()
        except SerialException:
            ser.close()
            if not restart:
                return
            time.sleep(1)
            continue

        session = ClassicSession(
            start_url=url,
            reader=ser,  # type: ignore[arg-type]
            writer=ser,  # type: ignore[arg-type]
            config=config,
            backend=backend,
            log=lambda m: log.info("[%s] %s", device, m),
        )
        try:
            session.run()
        except Exception:
            log.exception("serial session error")
        finally:
            try:
                ser.close()
            except Exception:
                pass

        if not restart:
            break
        print("Session ended — waiting for next connection…", flush=True)
        time.sleep(0.5)
