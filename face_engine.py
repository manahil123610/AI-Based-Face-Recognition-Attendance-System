"""Face detection, recognition, encoding storage and blink liveness."""

import math
from dataclasses import dataclass, field

import face_recognition
import numpy as np

import config
import database

ENCODING_SIZE = 128
ENCODING_DTYPE = np.float64


def to_blob(encoding: np.ndarray) -> bytes:
    return np.asarray(encoding, dtype=ENCODING_DTYPE).tobytes()


def from_blob(blob: bytes) -> np.ndarray | None:
    arr = np.frombuffer(blob, dtype=ENCODING_DTYPE)
    if arr.size != ENCODING_SIZE:
        return None
    return arr.astype(np.float64)


def detect_locations(rgb_small: np.ndarray) -> list[tuple[int, int, int, int]]:
    return face_recognition.face_locations(rgb_small, model="hog")


def encode_single(rgb_frame: np.ndarray, location) -> np.ndarray | None:
    encodings = face_recognition.face_encodings(rgb_frame, [location], num_jitters=0)
    return encodings[0] if encodings else None


def scale_locations(locations, factor: int):
    return [(t * factor, r * factor, b * factor, l * factor) for (t, r, b, l) in locations]


def landmarks_for(rgb_frame, locations, model="large"):
    try:
        return face_recognition.face_landmarks(rgb_frame, face_locations=locations, model=model)
    except Exception:
        return []


def eye_aspect_ratio(eye) -> float | None:
    """EAR = (|p2-p6| + |p3-p5|) / (2 * |p1-p4|)."""
    if not eye or len(eye) != 6:
        return None
    a = math.dist(eye[1], eye[5])
    b = math.dist(eye[2], eye[4])
    c = math.dist(eye[0], eye[3])
    if c == 0:
        return None
    return (a + b) / (2.0 * c)


def blink_ear(landmarks: dict) -> float | None:
    """Average EAR of both eyes, or None when landmarks are incomplete."""
    left = eye_aspect_ratio(landmarks.get("left_eye"))
    right = eye_aspect_ratio(landmarks.get("right_eye"))
    if left is None or right is None:
        return None
    return (left + right) / 2.0


@dataclass
class Match:
    user_id: int
    name: str
    distance: float
    confidence: float


class KnownFaces:
    """In-memory snapshot of all active users' encodings."""

    def __init__(self, encodings=None, user_ids=None, names=None):
        self.encodings = np.asarray(encodings, dtype=np.float64) if encodings else np.empty((0, 128))
        self.user_ids = user_ids or []
        self.names = names or []

    @property
    def count(self) -> int:
        return len(self.user_ids)

    @classmethod
    def load(cls) -> "KnownFaces":
        encodings, user_ids, names = [], [], []
        for row in database.fetch_known_encodings():
            enc = from_blob(row["encoding"])
            if enc is None:
                continue
            encodings.append(enc)
            user_ids.append(row["user_id"])
            names.append(row["name"])
        return cls(encodings, user_ids, names)

    def match(self, encoding: np.ndarray) -> Match | None:
        if self.count == 0:
            return None
        distances = np.linalg.norm(self.encodings - encoding, axis=1)
        idx = int(np.argmin(distances))
        distance = float(distances[idx])
        if distance > config.FACE_TOLERANCE:
            return None
        return Match(
            user_id=self.user_ids[idx],
            name=self.names[idx],
            distance=round(distance, 4),
            confidence=round(max(0.0, (1.0 - distance)) * 100, 1),
        )


@dataclass
class LivenessState:
    below: int = 0
    blink_seen: bool = False
    last_ear: float | None = None
    last_seen: float = 0.0
    history: list = field(default_factory=list)


class LivenessTracker:
    """Per-face blink detector.

    Blink = EAR drops sharply below the face's own open-eye baseline and then
    recovers. The 68-point landmark model is required: the 5-point model only
    exposes two points per eye, which cannot produce a valid EAR.
    """

    def __init__(self):
        self.states: dict[str, LivenessState] = {}

    def update(self, key: str, ear: float | None, now: float) -> LivenessState:
        state = self.states.setdefault(key, LivenessState())
        state.last_seen = now
        state.last_ear = ear
        if ear is None:
            return state
        state.history.append(round(ear, 4))
        del state.history[:-15]

        if len(state.history) >= 4:
            # 75th percentile ignores a single noisy spike, unlike max().
            baseline = float(np.percentile(state.history, 75))
        else:
            baseline = 0.0
        if baseline < config.EAR_BASELINE_MIN or baseline > 0.45:
            state.below = 0
            return state

        closed_line = max(config.EAR_MIN_THRESHOLD, baseline * config.EAR_DROP_RATIO)
        open_line = max(config.EAR_MIN_THRESHOLD, baseline * config.EAR_RECOVER_RATIO)

        if ear < closed_line:
            state.below += 1
        else:
            if state.below >= config.BLINK_CONSEC_FRAMES and ear >= open_line:
                state.blink_seen = True
            state.below = 0
        return state

    def prune(self, now: float, ttl: float = 3.0) -> None:
        stale = [k for k, s in self.states.items() if now - s.last_seen > ttl]
        for key in stale:
            del self.states[key]
