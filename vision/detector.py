"""Placeholder detector for testing webcam-to-Arduino control.

Swap out `PlaceholderBeanDetector` for a trained coffee bean detector/classifier
once you have a dataset and model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np


@dataclass
class DetectionResult:
    """Output of a single frame evaluation."""

    detected: bool
    label: str
    score: float
    threshold: float
    roi: tuple[int, int, int, int]
    mode: str


class PlaceholderBeanDetector:
    """Simple ROI-based detector for verifying the webcam -> Arduino loop.

    Supports two modes:
    - `darkness` (default): triggers when average grayscale brightness inside the
      center box drops below `brightness_threshold` (e.g. a roasted bean or hand
      entering the frame).
    - `background-diff`: once `capture_background(frame)` is called, triggers when
      the fraction of pixels differing from the captured background exceeds
      `diff_ratio_threshold`.
    """

    def __init__(
        self,
        roi_fraction: float = 0.35,
        brightness_threshold: float = 95.0,
        diff_pixel_delta: int = 25,
        diff_ratio_threshold: float = 0.12,
    ) -> None:
        self.roi_fraction = roi_fraction
        self.brightness_threshold = brightness_threshold
        self.diff_pixel_delta = diff_pixel_delta
        self.diff_ratio_threshold = diff_ratio_threshold
        self._bg_roi_gray: Optional[np.ndarray] = None

    @property
    def mode(self) -> str:
        return "background-diff" if self._bg_roi_gray is not None else "darkness"

    def _compute_roi(self, frame: np.ndarray) -> tuple[int, int, int, int]:
        height, width = frame.shape[:2]
        box_w = max(20, int(width * self.roi_fraction))
        box_h = max(20, int(height * self.roi_fraction))
        x1 = (width - box_w) // 2
        y1 = (height - box_h) // 2
        return (x1, y1, x1 + box_w, y1 + box_h)

    def _extract_gray_roi(
        self, frame: np.ndarray, roi: tuple[int, int, int, int]
    ) -> np.ndarray:
        x1, y1, x2, y2 = roi
        crop = frame[y1:y2, x1:x2]
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(gray, (5, 5), 0)

    def capture_background(self, frame: np.ndarray) -> None:
        """Capture the current ROI as the empty-scene reference."""
        roi = self._compute_roi(frame)
        self._bg_roi_gray = self._extract_gray_roi(frame, roi)

    def clear_background(self) -> None:
        """Return to simple darkness-threshold detection."""
        self._bg_roi_gray = None

    def adjust_threshold(self, step: int) -> None:
        """Nudge the active threshold up or down (`step` is +1 or -1)."""
        if self._bg_roi_gray is not None:
            self.diff_ratio_threshold = float(
                np.clip(self.diff_ratio_threshold + step * 0.02, 0.02, 0.90)
            )
        else:
            self.brightness_threshold = float(
                np.clip(self.brightness_threshold + step * 5.0, 10.0, 245.0)
            )

    def detect(self, frame: np.ndarray) -> DetectionResult:
        """Evaluate a BGR frame and return whether the trigger is active."""
        roi = self._compute_roi(frame)
        gray = self._extract_gray_roi(frame, roi)

        if self._bg_roi_gray is not None and self._bg_roi_gray.shape == gray.shape:
            diff = cv2.absdiff(gray, self._bg_roi_gray)
            changed_ratio = float(np.mean(diff > self.diff_pixel_delta))
            detected = changed_ratio >= self.diff_ratio_threshold
            return DetectionResult(
                detected=detected,
                label="OBJECT" if detected else "IDLE",
                score=changed_ratio,
                threshold=self.diff_ratio_threshold,
                roi=roi,
                mode="background-diff",
            )

        mean_brightness = float(np.mean(gray))
        detected = mean_brightness <= self.brightness_threshold
        return DetectionResult(
            detected=detected,
            label="OBJECT" if detected else "IDLE",
            score=mean_brightness,
            threshold=self.brightness_threshold,
            roi=roi,
            mode="darkness",
        )
