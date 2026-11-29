# Arduino Control (PlatformIO + VS Code)

Contains the PlatformIO firmware project for the **Arduino Nano** and the MacBook-side Python USB serial controller.

## Files

- [`platformio.ini`](platformio.ini) — PlatformIO config for Arduino Nano (`nanoatmega328new` and `nanoatmega328`).
- [`src/main.cpp`](src/main.cpp) — Serial command listener for the Arduino Nano (drives external LEDs on **D2** and **D3**, plus onboard `LED_BUILTIN`, via `D2:1/0`, `D3:1/0`, `LEDS:<d2>,<d3>`, `SORT:GOOD`, `SORT:DEFECT`, `OFF_ALL`).
- [`controller.py`](controller.py) — Python `ArduinoController` class and CLI test tool using `pyserial`.

## Building & Uploading in VS Code (PlatformIO)

1. Install the **PlatformIO IDE** extension (`platformio.platformio-ide`) in VS Code.
2. Open [`coffee-sorter.code-workspace`](../coffee-sorter.code-workspace) in VS Code (or open the `arduino/` folder via **PlatformIO → Open Project**) so PlatformIO detects `arduino/platformio.ini` and shows its status-bar toolbar.
3. Plug your Arduino Nano into your MacBook via USB.
4. Click **Build (✓)** and **Upload (→)** in the VS Code bottom status bar.
   - Default environment is `nanoatmega328new` (official 2018+ Arduino Nano New Bootloader).
   - If upload fails with `avrdude: stk500_recv(): programmer is not responding`, click the environment selector in the VS Code status bar and switch to `nanoatmega328` (Old Bootloader — common on CH340 clone Nanos and pre-2018 boards).
   - If you prefer the terminal, you can also run `pio run -d arduino -t upload` (or `pio run -d arduino -e nanoatmega328 -t upload`).

> **Note:** Close the PlatformIO Serial Monitor before running `controller.py` or `webcam_trigger.py` so the serial port isn't busy.

## Testing from the MacBook

List detected Arduino serial ports:

```bash
uv run python -m arduino.controller --list-ports
```

Run an automated connection + D2/D3 LED test:

```bash
uv run python -m arduino.controller --test
```

Open an interactive command prompt (supports `PING`, `D2:1`, `D2:0`, `D3:1`, `D3:0`, `LEDS:1,0`, `OFF_ALL`, `SORT:GOOD`, `SORT:DEFECT`):

```bash
uv run python -m arduino.controller
```

Pass `--port /dev/cu.usbserial-XXXX` (or `/dev/cu.usbmodemXXXX`) if auto-detection picks the wrong port, or `--mock` to test without hardware plugged in.
