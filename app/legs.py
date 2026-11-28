from datetime import datetime
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error

bp = Blueprint("legs", __name__, url_prefix="/legs")

DT_FORMAT = "%Y-%m-%dT%H:%M"


def airport_choices():
    return fetch_all("SELECT airport_code, airport_name FROM airport ORDER BY airport_code")


def schedule_choices():
    return fetch_all("SELECT flight_number, origin_airport_code, destination_airport_code "
                     "FROM flight_schedule ORDER BY flight_number")


def clean_form():
    names = ["flight_number", "origin_airport_code", "destination_airport_code",
             "actual_departure_utc", "actual_arrival_utc"]
    return {n: request.form.get(n, "").strip() for n in names}


def parse_optional(text, label, errors):
    if not text:
        return None
    try:
        return datetime.strptime(text, DT_FORMAT)
    except ValueError:
        errors.append(f"{label} must be a valid date and time.")
        return None


def validate(data):
    errors = []
    if data["flight_number"] not in {s["flight_number"] for s in schedule_choices()}:
        errors.append("Choose a valid flight schedule.")
    codes = {a["airport_code"] for a in airport_choices()}
    if data["origin_airport_code"] not in codes:
        errors.append("Choose a valid origin airport.")
    if data["destination_airport_code"] not in codes:
        errors.append("Choose a valid destination airport.")
    if (data["origin_airport_code"] and
            data["origin_airport_code"] == data["destination_airport_code"]):
        errors.append("Origin and destination must be different airports.")
    dep = parse_optional(data["actual_departure_utc"], "Actual departure", errors)
    arr = parse_optional(data["actual_arrival_utc"], "Actual arrival", errors)
    if dep and arr and arr <= dep:
        errors.append("Actual arrival must be after actual departure.")
    return errors, dep, arr


def to_form(row):
    row = dict(row)
    for k in ("actual_departure_utc", "actual_arrival_utc"):
        if row.get(k) and not isinstance(row[k], str):
            row[k] = row[k].strftime(DT_FORMAT)
    return row


def form_page(leg, mode):
    return render_template("legs/form.html", leg=leg, mode=mode,
                           airports=airport_choices(), schedules=schedule_choices())


@bp.route("/")
def list_legs():
    q = request.args.get("q", "").strip()
    like = f"%{q}%"
    sql = ("SELECT l.leg_id, l.flight_number, l.origin_airport_code, "
           "l.destination_airport_code, l.actual_departure_utc, l.actual_arrival_utc, "
           "(SELECT COUNT(*) FROM reservation_leg rl WHERE rl.leg_id = l.leg_id) AS reservations "
           "FROM flight_leg l "
           "WHERE CAST(l.leg_id AS CHAR) LIKE %s OR l.flight_number LIKE %s "
           "OR l.origin_airport_code LIKE %s OR l.destination_airport_code LIKE %s "
           "ORDER BY l.leg_id LIMIT 200")
    try:
        rows = fetch_all(sql, (like, like, like, like))
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("legs/list.html", legs=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors, dep, arr = validate(data)
        if not errors:
            try:
                new_id, _ = execute(
                    "INSERT INTO flight_leg (flight_number, origin_airport_code, "
                    "destination_airport_code, actual_departure_utc, actual_arrival_utc) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (data["flight_number"], data["origin_airport_code"],
                     data["destination_airport_code"], dep, arr))
                flash(f"Flight leg #{new_id} was created.", "success")
                return redirect(url_for("legs.list_legs"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "new")
    return form_page({}, "new")


@bp.route("/<int:lid>/edit", methods=["GET", "POST"])
def edit(lid):
    existing = fetch_one("SELECT * FROM flight_leg WHERE leg_id = %s", (lid,))
    if existing is None:
        flash(f"Flight leg #{lid} was not found.", "error")
        return redirect(url_for("legs.list_legs"))
    if request.method == "POST":
        data = clean_form()
        errors, dep, arr = validate(data)
        if not errors:
            try:
                execute("UPDATE flight_leg SET flight_number = %s, origin_airport_code = %s, "
                        "destination_airport_code = %s, actual_departure_utc = %s, "
                        "actual_arrival_utc = %s WHERE leg_id = %s",
                        (data["flight_number"], data["origin_airport_code"],
                         data["destination_airport_code"], dep, arr, lid))
                flash(f"Flight leg #{lid} was updated.", "success")
                return redirect(url_for("legs.list_legs"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "edit")
    return form_page(to_form(existing), "edit")


@bp.route("/<int:lid>/delete", methods=["POST"])
def delete(lid):
    row = fetch_one("SELECT COUNT(*) AS n FROM reservation_leg WHERE leg_id = %s", (lid,))
    if row and row["n"] > 0:
        flash(f"Flight leg #{lid} cannot be deleted because it is linked to {row['n']} "
              "reservation(s). Remove the link from the reservation first.", "error")
        return redirect(url_for("legs.list_legs"))
    try:
        _, changed = execute("DELETE FROM flight_leg WHERE leg_id = %s", (lid,))
        if changed == 0:
            flash(f"Flight leg #{lid} was not found.", "error")
        else:
            flash(f"Flight leg #{lid} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("legs.list_legs"))