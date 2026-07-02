"""
VigiLens PDD — Global Configuration Constants

Lightweight config for the web-based PDD version.
No Supabase, no PyQt — local-only surveillance dashboard.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ---------------------------------------------------------------------------
# Path Resolution (handles PyInstaller frozen mode)
# ---------------------------------------------------------------------------
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
    APP_DIR  = Path(os.path.dirname(sys.executable))
else:
    BASE_DIR = Path(__file__).resolve().parent
    APP_DIR  = BASE_DIR

# Supabase Configurations
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")


# ---------------------------------------------------------------------------
# Application Metadata
# ---------------------------------------------------------------------------
APP_NAME        = "VigiLens"
APP_VERSION     = "2.1.0"
APP_DESCRIPTION = "AI-Powered Abandoned Object Detection System"

# ---------------------------------------------------------------------------
# AI Model Configuration
# ---------------------------------------------------------------------------
MODEL_PATH      = str(BASE_DIR / "yolov8m.pt")
TRACKER_CONFIG  = str(BASE_DIR / "bytetrack.yaml")

DETECTION_CONFIDENCE = 0.50
IOU_THRESHOLD        = 0.45

# Target COCO class IDs
CLASS_PERSON   = 0
CLASS_BACKPACK = 24
CLASS_HANDBAG  = 26
CLASS_SUITCASE = 28

TARGET_OBJECT_CLASSES = [CLASS_BACKPACK, CLASS_HANDBAG, CLASS_SUITCASE]
TARGET_ALL_CLASSES    = [CLASS_PERSON] + TARGET_OBJECT_CLASSES

CLASS_NAMES = {
    CLASS_PERSON:   "Person",
    CLASS_BACKPACK: "Backpack",
    CLASS_HANDBAG:  "Handbag",
    CLASS_SUITCASE: "Suitcase",
}

# ---------------------------------------------------------------------------
# Per-Class Confidence Thresholds
# ---------------------------------------------------------------------------
# Stricter for persons — prevents curtains/walls being classified as people.
PERSON_CONFIDENCE_THRESHOLD = 0.60
# Slightly more permissive for bags so we don't miss partially-occluded items.
OBJECT_CONFIDENCE_THRESHOLD = 0.40

# Persons must be detected for this many consecutive frames before being
# treated as real (suppresses one-frame ghost detections).
PERSON_TEMPORAL_FRAMES = 5

# ---------------------------------------------------------------------------
# Owner-Object Association
# ---------------------------------------------------------------------------
PROXIMITY_THRESHOLD  = 150   # px — max dist for initial owner assignment
FAR_THRESHOLD        = 300   # px — dist at which owner is "separated"
OWNERSHIP_LOCK_FRAMES = 10   # min frames before association is stable

# ---------------------------------------------------------------------------
# Abandonment Detection
# ---------------------------------------------------------------------------
ABANDONMENT_TIMEOUT_SEC = 15    # default seconds before flagging abandoned
MIN_ABANDONMENT_TIMEOUT = 5
MAX_ABANDONMENT_TIMEOUT = 300

# ---------------------------------------------------------------------------
# Threat Level Thresholds (seconds of abandonment)
# ---------------------------------------------------------------------------
THREAT_LOW_MIN      = 15    # Low      : 15 – 30 s
THREAT_MEDIUM_MIN   = 30    # Medium   : 30 – 60 s
THREAT_HIGH_MIN     = 60    # High     : 60 – 120 s
THREAT_CRITICAL_MIN = 120   # Critical : > 120 s

# ---------------------------------------------------------------------------
# Video / Stream Configuration
# ---------------------------------------------------------------------------
DEFAULT_FPS            = 30
FRAME_RESIZE_WIDTH     = 640
FRAME_RESIZE_HEIGHT    = 480
DISPLAY_WIDTH          = 960
DISPLAY_HEIGHT         = 540
RECONNECT_DELAY_SEC    = 3
MAX_RECONNECT_ATTEMPTS = 10

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGS_DIR   = APP_DIR / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

LOG_LEVEL  = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-22s | %(message)s"
LOG_FILE   = str(LOGS_DIR / "vigilens.log")
