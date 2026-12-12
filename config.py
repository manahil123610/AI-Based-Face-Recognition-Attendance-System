"""Central configuration.

Every tunable lives here and can be overridden with environment variables.
No secrets are stored in the database or in templates.
"""

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
DATABASE_PATH = Path(os.environ.get("ATTENDANCE_DB", INSTANCE_DIR / "attendance.db"))

# --- Flask / session -------------------------------------------------------
SECRET_KEY = os.environ.get(
    "SECRET_KEY", "dev-only-secret-please-set-SECRET_KEY-in-production"
)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

# --- Seed admin ------------------------------------------------------------
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or None
FALLBACK_ADMIN_PASSWORD = "admin123"

# --- Camera ----------------------------------------------------------------
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
CAMERA_WIDTH = int(os.environ.get("CAMERA_WIDTH", "640"))
CAMERA_HEIGHT = int(os.environ.get("CAMERA_HEIGHT", "480"))
JPEG_QUALITY = 80

# --- Recognition -----------------------------------------------------------
FACE_TOLERANCE = 0.5          # face_recognition distance threshold
DETECTION_SCALE = 0.25        # frames are resized to 1/4 for detection
PROCESS_EVERY_N_FRAMES = 3    # run recognition on every 3rd captured frame
MIN_FACE_PIXELS = 60          # ignore very small detections
MATCH_CACHE_SECONDS = 3.0     # reload known encodings at most this often

# --- Registration ----------------------------------------------------------
MIN_REGISTRATION_FRAMES = 5
MAX_REGISTRATION_FRAMES = 10
REGISTRATION_TIMEOUT_SECONDS = 20
DUPLICATE_FACE_DISTANCE = 0.45  # same person already registered

# --- Liveness (blink via Eye Aspect Ratio) ---------------------------------
# EAR is compared against a per-face rolling baseline instead of one global
# constant: open-eye EAR varies a lot between people (0.18 - 0.32).
EAR_THRESHOLD = 0.21        # fallback before a baseline exists
EAR_MIN_THRESHOLD = 0.15    # absolute floor counted as "eye closed"
EAR_DROP_RATIO = 0.72       # blink when EAR < baseline * 0.72
EAR_RECOVER_RATIO = 0.86    # confirmed when EAR recovers above baseline * 0.86
EAR_BASELINE_MIN = 0.18     # do not judge a blink before baseline is believable
BLINK_CONSEC_FRAMES = 2
TRACK_MAX_MISSES = 6

# --- Live alerts -----------------------------------------------------------
UNKNOWN_ALERT_COOLDOWN = 6.0
EVENT_BUFFER_SIZE = 200
