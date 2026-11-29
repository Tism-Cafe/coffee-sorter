# Coffee Sorter

Prototype workspace for controlling an Arduino Nano from a MacBook (via VS Code + PlatformIO) and connecting a webcam-based computer vision pipeline (to be extended with a coffee bean classifier).

## Repository Layout

- [`arduino/`](arduino/) — PlatformIO firmware project (`platformio.ini`, `src/main.cpp`) for the Arduino Nano and Python USB serial controller (`controller.py`).
- [`vision/`](vision/) — OpenCV webcam capture, placeholder detection module (`detector.py`), and an end-to-end webcam-to-Arduino test script (`webcam_trigger.py`).
- [`coffee-sorter.code-workspace`](coffee-sorter.code-workspace) — VS Code multi-root workspace so PlatformIO activates directly alongside the Python code.

## Quickstart

### 1. Install Python dependencies

Using `uv` (recommended):

```bash
uv sync
```

Or with `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pyserial opencv-python
```

### 2. Upload the Arduino Nano firmware in VS Code (PlatformIO)

1. Install the **PlatformIO IDE** extension in VS Code (recommended automatically via `.vscode/extensions.json`).
2. Open [`coffee-sorter.code-workspace`](coffee-sorter.code-workspace) in VS Code (so PlatformIO loads `arduino/platformio.ini`).
3. Plug in your Arduino Nano and click **Upload (→)** in the VS Code bottom status bar.
   - If upload fails with `stk500_recv()`, switch the PlatformIO environment in the status bar from `nanoatmega328new` to `nanoatmega328` (Old Bootloader). See [`arduino/README.md`](arduino/README.md) for details.

### 3. Test MacBook → Arduino control

```bash
# Auto-detect the Arduino USB port and run a blink test
uv run python -m arduino.controller --test

# Or open an interactive serial command prompt
uv run python -m arduino.controller
```

### 4. Test Hand Gestures → Arduino LEDs (D2 & D3)

```bash
# Thumbs Up -> D2 ON, Middle Finger -> D3 ON (press 's' or pass --swap-leds to flip)
uv run python -m vision.gesture_trigger

# Test webcam hand gestures without an Arduino connected
uv run python -m vision.gesture_trigger --mock
```

> **macOS note:** The first time you run a webcam script, macOS will ask for Camera permission for your terminal app.

## License

This project is licensed under the GNU Affero General Public License v3.0 ([AGPL-3.0-only](LICENSE)).
