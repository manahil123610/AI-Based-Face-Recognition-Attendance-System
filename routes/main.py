"""Dashboard and top-level pages."""

from datetime import datetime

from flask import Blueprint, redirect, render_template, request, session, url_for

import database
import queries
from routes.auth import login_required

main_bp = Blueprint("main", __name__)


def _valid_day(value: str | None) -> str | None:
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


@main_bp.route("/")
def index():
    if session.get("admin_id"):
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("auth.login"))


@main_bp.route("/dashboard")
@login_required
def dashboard():
    db = database.get_db()
    today = database.today_str()
    day = _valid_day(request.args.get("date")) or today

    present_today = db.execute(
        "SELECT COUNT(*) c FROM attendance"
        " WHERE date = ? AND status IN ('Present', 'Late')",
        (today,),
    ).fetchone()["c"]
    active_users = db.execute(
        "SELECT COUNT(*) c FROM users WHERE active = 1"
    ).fetchone()["c"]
    stats = {
        "users": db.execute("SELECT COUNT(*) c FROM users").fetchone()["c"],
        "active": active_users,
        "encodings": db.execute("SELECT COUNT(*) c FROM face_encodings").fetchone()["c"],
        "present_today": present_today,
        "absent_today": max(active_users - present_today, 0),
        "consented": db.execute(
            "SELECT COUNT(*) c FROM consent WHERE given = 1"
        ).fetchone()["c"],
    }
    return render_template(
        "dashboard.html",
        stats=stats,
        users=queries.list_users(),
        day=day,
        today=today,
        rows=queries.attendance_for_day(day),
    )
