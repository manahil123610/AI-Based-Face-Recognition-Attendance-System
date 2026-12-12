"""Overlay drawing for the live MJPEG frames."""

import cv2

FONT = cv2.FONT_HERSHEY_SIMPLEX


def draw_results(frame, results) -> None:
    """Draw green boxes for known faces, red for unknown, plus a label."""
    height, width = frame.shape[:2]
    for item in results:
        top, right, bottom, left = item["box"]
        top, bottom = max(0, top), min(height - 1, bottom)
        left, right = max(0, left), min(width - 1, right)
        color = (40, 170, 40) if item["known"] else (30, 30, 220)
        cv2.rectangle(frame, (left, top), (right, bottom), color, 2)
        label = item["label"]
        (text_w, text_h), _ = cv2.getTextSize(label, FONT, 0.48, 1)
        y = top - 8 if top - 8 > text_h else bottom + text_h + 10
        cv2.rectangle(frame, (left, y - text_h - 6), (left + text_w + 8, y + 3), color, -1)
        cv2.putText(frame, label, (left + 4, y - 2), FONT, 0.48, (255, 255, 255), 1, cv2.LINE_AA)
