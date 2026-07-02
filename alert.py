"""
VigiLens PDD — Alert System  (v2 — threat-level aware)

Changes from v1:
  - draw_alert() uses ThreatClassifier color (green → amber → orange → red)
  - draw_warning() shows threat level badge on the frame
  - log_alert() stores threat_level in CSV and in-memory log
  - load_history_from_csv() reads threat_level column (backwards-compatible)
"""

import cv2
import csv
import os
import datetime
import threading
import winsound

from core.threat_classifier import ThreatClassifier
import supabase_db


# Optional Windows toast
try:
    from winotify import Notification, audio as winotify_audio
    _WINOTIFY_AVAILABLE = True
except ImportError:
    _WINOTIFY_AVAILABLE = False

# CSV log file stored next to the script
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "alert_log.csv")

_threat = ThreatClassifier()


def _ensure_csv_header():
    """Create the CSV file with header row if it does not yet exist."""
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Date", "Time", "Object", "Camera/Source", "Status", "Threat", "BagID"])

_ensure_csv_header()



class AlertSystem:
    def __init__(self):
        self.alert_log       = []          # in-memory log for current session
        self._toast_cooldown = {}          # {object_label: last_toast_time}
        self.logged_bag_ids  = set()       # bags already logged this session

    # ── FRAME DRAWING ─────────────────────────────────────────────────────────

    def draw_alert(self, frame, bag, elapsed, threat_level: str = "high"):
        """Draw a colour-coded abandoned-object box (threat-level aware)."""
        x1, y1, x2, y2 = bag["box"]
        color = _threat.get_threat_color(threat_level)

        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)

        label = f"[{_threat.get_threat_label(threat_level)}] UNATTENDED {bag['label'].upper()}"
        cv2.putText(frame, label, (x1, y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.70, color, 2)
        cv2.putText(frame, f"Unattended: {int(elapsed)}s", (x1, y2 + 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        return frame

    def draw_normal(self, frame, bag):
        """Green box — bag attended by owner."""
        x1, y1, x2, y2 = bag["box"]
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 220, 0), 2)
        cv2.putText(frame, f"{bag['label']} {bag['conf']:.0%}",
                    (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 220, 0), 2)
        return frame

    def draw_warning(self, frame, bag, elapsed, limit, threat_level: str = "low"):
        """Amber countdown box with threat badge."""
        x1, y1, x2, y2 = bag["box"]
        color = (0, 215, 255)  # Amber color for warnings/countdowns

        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, f"[{_threat.get_threat_label(threat_level)}] UNATTENDED {bag['label'].upper()}",
                    (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.60, color, 2)
        cv2.putText(frame, f"Timer: {int(elapsed)}s / {int(limit)}s",
                    (x1, y2 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        return frame

    def draw_person(self, frame, person):
        """Cyan-green box for detected persons."""
        x1, y1, x2, y2 = person["box"]
        color = (0, 220, 90)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(frame, f"Person {person['conf']:.0%}",
                    (x1, y1 - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        return frame

    # ── ALERT LOGGING & NOTIFICATIONS ─────────────────────────────────────────

    def log_alert(self, bag_id, bag, source="Camera 0", threat_level: str = "high"):
        if bag_id in self.logged_bag_ids:
            # Already logged — return existing entry without duplicate writes
            for entry in reversed(self.alert_log):
                if entry.get("bag_id") == bag_id:
                    return entry
            return {
                "date": "", "time": "",
                "object": bag["label"], "source": source,
                "status": "Alert", "threat_level": threat_level,
                "bag_id": bag_id,
            }

        self.logged_bag_ids.add(bag_id)
        now       = datetime.datetime.now()
        timestamp = now.strftime("%H:%M:%S")
        date_str  = now.strftime("%Y-%m-%d")

        entry = {
            "date":         date_str,
            "time":         timestamp,
            "object":       bag["label"],
            "source":       source,
            "status":       "Alert",
            "threat_level": threat_level,
            "bag_id":       bag_id,
        }
        self.alert_log.append(entry)

        # Persist to CSV
        try:
            with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow([
                    date_str, timestamp,
                    bag["label"], source, "Alert", threat_level, bag_id
                ])
        except Exception as e:
            print(f"[VigiLens] CSV write error: {e}")

        # Persist to Supabase DB (non-blocking thread)
        threading.Thread(
            target=supabase_db.log_alert_db,
            args=(bag_id, bag["label"], source, threat_level),
            daemon=True
        ).start()

        # Audio alarm (non-blocking)
        freq = 1200 if threat_level in ("high", "critical") else 900
        threading.Thread(target=lambda: winsound.Beep(freq, 600), daemon=True).start()

        # Windows toast (rate-limited)
        self._send_toast(bag["label"], source, threat_level)

        return entry

    def _send_toast(self, object_label, source, threat_level="high"):
        if not _WINOTIFY_AVAILABLE:
            return
        import time
        now  = time.time()
        last = self._toast_cooldown.get(object_label, 0)
        if now - last < 30:
            return
        self._toast_cooldown[object_label] = now

        def _show():
            try:
                toast = Notification(
                    app_id="VigiLens",
                    title=f"⚠ [{threat_level.upper()}] Unattended Object",
                    msg=f"{object_label.title()} left unattended — {source}",
                    duration="short",
                )
                toast.set_audio(winotify_audio.Default, loop=False)
                toast.show()
            except Exception as e:
                print(f"[VigiLens] Toast error: {e}")

        threading.Thread(target=_show, daemon=True).start()

    # ── UTILITY ───────────────────────────────────────────────────────────────

    def reset(self):
        self.alert_log.clear()
        self.logged_bag_ids.clear()

    def load_history_from_csv(self):
        """Load all-time alert history from the persistent CSV log."""
        history = []
        if not os.path.exists(LOG_FILE):
            return history
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    history.append({
                        "date":         row.get("Date", ""),
                        "time":         row.get("Time", ""),
                        "object":       row.get("Object", ""),
                        "source":       row.get("Camera/Source", ""),
                        "status":       row.get("Status", "Alert"),
                        "threat_level": row.get("Threat", "high"),  # backwards-compat
                        "bag_id":       row.get("BagID", ""),
                    })
        except Exception as e:
            print(f"[VigiLens] CSV read error: {e}")
        return history

    def update_alert_status(self, bag_id, status):
        """Update the status of an alert in memory and in CSV."""
        bag_id_str = str(bag_id)
        # Update in-memory log
        for entry in self.alert_log:
            if entry.get("bag_id") == bag_id_str:
                entry["status"] = status

        # Update in CSV
        if not os.path.exists(LOG_FILE):
            return
        rows = []
        updated = False
        try:
            with open(LOG_FILE, "r", newline="", encoding="utf-8") as f:
                reader = csv.reader(f)
                headers = next(reader, None)
                if headers:
                    rows.append(headers)
                    bag_id_idx = headers.index("BagID") if "BagID" in headers else -1
                    status_idx = headers.index("Status") if "Status" in headers else 4
                    for row in reader:
                        if bag_id_idx != -1 and len(row) > bag_id_idx and row[bag_id_idx] == bag_id_str:
                            if len(row) > status_idx:
                                row[status_idx] = status
                                updated = True
                        rows.append(row)
            if updated:
                with open(LOG_FILE, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerows(rows)
        except Exception as e:
            print(f"[VigiLens] CSV status update error: {e}")