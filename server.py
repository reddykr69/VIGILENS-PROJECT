import os
import sys
import cv2
import time
import datetime
import threading
import socket
import tkinter as tk
from tkinter import filedialog
from flask import Flask, render_template, jsonify, request, Response

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from detection import ObjectDetector
from ownership import OwnershipTracker
from alert import AlertSystem
import supabase_db


app = Flask(__name__, template_folder='templates', static_folder='static')

# ── Global state ────────────────────────────────────────────────────────────
monitoring_active  = False
monitoring_thread  = None
latest_frame       = None
detected_objects   = []
active_alerts      = []
alert_source_name  = "Camera 0"
frame_lock         = threading.Lock()

# ── Runtime-configurable thresholds (exposed via /api/settings) ─────────────
settings = {
    "distance_threshold": 200,   # pixels before bag is considered unattended
    "time_threshold":     15,    # seconds before alert fires
    "conf_threshold":     0.50,  # YOLO confidence cutoff
}

# ── ML systems ───────────────────────────────────────────────────────────────
detector     = ObjectDetector(conf_threshold=settings["conf_threshold"])
tracker      = OwnershipTracker(
    distance_threshold=settings["distance_threshold"],
    time_threshold=settings["time_threshold"]
)
alert_system = AlertSystem()


# ── Camera Utility ───────────────────────────────────────────────────────────
def get_available_cameras():
    available = []
    for i in range(5):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            available.append({"index": str(i), "name": f"Camera {i}"})
            cap.release()
    return available


# ── Detection Loop ────────────────────────────────────────────────────────────
def monitoring_loop(source):
    global monitoring_active, latest_frame, detected_objects, active_alerts, alert_source_name

    try:
        source_id      = int(source)
        alert_source_name = f"Camera {source_id}"
    except ValueError:
        source_id      = source
        alert_source_name = os.path.basename(source)

    cap = cv2.VideoCapture(source_id)
    if not cap.isOpened():
        print(f"[VigiLens] Error: Could not open source: {source}")
        monitoring_active = False
        return

    print(f"[VigiLens] Monitoring started → {alert_source_name}")

    while monitoring_active:
        ret, frame = cap.read()
        if not ret:
            print("[VigiLens] Stream finished or disconnected.")
            break

        display_frame = cv2.resize(frame, (960, 540))

        persons, bags = detector.detect(display_frame)
        alerts        = tracker.check_abandonment(bags, persons)

        for person in persons:
            display_frame = alert_system.draw_person(display_frame, person)

        # Build alert status mapping (keyed by bag_id string)
        alert_bags = {
            (str(a["bag"]["track_id"]) if a["bag"].get("track_id", -1) != -1 else str(a["bag"]["box"])): a
            for a in alerts
        }

        current_active_alerts = []
        for bag in bags:
            bag_id = (str(bag["track_id"])
                      if bag.get("track_id", -1) != -1
                      else str(bag["box"]))

            if bag_id in alert_bags:
                # Fully abandoned — draw threat-level coloured alert box
                alert_info   = alert_bags[bag_id]
                threat_level = alert_info.get("threat_level", "high")
                display_frame = alert_system.draw_alert(
                    display_frame, bag, alert_info["elapsed"], threat_level
                )
                entry = alert_system.log_alert(
                    bag_id, bag, source=alert_source_name,
                    threat_level=threat_level
                )
                current_active_alerts.append({
                    "time":         entry["time"],
                    "object":       entry["object"],
                    "source":       entry["source"],
                    "threat_level": threat_level,
                    "status":       entry.get("status", "Alert"),
                    "bag_id":       bag_id,
                })
            elif bag_id in tracker.abandoned_timers:
                # Counting down — draw amber warning box with timer
                elapsed = time.time() - tracker.abandoned_timers[bag_id]
                display_frame = alert_system.draw_warning(
                    display_frame, bag, elapsed, settings["time_threshold"], "low"
                )
            else:
                # Owner is close — draw green normal box
                display_frame = alert_system.draw_normal(display_frame, bag)

        # Clean up logged alerts for bags that are no longer unattended
        unattended_ids = set(tracker.abandoned_timers.keys())
        alert_system.logged_bag_ids.intersection_update(unattended_ids)

        current_detected_objects = [
            {"label": p["label"], "conf": p["conf"]} for p in persons
        ] + [
            {"label": b["label"], "conf": b["conf"]} for b in bags
        ]

        with frame_lock:
            ret_enc, jpeg = cv2.imencode('.jpg', display_frame)
            if ret_enc:
                latest_frame = jpeg.tobytes()
            detected_objects = current_detected_objects
            for a in current_active_alerts:
                dup = any(
                    ea.get("bag_id") == a["bag_id"]
                    for ea in active_alerts
                )
                if not dup:
                    active_alerts.append(a)

        time.sleep(0.033)   # ~30 FPS cap

    cap.release()
    print("[VigiLens] Monitoring stopped.")
    monitoring_active = False
    with frame_lock:
        latest_frame     = None
        detected_objects = []


# ── MJPEG Stream ──────────────────────────────────────────────────────────────
def gen_frame_stream():
    while monitoring_active:
        with frame_lock:
            frame = latest_frame
        if frame is not None:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
        time.sleep(0.033)


# ═══════════════════════════ ROUTES ═══════════════════════════════════════════

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/login', methods=['POST'])
def login():
    data     = request.json or {}
    email    = data.get('username')  # Frontend sends 'username' field (which we treat as email)
    password = data.get('password')
    
    if not email or not password:
        return jsonify({"success": False, "error": "Email and password are required"}), 400
        
    # Gather client environment info
    ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    user_agent = request.headers.get('User-Agent', 'Unknown')
    try:
        hostname = socket.gethostname()
    except Exception:
        hostname = "Unknown Host"
        
    res = supabase_db.login_user(email, password, ip, user_agent, hostname)
    
    if res.get("success"):
        return jsonify({
            "success": True, 
            "user": res.get("user")
        })
    return jsonify({"success": False, "error": res.get("error", "Incorrect credentials")}), 401


@app.route('/api/register', methods=['POST'])
def register():
    data = request.json or {}
    email = data.get('email')
    password = data.get('password')
    name = data.get('name')
    phone = data.get('phone')
    role = data.get('role', 'Security Officer')
    department = data.get('department', 'Central Monitoring')
    
    if not email or not password or not name:
        return jsonify({"success": False, "error": "Email, password, and name are required."}), 400
        
    res = supabase_db.register_user(email, password, name, phone, role, department)
    if res.get("success"):
        return jsonify({"success": True})
    return jsonify({"success": False, "error": res.get("error")}), 400


@app.route('/api/update_alert_status', methods=['POST'])
def update_alert_status():
    data = request.json or {}
    bag_id = data.get('bag_id')
    status = data.get('status')  # 'Verified Threat' or 'False Alarm'
    resolved_by = data.get('resolved_by')
    
    if not bag_id or not status:
        return jsonify({"success": False, "error": "Missing bag_id or status"}), 400
        
    is_false_alarm = (status == 'False Alarm')
    
    # Update local CSV and memory
    alert_system.update_alert_status(bag_id, status)
    
    # Update in-memory active alerts list
    global active_alerts
    with frame_lock:
        for alert in active_alerts:
            if alert.get("bag_id") == str(bag_id):
                alert["status"] = status
    
    # Update Supabase
    res = supabase_db.update_alert_status_db(bag_id, status, is_false_alarm, resolved_by)
    
    if res.get("success"):
        return jsonify({"success": True})
    return jsonify({"success": False, "error": res.get("error", "Failed to update database status")}), 500



@app.route('/api/cameras', methods=['GET'])
def get_cameras():
    return jsonify({"cameras": get_available_cameras()})


@app.route('/api/select_video', methods=['POST'])
def select_video():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    filepath = filedialog.askopenfilename(
        title="Open Video File",
        filetypes=[("Video Files", "*.mp4 *.avi *.mkv"), ("All Files", "*.*")]
    )
    root.destroy()
    return jsonify({"filepath": filepath})


@app.route('/api/start', methods=['POST'])
def start():
    global monitoring_active, monitoring_thread
    if monitoring_active:
        return jsonify({"success": False, "error": "Already monitoring"})

    data   = request.json or {}
    source = data.get('source', '0')

    monitoring_active = True
    monitoring_thread = threading.Thread(
        target=monitoring_loop, args=(source,), daemon=True
    )
    monitoring_thread.start()
    return jsonify({"success": True})


@app.route('/api/stop', methods=['POST'])
def stop():
    global monitoring_active
    monitoring_active = False
    return jsonify({"success": True})


@app.route('/api/reset_alerts', methods=['POST'])
def reset_alerts():
    global active_alerts
    tracker.reset()          # uses upgraded reset() that clears all state
    alert_system.reset()
    with frame_lock:
        active_alerts = []
    return jsonify({"success": True})


# ── Settings endpoint (read + write thresholds) ───────────────────────────────
@app.route('/api/settings', methods=['GET'])
def get_settings():
    return jsonify(settings)


@app.route('/api/settings', methods=['POST'])
def update_settings():
    """Update runtime thresholds without restarting the app."""
    global detector, tracker
    data = request.json or {}

    if "distance_threshold" in data:
        settings["distance_threshold"] = int(data["distance_threshold"])
        tracker.distance_threshold = settings["distance_threshold"]

    if "time_threshold" in data:
        settings["time_threshold"] = int(data["time_threshold"])
        tracker.time_threshold = settings["time_threshold"]

    if "conf_threshold" in data:
        settings["conf_threshold"] = float(data["conf_threshold"])
        detector.conf_threshold = settings["conf_threshold"]

    return jsonify({"success": True, "settings": settings})


@app.route('/api/status', methods=['GET'])
def get_status():
    with frame_lock:
        return jsonify({
            "active_monitoring":   monitoring_active,
            "detected_objects":    detected_objects,
            "active_alerts":       active_alerts,   # each has threat_level field
            "alert_history_count": len(alert_system.alert_log),
        })


@app.route('/api/history', methods=['GET'])
def get_history():
    # Attempt to load from Supabase first
    db_history = supabase_db.fetch_alerts_db()
    
    history_list = []
    if db_history:
        # Get resolver names
        client = supabase_db.get_supabase_client()
        resolvers = {}
        if client:
            resolver_uuids = list(set(entry.get("resolved_by") for entry in db_history if entry.get("resolved_by")))
            if resolver_uuids:
                try:
                    prof_res = client.table("profiles").select("id, name").in_("id", resolver_uuids).execute()
                    if prof_res and prof_res.data:
                        resolvers = {p["id"]: p["name"] for p in prof_res.data}
                except Exception as e:
                    print(f"[VigiLens DB] Error fetching profiles for resolvers: {e}")

        for entry in db_history:
            # Parse created_at UTC ISO string
            dt_str = entry.get("created_at", "")
            date_part = "-"
            time_part = "-"
            if dt_str:
                try:
                    # '2026-06-11T14:02:47.123456+00:00' or local format
                    # Convert to local time or simple extraction
                    if 'T' in dt_str:
                        parts = dt_str.split('T')
                        # Convert UTC date/time parts
                        date_part = parts[0]
                        time_part = parts[1].split('.')[0].split('+')[0]
                except Exception:
                    pass
            
            resolved_by_name = resolvers.get(entry.get("resolved_by")) or "-"
            resolved_at = entry.get("resolved_at")

            history_list.append({
                "date":         date_part,
                "time":         time_part,
                "object":       entry.get("object_type", ""),
                "source":       entry.get("source", ""),
                "status":       entry.get("status", "Alert"),
                "threat_level": entry.get("threat_level", "high"),
                "bag_id":       entry.get("bag_id", ""),
                "resolved_by_name": resolved_by_name,
                "resolved_at": resolved_at
            })
    else:
        # Fall back to CSV history
        history_list = alert_system.load_history_from_csv()
        
    today       = datetime.date.today().isoformat()
    today_count = sum(1 for e in history_list if e.get("date") == today)
    
    # We want last flagged item type
    # For DB history, history_list is ordered newest to oldest, so the first element is the newest
    # For CSV history, load_history_from_csv is ordered oldest to newest, so the last element is the newest
    if db_history and history_list:
        last_type = history_list[0]["object"].title()
    elif history_list:
        last_type = history_list[-1]["object"].title()
    else:
        last_type = "-"
    
    # Reverse history list if it was loaded from CSV so that newer items are first in the list
    if not db_history:
        history_list.reverse()
 
    return jsonify({
        "total_alerts":    len(history_list),
        "today_alerts":    today_count,
        "last_alert_type": last_type,
        "history":         history_list,
    })


@app.route('/api/clear_history', methods=['POST'])
def clear_history():
    global active_alerts
    import os
    from alert import LOG_FILE
    alert_system.reset()
    tracker.reset()
    with frame_lock:
        active_alerts = []
    # Wipe CSV file
    try:
        if os.path.exists(LOG_FILE):
            os.remove(LOG_FILE)
        # Recreate header
        from alert import _ensure_csv_header
        _ensure_csv_header()
    except Exception as e:
        print(f"[VigiLens] CSV clear error: {e}")
    return jsonify({"success": True})


@app.route('/api/video_feed')
def video_feed():
    if not monitoring_active:
        return "Stream inactive", 400
    return Response(
        gen_frame_stream(),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


if __name__ == '__main__':
    import webbrowser
    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host='127.0.0.1', port=5000, debug=False, threaded=True)
