# Computer Vision

Contains webcam pipelines for testing camera-to-Arduino control, plus the starter module where the coffee bean classifier will live.

## Files

- [`gesture_detector.py`](gesture_detector.py) — MediaPipe `HandLandmarker` detector that classifies **Thumbs Up** and **Middle Finger** from 21 hand landmarks.
- [`gesture_trigger.py`](gesture_trigger.py) — Live webcam loop that turns on Arduino **D2** for Thumbs Up and **D3** for Middle Finger (with debouncing and manual override keys).
- [`detector.py`](detector.py) — `PlaceholderBeanDetector` (simple ROI darkness / background-diff detector to swap for a coffee bean classifier later).
- [`webcam_trigger.py`](webcam_trigger.py) — Live webcam loop for the ROI bean placeholder detector.

## Running the Hand Gesture → Arduino (D2 / D3) Test

With your Arduino Nano plugged in (LEDs on **D2** and **D3**, PlatformIO firmware uploaded):

```bash
uv run python -m vision.gesture_trigger
```

Without an Arduino plugged in (prints simulated serial traffic to the terminal):

```bash
uv run python -m vision.gesture_trigger --mock
```

Default pin mapping:
- **Thumbs Up** → **D2** ON, D3 OFF
- **Middle Finger** → **D3** ON, D2 OFF
- **Neither / no hand** → both OFF

Pass `--swap-leds` (or press `s` while running) to flip D2 and D3.

### Keyboard Controls (`gesture_trigger.py`)

| Key | Action |
| --- | --- |
| `1` | Manual override: D2 ON, D3 OFF |
| `2` | Manual override: D3 ON, D2 OFF |
| `0` | Manual override: both LEDs OFF |
| `a` | Return to automatic hand-gesture detection |
| `s` | Swap D2 / D3 gesture mapping |
| `q` or `Esc` | Quit |

## Next Step: Adding a Coffee Bean Classifier

Replace or subclass `PlaceholderBeanDetector` in [`detector.py`](detector.py) to return bean classifications (`GOOD` / `DEFECT`), then call `arduino.sort(result.label)` (which already drives D2 for `GOOD` and D3 for `DEFECT`).
