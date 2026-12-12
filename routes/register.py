"""Face registration: consent, webcam capture, encoding storage."""

import sqlite3
from datetime import datetime

from flask import Blueprint, jsonify, render_template, request, session

import config
import database
from camera import camera
from face_engine import KnownFaces, to_blob
from registration_capture import capture_registration_frames
from routes.auth import login_required

register_bp = Blueprint("register", __name__)


@register_bp.route("/register")
@login_required
def page():
    return render_template("register.html", min_frames=config.MIN_REGISTRATION_FRAMES,
                           max_frames=config.MAX_REGISTRATION_FRAMES)


@register_bp.route("/api/register", methods=["POST"])
@login_required
def create():
    data = request.get_json(silent=True) or request.form
    name = (data.get("name") or "").strip()
    employee_id = (data.get("employee_id") or "").strip() or None
    department = (data.get("department") or "").strip() or None
    consent = str(data.get("consent", "")).lower() in {"1", "true", "on", "yes"}

    if len(name) < 2:
        return jsonify(ok=False, error="Enter the person's full name (at least 2 characters)."), 400
    if not consent:
        return jsonify(ok=False, error="Consent is required before capturing face data."), 400

    db = database.get_db()
    if employee_id:
        duplicate = db.execute(
            "SELECT name FROM users WHERE employee_id = ?", (employee_id,)
        ).fetchone()
        if duplicate:
            return jsonify(
                ok=False, error=f"Employee ID '{employee_id}' is already used by {duplicate['name']}."
            ), 409

    encodings, error, captured = capture_registration_frames(camera)
    if error:
        return jsonify(ok=False, error=error, captured=captured), 400

    known = KnownFaces.load()
    for encoding in encodings:
        match = known.match(encoding)
        if match and match.distance < config.DUPLICATE_FACE_DISTANCE:
            return jsonify(
                ok=False,
                error=f"This face looks already registered as {match.name} "
                      f"(distance {match.distance:.2f}). Delete that user first or contact an admin.",
            ), 409

    consent_at = datetime.now().isoformat(timespec="seconds")
    try:
        with database.connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (name, employee_id, department) VALUES (?, ?, ?)",
                (name, employee_id, department),
            )
            user_id = cur.lastrowid
            conn.executemany(
                "INSERT INTO face_encodings (user_id, frame_index, encoding) VALUES (?, ?, ?)",
                [(user_id, i, to_blob(enc)) for i, enc in enumerate(encodings)],
            )
            conn.execute(
                "INSERT INTO consent (user_id, given, consent_at, note) VALUES (?, 1, ?, ?)",
                (user_id, consent_at, "webcam registration form"),
            )
            conn.commit()
    except sqlite3.IntegrityError as exc:
        return jsonify(ok=False, error=f"Could not save user: {exc}"), 409
    except Exception as exc:
        return jsonify(ok=False, error=f"Database error: {exc}"), 500

    database.log_audit(
        "user_registered",
        entity="user",
        entity_id=user_id,
        details=f"name={name} frames={captured} consent_at={consent_at}",
        admin_id=session.get("admin_id"),
    )
    return jsonify(
        ok=True,
        user_id=user_id,
        name=name,
        frames=captured,
        message=f"{name} registered with {captured} face encodings. No photos were saved.",
    )
