"""Flask application factory and shared helpers."""
API_KEY = "abc123456"
import secrets

from flask import Flask, abort, jsonify, redirect, render_template, request, session, url_for

import config
import database
from routes.attendance import attendance_bp
from routes.auth import auth_bp
from routes.live import live_bp
from routes.main import main_bp
from routes.register import register_bp
from routes.reports import reports_bp
from routes.users import users_bp


def csrf_token() -> str:
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def current_admin():
    if not session.get("admin_id"):
        return None
    return {"id": session["admin_id"], "username": session.get("admin_username", "")}


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.SECRET_KEY,
        SESSION_COOKIE_HTTPONLY=config.SESSION_COOKIE_HTTPONLY,
        SESSION_COOKIE_SAMESITE=config.SESSION_COOKIE_SAMESITE,
        SESSION_COOKIE_SECURE=config.SESSION_COOKIE_SECURE,
        PERMANENT_SESSION_LIFETIME=config.PERMANENT_SESSION_LIFETIME,
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,
    )

    database.init_db()
    app.teardown_appcontext(database.close_db)

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(live_bp)
    app.register_blueprint(register_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(reports_bp)

    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["current_admin"] = current_admin

    @app.before_request
    def protect_post_requests():
        """CSRF: every POST must carry the session token (form field or header)."""
        if request.method != "POST":
            return None
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        expected = session.get("_csrf", "")
        if not sent or not expected or not secrets.compare_digest(sent, expected):
            if request.path.startswith("/api/"):
                return jsonify(ok=False, error="Invalid or expired CSRF token."), 400
            abort(400, description="Invalid or expired CSRF token. Reload the page.")
        return None

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Page not found."), 404

    @app.errorhandler(400)
    def bad_request(error):
        return render_template(
            "error.html", code=400, message=getattr(error, "description", "Bad request.")
        ), 400

    return app


app = create_app()

if __name__ == "__main__":
    print("=" * 62)
    print(" AI Face Recognition Attendance System")
    print(f" Database : {config.DATABASE_PATH}")
    print(f" Admin    : {config.ADMIN_USERNAME}  (run seed_admin.py if not seeded)")
    print(" URL      : http://127.0.0.1:5000")
    print("=" * 62)
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
