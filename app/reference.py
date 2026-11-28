from datetime import datetime, timedelta
import mysql.connector
from flask import Blueprint, render_template, request, flash
from app.db import fetch_all, fetch_one, friendly_error
from app import codes

bp = Blueprint("reference", __name__, url_prefix="/reference")


@bp.route("/")
def index():
    month = request.args.get("month", "").strip()
    business_only = request.args.get("business") == "1"

    sql = "SELECT calendar_date, day_of_month, is_business_day FROM calendar_date WHERE 1 = 1"
    params = []

    if month:
        try:
            start = datetime.strptime(month + "-01", "%Y-%m-%d").date()
            end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
            sql += " AND calendar_date >= %s AND calendar_date < %s"
            params += [start, end]
        except ValueError:
            flash("Month must look like 2026-03.", "error")
            month = ""
    if business_only:
        sql += " AND is_business_day = 1"
    sql += " ORDER BY calendar_date LIMIT 500"

    try:
        days = fetch_all(sql, tuple(params))
        total = fetch_one("SELECT COUNT(*) AS n FROM calendar_date")["n"]
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        days, total = [], 0

    reference_codes = [
        ("Payment status", codes.PAYMENT_STATUS),
        ("Reservation status", codes.RESERVATION_STATUS),
        ("Ticket type", codes.TICKET_TYPE),
        ("Travel class", codes.TRAVEL_CLASS),
        ("Airline", codes.AIRLINES),
        ("Aircraft type", codes.AIRCRAFT_TYPES),
    ]
    return render_template("reference/index.html", days=days, total=total, month=month,
                           business_only=business_only, reference_codes=reference_codes)