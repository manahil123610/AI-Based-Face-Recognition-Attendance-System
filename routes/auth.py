"""Login / logout and the login_required decorator."""

from functools import wraps

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

import database

auth_bp = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin_id"):
        return redirect(url_for("main.dashboard"))

    error = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        row = database.get_admin(username) if username else None
        if row and check_password_hash(row["password_hash"], password):
            session.clear()
            session["admin_id"] = row["id"]
            session["admin_username"] = row["username"]
            session.permanent = True
            flash(f"Welcome back, {row['username']}.", "success")
            target = request.form.get("next") or request.args.get("next")
            if not target or not target.startswith("/"):
                target = url_for("main.dashboard")
            return redirect(target)
        error = "Invalid username or password."
        database.log_audit(
            "login_failed", entity="admin", details=f"username={username or '(empty)'}"
        )

    return render_template("login.html", error=error), (401 if error else 200)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    username = session.get("admin_username")
    if username:
        database.log_audit("logout", entity="admin", details=f"username={username}")
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))
