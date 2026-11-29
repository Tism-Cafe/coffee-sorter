"""MacBook-to-Arduino USB serial controller.

Run directly to inspect ports, run a D2/D3 LED test, or open an interactive prompt:
    uv run python -m arduino.controller --list-ports
    uv run python -m arduino.controller --test
    uv run python -m arduino.controller --port /dev/cu.usbserial-110
    uv run python -m arduino.controller --mock --test
"""

from __future__ import annotations

import argparse
import glob
import sys
import time
from typing import Optional

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None  # type: ignore[assignment]
    list_ports = None  # type: ignore[assignment]


ARDUINO_KEYWORDS = (
    "arduino",
    "usbmodem",
    "usbserial",
    "ch340",
    "cp210",
    "ftdi",
    "wchusbserial",
)


def list_arduino_ports() -> list[str]:
    """Return candidate serial port paths on macOS (preferring Arduino-like devices)."""
    candidates: list[str] = []

    if list_ports is not None:
        for port in list_ports.comports():
            haystack = f"{port.device} {port.description} {port.manufacturer or ''}".lower()
            if any(kw in haystack for kw in ARDUINO_KEYWORDS):
                candidates.append(port.device)

    # Fallback glob for standard macOS USB serial devices
    for pattern in ("/dev/cu.usbmodem*", "/dev/cu.usbserial*", "/dev/cu.wchusbserial*"):
        for path in sorted(glob.glob(pattern)):
            if path not in candidates:
                candidates.append(path)

    return candidates


class ArduinoController:
    """Simple line-based serial client for `arduino/src/main.cpp`."""

    def __init__(
        self,
        port: Optional[str] = None,
        baudrate: int = 115200,
        timeout: float = 1.0,
        mock: bool = False,
    ) -> None:
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.mock = mock
        self._serial: Optional["serial.Serial"] = None
        self._led_state = False
        self._d2_state = False
        self._d3_state = False

    @property
    def is_connected(self) -> bool:
        return self.mock or (self._serial is not None and self._serial.is_open)

    def connect(self) -> None:
        """Open the serial connection and verify communication with PING."""
        if self.mock:
            print("[ArduinoController] Running in MOCK mode (no hardware required).")
            return

        if serial is None:
            raise RuntimeError(
                "pyserial is not installed. Run `uv sync` or `pip install pyserial`."
            )

        if not self.port:
            ports = list_arduino_ports()
            if not ports:
                raise RuntimeError(
                    "No Arduino serial port found. Plug in your Arduino or pass --port "
                    "(or run with --mock to test without hardware)."
                )
            self.port = ports[0]

        self._serial = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            timeout=self.timeout,
        )

        # Many Arduino boards reset when a serial connection opens.
        # Wait briefly for READY, then verify with PING.
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            line = self._serial.readline().decode("ascii", errors="ignore").strip()
            if line == "READY":
                break
            if not line:
                # Board may not auto-reset (e.g. Leonardo); try PING directly.
                if self.ping():
                    return

        if not self.ping():
            self.close()
            raise RuntimeError(
                f"Connected to {self.port}, but Arduino did not respond to PING. "
                "Make sure the PlatformIO firmware (`arduino/src/main.cpp`) is uploaded."
            )

    def close(self) -> None:
        """Turn off outputs and close the serial connection safely."""
        if self._serial is not None and self._serial.is_open:
            try:
                self.off_all()
            except Exception:
                pass
            self._serial.close()
        self._serial = None

    def __enter__(self) -> "ArduinoController":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def send_command(self, command: str) -> str:
        """Send a single newline-terminated command and return the response line."""
        cmd = command.strip().upper()
        if not cmd:
            return ""

        if self.mock:
            if cmd == "PING":
                response = "PONG"
            elif cmd in ("LED:1", "ON"):
                self._led_state = True
                response = "OK:LED:1"
            elif cmd in ("LED:0", "OFF"):
                self._led_state = False
                response = "OK:LED:0"
            elif cmd == "D2:1":
                self._d2_state = True
                response = "OK:D2:1"
            elif cmd == "D2:0":
                self._d2_state = False
                response = "OK:D2:0"
            elif cmd == "D3:1":
                self._d3_state = True
                response = "OK:D3:1"
            elif cmd == "D3:0":
                self._d3_state = False
                response = "OK:D3:0"
            elif cmd.startswith("LEDS:") and len(cmd) == 8 and cmd[6] == ",":
                d2_c, d3_c = cmd[5], cmd[7]
                if d2_c in ("0", "1") and d3_c in ("0", "1"):
                    self._d2_state = d2_c == "1"
                    self._d3_state = d3_c == "1"
                    response = f"OK:{cmd}"
                else:
                    response = "ERR:INVALID_LEDS"
            elif cmd == "OFF_ALL":
                self._led_state = False
                self._d2_state = False
                self._d3_state = False
                response = "OK:OFF_ALL"
            elif cmd.startswith(("PULSE:", "SORT:")):
                response = f"OK:{cmd}"
            else:
                response = f"ERR:UNKNOWN:{cmd}"
            print(f"[MOCK Arduino] -> {cmd} | <- {response}")
            return response

        if self._serial is None or not self._serial.is_open:
            raise RuntimeError("Arduino is not connected. Call connect() first.")

        self._serial.reset_input_buffer()
        self._serial.write(f"{cmd}\n".encode("ascii"))
        self._serial.flush()
        return self._serial.readline().decode("ascii", errors="ignore").strip()

    def ping(self) -> bool:
        return self.send_command("PING") == "PONG"

    def set_led(self, on: bool) -> str:
        return self.send_command("LED:1" if on else "LED:0")

    def set_d2(self, on: bool) -> str:
        return self.send_command("D2:1" if on else "D2:0")

    def set_d3(self, on: bool) -> str:
        return self.send_command("D3:1" if on else "D3:0")

    def set_leds(self, d2: bool, d3: bool) -> str:
        """Atomically set both D2 and D3 LEDs in one serial command."""
        return self.send_command(f"LEDS:{int(bool(d2))},{int(bool(d3))}")

    def off_all(self) -> str:
        return self.send_command("OFF_ALL")

    def pulse(self, duration_ms: int = 250) -> str:
        return self.send_command(f"PULSE:{int(duration_ms)}")

    def sort(self, label: str) -> str:
        normalized = label.strip().upper()
        if normalized not in ("GOOD", "DEFECT"):
            raise ValueError(f"Unsupported sort label: {label!r} (expected 'GOOD' or 'DEFECT')")
        return self.send_command(f"SORT:{normalized}")


def _run_led_test(controller: ArduinoController) -> None:
    print("PING          ->", "PONG" if controller.ping() else "FAILED")
    for label, d2, d3 in (
        ("D2 ON, D3 OFF", True, False),
        ("D2 OFF, D3 ON", False, True),
        ("D2 ON, D3 ON ", True, True),
        ("BOTH OFF     ", False, False),
    ):
        print(f"{label} ->", controller.set_leds(d2, d3))
        time.sleep(0.5)
    print("Pulse builtin ->", controller.pulse(300))


def _run_repl(controller: ArduinoController) -> None:
    print(
        "Connected! Type commands (PING, D2:1, D2:0, D3:1, D3:0, LEDS:1,0, OFF_ALL, LED:1, PULSE:300)."
    )
    print("Type 'quit' or press Ctrl+C to exit.")
    while True:
        try:
            raw = input("arduino> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        if raw.lower() in ("quit", "exit", "q"):
            break
        print("<-", controller.send_command(raw))


def main() -> int:
    parser = argparse.ArgumentParser(description="Control an Arduino over USB serial.")
    parser.add_argument("--port", help="Serial port path (e.g. /dev/cu.usbserial-110)")
    parser.add_argument("--baud", type=int, default=115200, help="Baud rate (default: 115200)")
    parser.add_argument("--list-ports", action="store_true", help="List detected Arduino serial ports")
    parser.add_argument("--test", action="store_true", help="Run a quick PING + D2/D3 LED test")
    parser.add_argument("--mock", action="store_true", help="Simulate the Arduino without hardware")
    args = parser.parse_args()

    if args.list_ports:
        ports = list_arduino_ports()
        if ports:
            print("Detected serial ports:")
            for p in ports:
                print(f"  - {p}")
        else:
            print("No Arduino serial ports detected.")
        return 0

    try:
        with ArduinoController(port=args.port, baudrate=args.baud, mock=args.mock) as controller:
            if not args.mock:
                print(f"Connected to Arduino on {controller.port} @ {controller.baudrate} baud")
            if args.test:
                _run_led_test(controller)
            else:
                _run_repl(controller)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
