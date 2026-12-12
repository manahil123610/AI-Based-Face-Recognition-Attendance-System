"""Read models and user-profile writes used by the admin pages."""

import database


def list_users():
    """Every user with encoding, consent and attendance counts."""
    with database.connect() as conn:
        return conn.execute(
            "SELECT u.*,"
            " (SELECT COUNT(*) FROM face_encodings e WHERE e.user_id = u.id) AS encodings,"
            " (SELECT COUNT(*) FROM consent c WHERE c.user_id = u.id AND c.given = 1)"
            "   AS consented,"
            " (SELECT COUNT(*) FROM attendance a WHERE a.user_id = u.id) AS days_marked"
            " FROM users u ORDER BY u.name COLLATE NOCASE"
        ).fetchall()


def get_user(user_id: int):
    with database.connect() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def create_user(
    name: str, employee_id: str | None, department: str | None, active: bool = True
) -> int:
    """Insert a profile without face encodings; registration adds those later."""
    with database.connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (name, employee_id, department, active)"
            " VALUES (?, ?, ?, ?)",
            (name, employee_id, department, 1 if active else 0),
        )
        conn.commit()
        return cur.lastrowid


def update_user(
    user_id: int,
    name: str,
    employee_id: str | None,
    department: str | None,
    active: bool,
) -> None:
    with database.connect() as conn:
        conn.execute(
            "UPDATE users SET name = ?, employee_id = ?, department = ?, active = ?"
            " WHERE id = ?",
            (name, employee_id, department, 1 if active else 0, user_id),
        )
        conn.commit()


def employee_id_taken(employee_id: str, exclude_user_id: int | None = None) -> bool:
    with database.connect() as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE employee_id = ?", (employee_id,)
        ).fetchone()
    return bool(row) and row["id"] != exclude_user_id


def daily_rows(day: str):
    """Active users left-joined with their attendance row for one date."""
    with database.connect() as conn:
        return conn.execute(
            "SELECT u.id AS user_id, u.name, u.employee_id, u.department,"
            " a.check_in, a.status, a.method, a.confidence, a.marked_by"
            " FROM users u LEFT JOIN attendance a"
            "   ON a.user_id = u.id AND a.date = ?"
            " WHERE u.active = 1 ORDER BY u.name COLLATE NOCASE",
            (day,),
        ).fetchall()


def monthly_rows(month: str):
    """Per-user totals for every date in 'YYYY-MM'."""
    with database.connect() as conn:
        return conn.execute(
            "SELECT u.id AS user_id, u.name, u.employee_id, u.department,"
            " COUNT(a.id) AS recorded_days,"
            " COALESCE(SUM(CASE WHEN a.status IN ('Present', 'Late')"
            "   THEN 1 ELSE 0 END), 0) AS present_days,"
            " COALESCE(SUM(CASE WHEN a.status = 'Late' THEN 1 ELSE 0 END), 0)"
            "   AS late_days,"
            " COALESCE(SUM(CASE WHEN a.method = 'manual' THEN 1 ELSE 0 END), 0)"
            "   AS manual_days"
            " FROM users u LEFT JOIN attendance a"
            "   ON a.user_id = u.id AND a.date LIKE ?"
            " WHERE u.active = 1"
            " GROUP BY u.id ORDER BY u.name COLLATE NOCASE",
            (month + "-%",),
        ).fetchall()


def attendance_for_day(day: str):
    """Latest attendance rows for one date, used by the dashboard table."""
    with database.connect() as conn:
        return conn.execute(
            "SELECT a.*, u.name, u.employee_id FROM attendance a"
            " JOIN users u ON u.id = a.user_id WHERE a.date = ?"
            " ORDER BY a.check_in DESC",
            (day,),
        ).fetchall()


def recent_audit(limit: int = 8):
    with database.connect() as conn:
        return conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
