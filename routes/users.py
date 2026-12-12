"""Admin user management: list, add, edit, activate/deactivate, delete."""

import sqlite3

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import database
import queries
from routes.auth import login_required

users_bp = Blueprint("users", __name__)


def _safe_next(default_endpoint: str = "users.page"):
    """Only follow local paths, never external redirects."""
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith("//"):
        return target
    return url_for(default_endpoint)


def _form_values() -> dict:
    return {
        "name": (request.form.get("name") or "").strip(),
        "employee_id": (request.form.get("employee_id") or "").strip() or None,
        "department": (request.form.get("department") or "").strip() or None,
        "active": request.form.get("active") == "on",
    }


def _validate(values: dict) -> str | None:
    if len(values["name"]) < 2:
        return "Enter the person's full name (at least 2 characters)."
    if len(values["name"]) > 80:
        return "Name is too long (80 characters maximum)."
    if values["employee_id"] and len(values["employee_id"]) > 40:
        return "Employee ID is too long (40 characters maximum)."
    return None


@users_bp.route("/users")
@login_required
def page():
    return render_template("users.html", users=queries.list_users())


@users_bp.route("/users/add", methods=["POST"])
@login_required
def add():
    values = _form_values()
    error = _validate(values)
    if error:
        flash(error, "error")
        return redirect(_safe_next())

    if values["employee_id"] and queries.employee_id_taken(values["employee_id"]):
        flash(f"Employee ID '{values['employee_id']}' is already in use.", "error")
        return redirect(_safe_next())

    try:
        user_id = queries.create_user(
            values["name"], values["employee_id"], values["department"],
            values["active"],
        )
    except sqlite3.IntegrityError:
        flash("That employee ID is already in use.", "error")
        return redirect(_safe_next())

    database.log_audit(
        "user_added",
        entity="user",
        entity_id=user_id,
        details=f"name={values['name']} employee_id={values['employee_id'] or '-'}",
        admin_id=session.get("admin_id"),
    )
    flash(
        f"{values['name']} added. Open Register to capture face encodings for them.",
        "success",
    )
    return redirect(_safe_next())


@users_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit(user_id: int):
    user = queries.get_user(user_id)
    if not user:
        abort(404)

    if request.method == "POST":
        values = _form_values()
        error = _validate(values)
        if error:
            flash(error, "error")
            return render_template("user_edit.html", user=user), 400
        if values["employee_id"] and queries.employee_id_taken(
            values["employee_id"], exclude_user_id=user_id
        ):
            flash(f"Employee ID '{values['employee_id']}' is already in use.", "error")
            return render_template("user_edit.html", user=user), 409

        try:
            queries.update_user(
                user_id,
                values["name"],
                values["employee_id"],
                values["department"],
                values["active"],
            )
        except sqlite3.IntegrityError:
            flash("That employee ID is already in use.", "error")
            return render_template("user_edit.html", user=user), 409

        database.log_audit(
            "user_updated",
            entity="user",
            entity_id=user_id,
            details=(
                f"name={values['name']} employee_id={values['employee_id'] or '-'}"
                f" active={int(values['active'])}"
            ),
            admin_id=session.get("admin_id"),
        )
        flash(f"{values['name']} updated.", "success")
        return redirect(url_for("users.page"))

    return render_template("user_edit.html", user=user)


@users_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete(user_id: int):
    user = queries.get_user(user_id)
    if not user:
        abort(404)
    if database.delete_user(
        user_id, session.get("admin_id"), session.get("admin_username")
    ):
        flash(
            f"{user['name']} deleted. Face encodings, consent and attendance were "
            "removed with them.",
            "success",
        )
    return redirect(_safe_next())
