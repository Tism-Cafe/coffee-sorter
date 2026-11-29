"""Live webcam-to-Arduino control test.

Opens the MacBook webcam, evaluates each frame with `PlaceholderBeanDetector`,
and toggles the Arduino's built-in LED when an object is detected in the center box.

Examples:
    uv run python -m vision.webcam_trigger
    uv run python -m vision.webcam_trigger --port /dev/cu.usbmodem1101
    uv run python -m vision.webcam_trigger --mock
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

import cv2

from arduino.controller import ArduinoController
from vision.detector import DetectionResult, PlaceholderBeanDetector


WINDOW_TITLE = "Coffee Sorter - Webcam to Arduino Test"


def _draw_overlay(
    frame,
    result: DetectionResult,
    led_state: bool,
    manual_override: Optional[bool],
    arduino_label: str,
) -> None:
    x1, y1, x2, y2 = result.roi
    box_color = (0, 0, 255) if led_state else (0, 200, 0)
    cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)

    if result.mode == "background-diff":
        metric_text = f"diff={result.score:.2f} (thr>={result.threshold:.2f})"
    else:
        metric_text = f"brightness={result.score:.0f} (thr<={result.threshold:.0f})"

    control_mode = (
        f"MANUAL ({'ON' if manual_override else 'OFF'})"
        if manual_override is not None
        else "AUTO"
    )
    status_text = f"Arduino: {arduino_label} | Mode: {control_mode} | LED: {'ON' if led_state else 'OFF'}"
    detector_text = f"Detector: {result.mode} | {metric_text} | State: {result.label}"
    help_text = "[b] Set BG  [c] Clear BG  [+/-] Threshold  [1/0/a] Manual/Auto  [q] Quit"

    cv2.rectangle(frame, (0, 0), (frame.shape[1], 66), (20, 20, 20), -1)
    cv2.putText(
        frame, status_text, (12, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 1, cv2.LINE_AA
    )
    cv2.putText(
        frame, detector_text, (12, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 230, 255), 1, cv2.LINE_AA
    )

    h = frame.shape[0]
    cv2.rectangle(frame, (0, h - 32), (frame.shape[1], h), (20, 20, 20), -1)
    cv2.putText(
        frame, help_text, (12, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (220, 220, 220), 1, cv2.LINE_AA
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Control an Arduino from the MacBook webcam.")
    parser.add_argument("--camera", type=int, default=0, help="Webcam index (default: 0)")
    parser.add_argument("--port", help="Arduino serial port (auto-detected if omitted)")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate (default: 115200)")
    parser.add_argument("--mock", action="store_true", help="Run without a physical Arduino")
    parser.add_argument(
        "--threshold",
        type=float,
        default=95.0,
        help="Initial darkness threshold 0..255 (default: 95)",
    )
    parser.add_argument(
        "--debounce-frames",
        type=int,
        default=3,
        help="Consecutive frames required before toggling Arduino (default: 3)",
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

    detector = PlaceholderBeanDetector(brightness_threshold=args.threshold)

    try:
        with ArduinoController(port=args.port, baudrate=args.baud, mock=args.mock) as arduino:
            arduino_label = "MOCK" if args.mock else str(arduino.port)
            print(f"Webcam pipeline started (camera={args.camera}, arduino={arduino_label}).")
            print("Press 'q' in the video window to quit.")

            current_led = False
            pending_state: Optional[bool] = None
            pending_count = 0
            manual_override: Optional[bool] = None

            while True:
                ok, frame = cap.read()
                if not ok:
                    print("Warning: Failed to read frame from webcam.", file=sys.stderr)
                    break

                result = detector.detect(frame)

                if manual_override is not None:
                    desired_led = manual_override
                    pending_state = None
                    pending_count = 0
                else:
                    if result.detected == current_led:
                        pending_state = None
                        pending_count = 0
                        desired_led = current_led
                    else:
                        if pending_state == result.detected:
                            pending_count += 1
                        else:
                            pending_state = result.detected
                            pending_count = 1
                        desired_led = (
                            result.detected
                            if pending_count >= max(1, args.debounce_frames)
                            else current_led
                        )

                if desired_led != current_led:
                    response = arduino.set_led(desired_led)
                    current_led = desired_led
                    print(
                        f"State -> {'TRIGGERED (LED ON)' if current_led else 'IDLE (LED OFF)'} "
                        f"| Arduino replied: {response}"
                    )

                _draw_overlay(frame, result, current_led, manual_override, arduino_label)
                cv2.imshow(WINDOW_TITLE, frame)

                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):  # q or ESC
                    break
                elif key == ord("b"):
                    detector.capture_background(frame)
                    print("Captured background reference (switched to background-diff mode).")
                elif key == ord("c"):
                    detector.clear_background()
                    print("Cleared background reference (switched to darkness mode).")
                elif key in (ord("+"), ord("=")):
                    detector.adjust_threshold(+1)
                elif key in (ord("-"), ord("_")):
                    detector.adjust_threshold(-1)
                elif key == ord("1"):
                    manual_override = True
                    print("Manual override: LED ON")
                elif key == ord("0"):
                    manual_override = False
                    print("Manual override: LED OFF")
                elif key == ord("a"):
                    manual_override = None
                    print("Returned to AUTO webcam detection mode.")
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
