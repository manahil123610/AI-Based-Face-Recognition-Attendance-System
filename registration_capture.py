"""Capture 5-10 registration encodings, exactly one face per frame."""

import time

import cv2

import config
from face_engine import detect_locations, encode_single, scale_locations


def capture_registration_frames(camera):
    """Returns (encodings, error, count). Raw frames are never stored."""
    if not camera.start():
        return [], camera.status().get("error") or "Camera unavailable.", 0

    encodings = []
    deadline = time.time() + config.REGISTRATION_TIMEOUT_SECONDS
    last_id = -1
    while len(encodings) < config.MAX_REGISTRATION_FRAMES and time.time() < deadline:
        frame, frame_id = camera.snapshot()
        if frame is None or frame_id == last_id:
            time.sleep(0.05)
            continue
        last_id = frame_id
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        half = cv2.resize(rgb, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        locations = scale_locations(detect_locations(half), 2)
        if len(locations) > 1:
            return [], (
                "More than one face is in frame. Only the person registering may be visible."
            ), len(encodings)
        if not locations:
            time.sleep(0.08)
            continue
        encoding = encode_single(rgb, locations[0])
        if encoding is not None:
            encodings.append(encoding)
        time.sleep(0.12)

    if len(encodings) < config.MIN_REGISTRATION_FRAMES:
        return [], (
            f"Only {len(encodings)} usable frame(s) captured. "
            f"Need at least {config.MIN_REGISTRATION_FRAMES}. "
            "Face the camera in good light and retry."
        ), len(encodings)
    return encodings, None, len(encodings)
