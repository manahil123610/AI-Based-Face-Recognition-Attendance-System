"""Live camera page, MJPEG stream and status API."""

import time

from flask import Blueprint, Response, jsonify, render_template, request

from camera import camera
from routes.auth import login_required

live_bp = Blueprint("live", __name__)


@live_bp.route("/live")
@login_required
def page():
    return render_template("live.html")


@live_bp.route("/video_feed")
@login_required
def video_feed():
    if not camera.running:
        return Response("Camera is not running.", status=503, mimetype="text/plain")

    def generate():
        while True:
            jpeg = camera.latest_jpeg()
            if jpeg is None:
                if not camera.running:
                    break
                time.sleep(0.03)
                continue
            yield (
                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                + str(len(jpeg)).encode()
                + b"\r\n\r\n"
                + jpeg
                + b"\r\n"
            )
            time.sleep(0.03)

    response = Response(generate(), mimetype="multipart/x-mixed-replace; boundary=frame")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    return response


@live_bp.route("/api/camera/start", methods=["POST"])
@login_required
def camera_start():
    ok = camera.start()
    status = camera.status()
    return jsonify(ok=ok, **status), (200 if ok else 503)


@live_bp.route("/api/camera/stop", methods=["POST"])
@login_required
def camera_stop():
    camera.stop()
    return jsonify(ok=True, **camera.status())


@live_bp.route("/api/live/status")
@login_required
def live_status():
    try:
        after = int(request.args.get("after", "0"))
    except ValueError:
        after = 0
    status = camera.status()
    events = camera.events_after(after)
    next_event = events[-1]["id"] if events else after
    return jsonify(ok=True, next_event=next_event, events=events, **status)
