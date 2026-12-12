"""Daily and monthly attendance reports with CSV export."""

import csv
import io
from datetime import date, datetime, timedelta

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for

import database
import queries
from routes.auth import login_required

reports_bp = Blueprint("reports", __name__)

CSV_MIME = "text/csv; charset=utf-8"


def _parse_day(value: str | None) -> str | None:
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def _parse_month(value: str | None) -> str | None:
    try:
        return datetime.strptime(value or "", "%Y-%m").strftime("%Y-%m")
    except ValueError:
        return None


def weekdays_elapsed(month: str) -> int:
    """Mon-Fri days from the 1st of the month up to today (past months: full month)."""
    first = datetime.strptime(month + "-01", "%Y-%m-%d").date()
    today = date.today()
    if first > today:
        return 0
    following = date(first.year + first.month // 12, first.month % 12 + 1, 1)
    end = min(following - timedelta(days=1), today)
    days, cursor = 0, first
    while cursor <= end:
        if cursor.weekday() < 5:
            days += 1
        cursor += timedelta(days=1)
    return days


def _daily(day: str):
    """One row per active user, with Absent filled in for missing records."""
    future = day > database.today_str()
    records = []
    for row in queries.daily_rows(day):
        status = row["status"] or ("—" if future else "Absent")
        records.append(
            {
                "name": row["name"],
                "employee_id": row["employee_id"] or "",
                "department": row["department"] or "",
                "status": status,
                "check_in": row["check_in"] or "",
                "method": row["method"] or "",
                "confidence": row["confidence"],
                "marked_by": row["marked_by"] or ("auto (camera)" if row["method"] else ""),
            }
        )
    summary = {
        "present": sum(1 for r in records if r["status"] == "Present"),
        "late": sum(1 for r in records if r["status"] == "Late"),
        "absent": sum(1 for r in records if r["status"] == "Absent"),
        "expected": len(records),
    }
    attended = summary["present"] + summary["late"]
    summary["rate"] = round(100 * attended / len(records)) if records else 0
    return records, summary, future


def _monthly(month: str):
    """Per-user present/late/absent counts against weekdays elapsed."""
    expected = weekdays_elapsed(month)
    records = []
    for row in queries.monthly_rows(month):
        present, late = row["present_days"], row["late_days"]
        absent = max(expected - present, 0)
        records.append(
            {
                "name": row["name"],
                "employee_id": row["employee_id"] or "",
                "department": row["department"] or "",
                "present": present,
                "late": late,
                "absent": absent,
                "recorded": row["recorded_days"],
                "manual": row["manual_days"],
                "rate": round(100 * present / expected) if expected else 0,
            }
        )
    summary = {
        "expected": expected,
        "marked": sum(r["present"] for r in records),
        "absent": sum(r["absent"] for r in records),
        "rate": (
            round(100 * sum(r["present"] for r in records) / (expected * len(records)))
            if expected and records
            else 0
        ),
    }
    return records, summary


def _send_csv(filename: str, header: list[str], rows: list[list]) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(
        buffer.getvalue().encode("utf-8-sig"),
        mimetype=CSV_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@reports_bp.route("/reports")
@login_required
def page():
    day = _parse_day(request.args.get("date")) or database.today_str()
    month = _parse_month(request.args.get("month")) or date.today().strftime("%Y-%m")

    daily_records, daily_summary, future = _daily(day)
    monthly_records, monthly_summary = _monthly(month)
    return render_template(
        "reports.html",
        date=day,
        month=month,
        today=database.today_str(),
        daily=daily_records,
        daily_summary=daily_summary,
        future=future,
        monthly=monthly_records,
        monthly_summary=monthly_summary,
    )


@reports_bp.route("/reports/daily.csv")
@login_required
def daily_csv():
    day = _parse_day(request.args.get("date"))
    if not day:
        flash("Invalid date for the daily export.", "error")
        return redirect(url_for("reports.page"))
    records, _summary, _future = _daily(day)
    rows = [
        [
            day,
            r["name"],
            r["employee_id"],
            r["department"],
            r["status"],
            r["check_in"],
            r["method"],
            "" if r["confidence"] is None else f"{r['confidence']:.1f}%",
            r["marked_by"],
        ]
        for r in records
    ]
    header = [
        "Date",
        "Name",
        "Employee ID",
        "Department",
        "Status",
        "Check-in",
        "Method",
        "Confidence",
        "Marked by",
    ]
    return _send_csv(f"attendance-daily-{day}.csv", header, rows)


@reports_bp.route("/reports/monthly.csv")
@login_required
def monthly_csv():
    month = _parse_month(request.args.get("month"))
    if not month:
        flash("Invalid month for the monthly export.", "error")
        return redirect(url_for("reports.page"))
    records, summary = _monthly(month)
    rows = [
        [
            month,
            r["name"],
            r["employee_id"],
            r["department"],
            summary["expected"],
            r["present"],
            r["late"],
            r["absent"],
            r["recorded"],
            r["manual"],
            f"{r['rate']}%",
        ]
        for r in records
    ]
    header = [
        "Month",
        "Name",
        "Employee ID",
        "Department",
        "Weekdays elapsed",
        "Present",
        "Late",
        "Absent",
        "Days recorded",
        "Manual days",
        "Attendance %",
    ]
    return _send_csv(f"attendance-monthly-{month}.csv", header, rows)
