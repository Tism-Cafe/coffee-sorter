"""Webcam hand-gesture controller for Arduino Nano LEDs on D2 and D3.

By default:
  - Thumbs Up     -> D2 ON,  D3 OFF
  - Middle Finger -> D2 OFF, D3 ON
  - Neither       -> D2 OFF, D3 OFF

Pass `--swap-leds` (or press `s` while running) to swap the D2/D3 mapping.

Examples:
    uv run python -m vision.gesture_trigger
    uv run python -m vision.gesture_trigger --port /dev/cu.usbserial-110
    uv run python -m vision.gesture_trigger --swap-leds
    uv run python -m vision.gesture_trigger --mock
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Optional

import cv2

from arduino.controller import ArduinoController
from vision.gesture_detector import (
    GestureLabel,
    GestureResult,
    HandGestureDetector,
    draw_hand_landmarks,
)


WINDOW_TITLE = "Coffee Sorter - Hand Gesture to Arduino (D2 / D3)"


def _gesture_to_leds(gesture: GestureLabel, swap_leds: bool) -> tuple[bool, bool]:
    if gesture == "THUMBS_UP":
        return (False, True) if swap_leds else (True, False)
    if gesture == "MIDDLE_FINGER":
        return (True, False) if swap_leds else (False, True)
    return (False, False)


def _draw_hud(
    frame,
    result: GestureResult,
    active_gesture: GestureLabel,
    led_state: tuple[bool, bool],
    swap_leds: bool,
    manual_override: Optional[tuple[bool, bool]],
    arduino_label: str,
) -> None:
    d2_on, d3_on = led_state
    width = frame.shape[1]
    height = frame.shape[0]

    # Top banner
    cv2.rectangle(frame, (0, 0), (width, 84), (20, 20, 20), -1)

    mode_str = "MANUAL" if manual_override is not None else "AUTO"
    thumbs_pin = "D3" if swap_leds else "D2"
    middle_pin = "D2" if swap_leds else "D3"

    line1 = f"Arduino: {arduino_label} | Mode: {mode_str} | Gesture: {active_gesture}"
    line2 = f"Mapping: Thumbs Up -> {thumbs_pin} | Middle Finger -> {middle_pin}"

    cv2.putText(
        frame, line1, (12, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (255, 255, 255), 1, cv2.LINE_AA
    )
    cv2.putText(
        frame, line2, (12, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (190, 220, 255), 1, cv2.LINE_AA
    )

    # LED status badges (D2 and D3)
    d2_color = (0, 210, 90) if d2_on else (70, 70, 70)
    d3_color = (0, 90, 240) if d3_on else (70, 70, 70)
    cv2.rectangle(frame, (12, 60), (115, 79), d2_color, -1)
    cv2.putText(
        frame,
        f"D2: {'ON' if d2_on else 'OFF'}",
        (20, 74),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    cv2.rectangle(frame, (125, 60), (228, 79), d3_color, -1)
    cv2.putText(
        frame,
        f"D3: {'ON' if d3_on else 'OFF'}",
        (133, 74),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.48,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )

    if not result.hand_detected:
        cv2.putText(
            frame,
            "No hand detected",
            (245, 74),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (160, 160, 160),
            1,
            cv2.LINE_AA,
        )

    # Bottom controls bar
    help_text = "[1] D2 ON  [2] D3 ON  [0] OFF  [a] Auto  [s] Swap D2/D3  [q] Quit"
    cv2.rectangle(frame, (0, height - 32), (width, height), (20, 20, 20), -1)
    cv2.putText(
        frame, help_text, (12, height - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1, cv2.LINE_AA
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detect Thumbs Up and Middle Finger on webcam to control Arduino D2 & D3 LEDs."
    )
    parser.add_argument("--camera", type=int, default=0, help="Webcam index (default: 0)")
    parser.add_argument("--port", help="Arduino serial port (auto-detected if omitted)")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate (default: 115200)")
    parser.add_argument("--mock", action="store_true", help="Run without a physical Arduino")
    parser.add_argument(
        "--swap-leds",
        action="store_true",
        help="Swap pin mapping (Thumbs Up -> D3, Middle Finger -> D2)",
    )
    parser.add_argument(
        "--no-mirror",
        action="store_true",
        help="Disable horizontal mirroring of the webcam preview",
    )
    parser.add_argument(
        "--debounce-frames",
        type=int,
        default=3,
        help="Consecutive frames required before changing LEDs (default: 3)",
    )
    args = parser.parse_args()

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(
            f"Error: Could not open webcam index {args.camera}. "
            "Check macOS Camera permissions for your terminal app.",
            file=sys.stderr,
        )
        return 1

    swap_leds = args.swap_leds

    try:
        with HandGestureDetector() as detector, ArduinoController(
            port=args.port, baudrate=args.baud, mock=args.mock
        ) as arduino:
            arduino_label = "MOCK" if args.mock else str(arduino.port)
            print(
                f"Gesture pipeline started (camera={args.camera}, arduino={arduino_label})."
            )
            print("Show a Thumbs Up or Middle Finger to activate D2 / D3. Press 'q' to quit.")

            current_gesture: GestureLabel = "NONE"
            pending_gesture: Optional[GestureLabel] = None
            pending_count = 0
            current_leds: tuple[bool, bool] = (False, False)
            manual_override: Optional[tuple[bool, bool]] = None

            start_time = time.monotonic()

            while True:
                ok, frame = cap.read()
                if not ok:
                    print("Warning: Failed to read frame from webcam.", file=sys.stderr)
                    break

                if not args.no_mirror:
                    frame = cv2.flip(frame, 1)

                timestamp_ms = int((time.monotonic() - start_time) * 1000) + 1
                result = detector.detect(frame, timestamp_ms=timestamp_ms)

                # Debounce gesture transitions
                if result.gesture == current_gesture:
                    pending_gesture = None
                    pending_count = 0
                else:
                    if pending_gesture == result.gesture:
                        pending_count += 1
                    else:
                        pending_gesture = result.gesture
                        pending_count = 1

                    if pending_count >= max(1, args.debounce_frames):
                        current_gesture = result.gesture
                        pending_gesture = None
                        pending_count = 0

                desired_leds = (
                    manual_override
                    if manual_override is not None
                    else _gesture_to_leds(current_gesture, swap_leds)
                )

                if desired_leds != current_leds:
                    response = arduino.set_leds(desired_leds[0], desired_leds[1])
                    current_leds = desired_leds
                    print(
                        f"Gesture={current_gesture:<13} -> D2={int(current_leds[0])}, D3={int(current_leds[1])} "
                        f"| Arduino replied: {response}"
                    )

                draw_hand_landmarks(frame, result)
                _draw_hud(
                    frame,
                    result,
                    current_gesture,
                    current_leds,
                    swap_leds,
                    manual_override,
                    arduino_label,
                )
                cv2.imshow(WINDOW_TITLE, frame)

                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):  # q or ESC
                    break
                elif key == ord("1"):
                    manual_override = (True, False)
                    print("Manual override: D2 ON, D3 OFF")
                elif key == ord("2"):
                    manual_override = (False, True)
                    print("Manual override: D2 OFF, D3 ON")
                elif key == ord("0"):
                    manual_override = (False, False)
                    print("Manual override: BOTH OFF")
                elif key == ord("a"):
                    manual_override = None
                    print("Returned to AUTO gesture detection mode.")
                elif key == ord("s"):
                    swap_leds = not swap_leds
                    print(
                        f"Swapped LED mapping: Thumbs Up -> {'D3' if swap_leds else 'D2'}, "
                        f"Middle Finger -> {'D2' if swap_leds else 'D3'}"
                    )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
