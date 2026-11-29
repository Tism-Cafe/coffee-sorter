"""MediaPipe-based hand gesture detector for Thumbs Up and Middle Finger.

Uses MediaPipe's `HandLandmarker` (21 hand landmarks) and geometric finger-extension
rules so it works reliably for both left and right hands without needing a custom
gesture classifier model.
"""

from __future__ import annotations

import math
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional, Sequence

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision


GestureLabel = Literal["THUMBS_UP", "MIDDLE_FINGER", "NONE"]

DEFAULT_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "hand_landmarker.task"

# MediaPipe 21-point hand landmark indices
WRIST = 0
THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

HAND_CONNECTIONS = tuple(
    (conn.start, conn.end) for conn in vision.HandLandmarksConnections.HAND_CONNECTIONS
)


@dataclass
class GestureResult:
    """Output of a single frame hand gesture evaluation."""

    gesture: GestureLabel
    hand_detected: bool
    landmarks_px: Optional[list[tuple[int, int]]] = None
    finger_states: Optional[dict[str, bool]] = None


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _angle_deg(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> float:
    """Return the angle ABC in degrees (0..180)."""
    ba = (a[0] - b[0], a[1] - b[1])
    bc = (c[0] - b[0], c[1] - b[1])
    mag = math.hypot(*ba) * math.hypot(*bc)
    if mag < 1e-6:
        return 0.0
    cos_val = max(-1.0, min(1.0, (ba[0] * bc[0] + ba[1] * bc[1]) / mag))
    return math.degrees(math.acos(cos_val))


def _is_finger_extended(
    pts: Sequence[tuple[float, float]], mcp: int, pip: int, dip: int, tip: int
) -> bool:
    """True when a non-thumb finger is clearly extended outward."""
    wrist = pts[WRIST]
    d_tip = _dist(wrist, pts[tip])
    d_pip = _dist(wrist, pts[pip])
    d_dip = _dist(wrist, pts[dip])
    pip_angle = _angle_deg(pts[mcp], pts[pip], pts[tip])
    return d_tip > d_pip * 1.15 and d_tip > d_dip * 1.03 and pip_angle > 135.0


def _is_finger_curled(
    pts: Sequence[tuple[float, float]],
    palm_center: tuple[float, float],
    mcp: int,
    pip: int,
    tip: int,
) -> bool:
    """True when a non-thumb finger is folded/curled (not extended)."""
    wrist = pts[WRIST]
    if _dist(wrist, pts[tip]) < _dist(wrist, pts[pip]) * 1.08:
        return True
    if _dist(palm_center, pts[tip]) < _dist(palm_center, pts[pip]) * 1.12:
        return True
    if _angle_deg(pts[mcp], pts[pip], pts[tip]) < 115.0:
        return True
    return False


def classify_hand_landmarks(
    pts: Sequence[tuple[float, float]],
) -> tuple[GestureLabel, dict[str, bool]]:
    """Classify 21 pixel-space (x, y) hand landmarks into THUMBS_UP, MIDDLE_FINGER, or NONE.

    Image coordinates have y increasing downward (smaller y = higher on screen).
    """
    if len(pts) != 21:
        return "NONE", {}

    palm_indices = (WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP)
    palm_center = (
        sum(pts[i][0] for i in palm_indices) / len(palm_indices),
        sum(pts[i][1] for i in palm_indices) / len(palm_indices),
    )
    palm_scale = max(_dist(pts[WRIST], pts[MIDDLE_MCP]), 1.0)

    index_ext = _is_finger_extended(pts, INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP)
    middle_ext = _is_finger_extended(pts, MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP)
    ring_ext = _is_finger_extended(pts, RING_MCP, RING_PIP, RING_DIP, RING_TIP)
    pinky_ext = _is_finger_extended(pts, PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP)

    index_curled = _is_finger_curled(pts, palm_center, INDEX_MCP, INDEX_PIP, INDEX_TIP)
    middle_curled = _is_finger_curled(pts, palm_center, MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP)
    ring_curled = _is_finger_curled(pts, palm_center, RING_MCP, RING_PIP, RING_TIP)
    pinky_curled = _is_finger_curled(pts, palm_center, PINKY_MCP, PINKY_PIP, PINKY_TIP)

    # Thumb geometry: extended away from palm AND pointing upward
    thumb_dy = pts[THUMB_MCP][1] - pts[THUMB_TIP][1]  # positive when pointing UP
    thumb_dx = abs(pts[THUMB_TIP][0] - pts[THUMB_MCP][0])
    thumb_straight = _angle_deg(pts[THUMB_CMC], pts[THUMB_MCP], pts[THUMB_TIP]) > 130.0
    thumb_away_from_palm = _dist(pts[THUMB_TIP], pts[INDEX_MCP]) > palm_scale * 0.45
    thumb_pointing_up = (
        pts[THUMB_TIP][1] < pts[THUMB_IP][1] < pts[THUMB_MCP][1]
        and thumb_dy > thumb_dx * 0.7
        and pts[THUMB_TIP][1] < pts[INDEX_MCP][1] - palm_scale * 0.15
    )
    thumb_up = thumb_straight and thumb_away_from_palm and thumb_pointing_up

    finger_states = {
        "thumb_up": thumb_up,
        "index": index_ext,
        "middle": middle_ext,
        "ring": ring_ext,
        "pinky": pinky_ext,
    }

    # 1) Middle Finger: middle strictly extended; index, ring, pinky curled
    if middle_ext and not index_ext and not ring_ext and not pinky_ext:
        if index_curled and ring_curled and pinky_curled:
            # Ensure middle tip clearly extends beyond the other curled fingertips
            d_mid = _dist(pts[WRIST], pts[MIDDLE_TIP])
            other_max = max(
                _dist(pts[WRIST], pts[INDEX_TIP]),
                _dist(pts[WRIST], pts[RING_TIP]),
                _dist(pts[WRIST], pts[PINKY_TIP]),
            )
            if other_max < d_mid * 0.82:
                return "MIDDLE_FINGER", finger_states

    # 2) Thumbs Up: thumb extended upward; all four other fingers curled
    if thumb_up and not index_ext and not middle_ext and not ring_ext and not pinky_ext:
        if index_curled and middle_curled and ring_curled and pinky_curled:
            return "THUMBS_UP", finger_states

    return "NONE", finger_states


def ensure_model_downloaded(model_path: Path = DEFAULT_MODEL_PATH) -> Path:
    """Download MediaPipe's hand_landmarker.task model if not already cached locally."""
    if model_path.exists():
        return model_path

    model_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading MediaPipe HandLandmarker model to {model_path}...")
    urllib.request.urlretrieve(DEFAULT_MODEL_URL, model_path)
    return model_path


class HandGestureDetector:
    """Real-time MediaPipe HandLandmarker wrapper for Thumbs Up and Middle Finger."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        min_detection_confidence: float = 0.6,
        min_presence_confidence: float = 0.6,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        resolved_model = ensure_model_downloaded(model_path or DEFAULT_MODEL_PATH)
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(resolved_model)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_timestamp_ms = 0

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self) -> "HandGestureDetector":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def detect(self, frame_bgr: np.ndarray, timestamp_ms: Optional[int] = None) -> GestureResult:
        """Run hand landmark tracking on a BGR OpenCV frame and classify the gesture."""
        if timestamp_ms is None or timestamp_ms <= self._last_timestamp_ms:
            timestamp_ms = self._last_timestamp_ms + 33
        self._last_timestamp_ms = timestamp_ms

        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
        result = self._landmarker.detect_for_video(mp_image, timestamp_ms)

        if not result.hand_landmarks:
            return GestureResult(gesture="NONE", hand_detected=False)

        height, width = frame_bgr.shape[:2]
        hand = result.hand_landmarks[0]
        pts_float = [(lm.x * width, lm.y * height) for lm in hand]
        pts_px = [(int(round(x)), int(round(y))) for x, y in pts_float]

        gesture, finger_states = classify_hand_landmarks(pts_float)
        return GestureResult(
            gesture=gesture,
            hand_detected=True,
            landmarks_px=pts_px,
            finger_states=finger_states,
        )


def draw_hand_landmarks(frame_bgr: np.ndarray, result: GestureResult) -> None:
    """Draw the 21 hand landmarks and skeleton connections onto the frame."""
    if not result.landmarks_px:
        return

    if result.gesture == "THUMBS_UP":
        bone_color = (0, 220, 100)
    elif result.gesture == "MIDDLE_FINGER":
        bone_color = (0, 80, 255)
    else:
        bone_color = (200, 200, 200)

    for start_idx, end_idx in HAND_CONNECTIONS:
        cv2.line(
            frame_bgr,
            result.landmarks_px[start_idx],
            result.landmarks_px[end_idx],
            bone_color,
            2,
            cv2.LINE_AA,
        )

    for x, y in result.landmarks_px:
        cv2.circle(frame_bgr, (x, y), 4, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(frame_bgr, (x, y), 4, bone_color, 1, cv2.LINE_AA)
