"""Threaded webcam capture, MJPEG encoding and the recognition/liveness loop."""

import threading
import time

import cv2
import face_recognition

import config
import database
from face_engine import (
    KnownFaces,
    LivenessTracker,
    blink_ear,
    detect_locations,
    encode_single,
    scale_locations,
)
from overlay import draw_results


class CameraManager:
    def __init__(self):
        self._lock = threading.RLock()
        self._cap = None
        self._running = False
        self._cap_thread = None
        self._proc_thread = None
        self._raw = None
        self._raw_id = 0
        self._jpeg = None
        self._results = []
        self._events = []
        self._next_event = 1
        self._known = KnownFaces()
        self._known_at = 0.0
        self._liveness = LivenessTracker()
        self._handled = set()
        self._unknown_last = 0.0
        self._last_process = 0.0
        self._error = None

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> bool:
        with self._lock:
            if self._running:
                return True
            cap = cv2.VideoCapture(config.CAMERA_INDEX, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(config.CAMERA_INDEX)
            if not cap.isOpened():
                cap.release()
                self._error = (
                    f"Camera {config.CAMERA_INDEX} could not be opened. "
                    "Close other apps using the webcam and try again."
                )
                return False
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_HEIGHT)
            ok, frame = cap.read()
            if not ok or frame is None:
                cap.release()
                self._error = "Camera opened but no frame was received."
                return False
            self._cap = cap
            self._raw = frame
            self._running = True
            self._error = None
            self._handled.clear()
            self._unknown_last = 0.0
            self._emit("info", "Camera started.")
            self._cap_thread = threading.Thread(target=self._capture_loop, daemon=True)
            self._proc_thread = threading.Thread(target=self._process_loop, daemon=True)
            self._cap_thread.start()
            self._proc_thread.start()
            return True

    def stop(self) -> None:
        with self._lock:
            if not self._running:
                return
            self._running = False
            cap, self._cap = self._cap, None
        if cap is not None:
            cap.release()
        for thread in (self._cap_thread, self._proc_thread):
            if thread and thread.is_alive():
                thread.join(timeout=1.5)
        with self._lock:
            self._jpeg = None
            self._results = []
        self._emit("info", "Camera stopped.")

    @property
    def running(self) -> bool:
        return self._running

    def status(self) -> dict:
        with self._lock:
            return {
                "running": self._running,
                "error": self._error,
                "known_encodings": self._known.count,
                "faces": [dict(face) for face in self._results],
            }

    def events_after(self, after: int = 0) -> list[dict]:
        with self._lock:
            return [dict(e) for e in self._events if e["id"] > after]

    def latest_jpeg(self):
        with self._lock:
            return self._jpeg

    def snapshot(self):
        """Latest raw BGR frame plus its id, used by registration capture."""
        with self._lock:
            return self._raw, self._raw_id

    # -- threads -----------------------------------------------------------
    def _capture_loop(self) -> None:
        cap = self._cap
        while self._running and cap is not None:
            ok, frame = cap.read()
            if not ok or frame is None:
                with self._lock:
                    self._error = "Webcam stream ended unexpectedly."
                    self._running = False
                break
            with self._lock:
                results = self._results
            draw_results(frame, results)
            ok, buf = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), config.JPEG_QUALITY]
            )
            if ok:
                with self._lock:
                    self._raw = frame.copy()
                    self._raw_id += 1
                    self._jpeg = buf.tobytes()

    def _process_loop(self) -> None:
        last_id = -1
        while self._running:
            with self._lock:
                frame, frame_id = self._raw, self._raw_id
            if frame is None or frame_id == last_id or frame_id % config.PROCESS_EVERY_N_FRAMES:
                time.sleep(0.02)
                continue
            now = time.time()
            if now - self._last_process < 0.10:
                time.sleep(0.02)
                continue
            self._last_process = now
            last_id = frame_id
            try:
                self._process(frame)
            except Exception as exc:  # keep the stream alive
                self._emit("error", f"Recognition error: {exc}")
                time.sleep(0.2)

    # -- recognition -------------------------------------------------------
    def _refresh_known(self, now: float) -> None:
        if now - self._known_at >= config.MATCH_CACHE_SECONDS:
            self._known = KnownFaces.load()
            self._known_at = now

    def _process(self, frame) -> None:
        now = time.time()
        self._refresh_known(now)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        small = cv2.resize(
            rgb, None, fx=config.DETECTION_SCALE, fy=config.DETECTION_SCALE,
            interpolation=cv2.INTER_AREA,
        )
        factor = int(1 / config.DETECTION_SCALE)
        locations = scale_locations(detect_locations(small), factor)
        locations = [
            loc for loc in locations
            if (loc[1] - loc[3]) >= config.MIN_FACE_PIXELS
            and (loc[2] - loc[0]) >= config.MIN_FACE_PIXELS
        ]
        results = []
        landmarks = {}
        if locations:
            try:
                marks = face_recognition.face_landmarks(rgb, face_locations=locations, model="large")
                landmarks = {i: m for i, m in enumerate(marks) if m}
            except Exception:
                landmarks = {}

        for i, loc in enumerate(locations):
            encoding = encode_single(rgb, loc)
            if encoding is None:
                continue
            match = self._known.match(encoding)
            ear = blink_ear(landmarks.get(i, {}))
            top, right, bottom, left = loc

            if match:
                state = self._liveness.update(f"u{match.user_id}", ear, now)
                blink = state.blink_seen
                self._handle_known(match, blink)
                label = f"{match.name} {match.confidence:.0f}%"
                if not blink:
                    label += " - blink to mark"
                results.append({
                    "name": match.name, "known": True, "blink": blink, "distance": match.distance,
                    "confidence": match.confidence, "ear": None if ear is None else round(ear, 3),
                    "label": label, "box": [top, right, bottom, left],
                })
            else:
                if now - self._unknown_last >= config.UNKNOWN_ALERT_COOLDOWN:
                    self._unknown_last = now
                    self._emit("unknown", "Unknown face detected - not logged.")
                results.append({
                    "name": "Unknown", "known": False, "blink": False, "distance": None,
                    "confidence": None, "ear": None if ear is None else round(ear, 3),
                    "label": "Unknown", "box": [top, right, bottom, left],
                })

        self._liveness.prune(now)
        with self._lock:
            self._results = results

    def _handle_known(self, match, blink: bool) -> None:
        if not blink or match.user_id in self._handled:
            return
        outcome, record = database.mark_attendance(
            match.user_id, method="auto", confidence=match.confidence
        )
        self._handled.add(match.user_id)
        if outcome == "marked":
            self._emit("present", f"{match.name} marked Present at {record.get('check_in')}.",
                       user_id=match.user_id)
        else:
            when = record.get("check_in", "earlier")
            self._emit("already", f"{match.name} already marked today (check-in {when}).",
                       user_id=match.user_id)

    def _emit(self, kind: str, message: str, **extra) -> None:
        with self._lock:
            event = {"id": self._next_event, "type": kind, "message": message,
                     "at": time.strftime("%H:%M:%S")}
            event.update(extra)
            self._next_event += 1
            self._events.append(event)
            self._events = self._events[-config.EVENT_BUFFER_SIZE:]

camera = CameraManager()
