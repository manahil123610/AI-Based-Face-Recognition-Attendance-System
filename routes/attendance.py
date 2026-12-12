"""Attendance listing plus audited manual marking/correction."""

from datetime import datetime

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

import database
from routes.auth import login_required

attendance_bp = Blueprint("attendance", __name__)

STATUSES = ("Present", "Late", "Absent")


def _valid_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (TypeError, ValueError):
        return False


@attendance_bp.route("/attendance")
@login_required
def page():
    date = request.args.get("date") or database.today_str()
    if not _valid_date(date):
        date = database.today_str()

    db = database.get_db()
    rows = db.execute(
        "SELECT a.*, u.name, u.employee_id FROM attendance a"
        " JOIN users u ON u.id = a.user_id WHERE a.date = ?"
        " ORDER BY a.check_in DESC",
        (date,),
    ).fetchall()
    summary = {
        "present": sum(1 for r in rows if r["status"] == "Present"),
        "late": sum(1 for r in rows if r["status"] == "Late"),
        "absent": sum(1 for r in rows if r["status"] == "Absent"),
        "manual": sum(1 for r in rows if r["method"] == "manual"),
    }
    users = db.execute(
        "SELECT id, name, employee_id FROM users WHERE active = 1 ORDER BY name"
    ).fetchall()
    audit = db.execute(
        "SELECT * FROM audit_log WHERE action LIKE 'attendance%'"
        " ORDER BY id DESC LIMIT 8"
    ).fetchall()
    return render_template(
        "attendance.html", rows=rows, date=date, summary=summary, users=users, audit=audit,
        statuses=STATUSES, today=database.today_str(),
    )


@attendance_bp.route("/attendance/manual", methods=["POST"])
@login_required
def manual():
    try:
        user_id = int(request.form.get("user_id", ""))
    except ValueError:
        flash("Choose a user.", "error")
        return redirect(url_for("attendance.page"))

    date = request.form.get("date") or database.today_str()
    time_value = request.form.get("time") or datetime.now().strftime("%H:%M")
    status = request.form.get("status", "Present")
    status = status if status in STATUSES else "Present"

    if not _valid_date(date):
        flash("Invalid date.", "error")
        return redirect(url_for("attendance.page"))
    try:
        check_in = datetime.strptime(time_value, "%H:%M").strftime("%H:%M:%S")
    except ValueError:
        flash("Invalid time. Use HH:MM.", "error")
        return redirect(url_for("attendance.page", date=date))

    db = database.get_db()
    user = db.execute("SELECT id, name FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        flash("User not found.", "error")
        return redirect(url_for("attendance.page", date=date))

    action = database.upsert_manual_attendance(
        user_id=user_id,
        date=date,
        check_in=check_in,
        status=status,
        admin_id=session.get("admin_id"),
        admin_username=session.get("admin_username"),
    )
    verb = "corrected" if action == "attendance_corrected" else "marked"
    flash(f"Attendance {verb} for {user['name']} ({status}, {check_in}). Audit entry written.", "success")
    return redirect(url_for("attendance.page", date=date))
