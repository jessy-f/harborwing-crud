import re
from datetime import datetime
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error
from app.codes import AIRLINES, AIRCRAFT_TYPES

bp = Blueprint("schedules", __name__, url_prefix="/schedules")

FLIGHT_RE = re.compile(r"^[A-Z0-9]{2,10}$")
DT_FORMAT = "%Y-%m-%dT%H:%M"
DUPLICATE_MSG = "A flight schedule with that flight number already exists."


def airport_choices():
    return fetch_all("SELECT airport_code, airport_name FROM airport ORDER BY airport_code")


def clean_form():
    names = ["flight_number", "airline_code", "aircraft_type_code", "origin_airport_code",
             "destination_airport_code", "scheduled_departure_utc", "scheduled_arrival_utc"]
    data = {n: request.form.get(n, "").strip() for n in names}
    data["flight_number"] = data["flight_number"].upper()
    return data


def validate(data, check_number):
    errors = []
    if check_number and not FLIGHT_RE.match(data["flight_number"]):
        errors.append("Flight number must be 2 to 10 letters or digits (for example HP101).")
    if data["airline_code"] not in AIRLINES:
        errors.append("Choose a valid airline.")
    if data["aircraft_type_code"] not in AIRCRAFT_TYPES:
        errors.append("Choose a valid aircraft type.")
    codes = {a["airport_code"] for a in airport_choices()}
    if data["origin_airport_code"] not in codes:
        errors.append("Choose a valid origin airport.")
    if data["destination_airport_code"] not in codes:
        errors.append("Choose a valid destination airport.")
    if (data["origin_airport_code"] and
            data["origin_airport_code"] == data["destination_airport_code"]):
        errors.append("Origin and destination must be different airports.")
    dep = arr = None
    try:
        dep = datetime.strptime(data["scheduled_departure_utc"], DT_FORMAT)
    except ValueError:
        errors.append("Departure must be a valid date and time.")
    try:
        arr = datetime.strptime(data["scheduled_arrival_utc"], DT_FORMAT)
    except ValueError:
        errors.append("Arrival must be a valid date and time.")
    if dep and arr and arr <= dep:
        errors.append("Arrival must be after departure.")
    return errors, dep, arr


def to_form(row):
    row = dict(row)
    for k in ("scheduled_departure_utc", "scheduled_arrival_utc"):
        if row.get(k) and not isinstance(row[k], str):
            row[k] = row[k].strftime(DT_FORMAT)
    return row


def form_page(s, mode):
    return render_template("schedules/form.html", s=s, mode=mode, airports=airport_choices(),
                           airlines=AIRLINES, aircraft=AIRCRAFT_TYPES)


@bp.route("/")
def list_schedules():
    q = request.args.get("q", "").strip()
    like = f"%{q}%"
    sql = ("SELECT s.flight_number, s.airline_code, s.aircraft_type_code, "
           "s.origin_airport_code, s.destination_airport_code, "
           "s.scheduled_departure_utc, s.scheduled_arrival_utc, "
           "(SELECT COUNT(*) FROM flight_leg l WHERE l.flight_number = s.flight_number) AS legs, "
           "(SELECT COUNT(*) FROM flight_cost c WHERE c.flight_number = s.flight_number) AS costs "
           "FROM flight_schedule s "
           "WHERE s.flight_number LIKE %s OR s.origin_airport_code LIKE %s "
           "OR s.destination_airport_code LIKE %s "
           "ORDER BY s.scheduled_departure_utc LIMIT 200")
    try:
        rows = fetch_all(sql, (like, like, like))
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("schedules/list.html", schedules=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors, dep, arr = validate(data, check_number=True)
        if not errors:
            try:
                execute("INSERT INTO flight_schedule (flight_number, airline_code, "
                        "aircraft_type_code, origin_airport_code, destination_airport_code, "
                        "scheduled_departure_utc, scheduled_arrival_utc) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (data["flight_number"], data["airline_code"], data["aircraft_type_code"],
                         data["origin_airport_code"], data["destination_airport_code"], dep, arr))
                flash(f"Flight schedule {data['flight_number']} was created.", "success")
                return redirect(url_for("schedules.list_schedules"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e, duplicate=DUPLICATE_MSG))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "new")
    return form_page({}, "new")


@bp.route("/<string:fn>/edit", methods=["GET", "POST"])
def edit(fn):
    existing = fetch_one("SELECT * FROM flight_schedule WHERE flight_number = %s", (fn,))
    if existing is None:
        flash(f"Flight schedule {fn} was not found.", "error")
        return redirect(url_for("schedules.list_schedules"))
    if request.method == "POST":
        data = clean_form()
        data["flight_number"] = fn
        errors, dep, arr = validate(data, check_number=False)
        if not errors:
            try:
                execute("UPDATE flight_schedule SET airline_code = %s, aircraft_type_code = %s, "
                        "origin_airport_code = %s, destination_airport_code = %s, "
                        "scheduled_departure_utc = %s, scheduled_arrival_utc = %s "
                        "WHERE flight_number = %s",
                        (data["airline_code"], data["aircraft_type_code"],
                         data["origin_airport_code"], data["destination_airport_code"],
                         dep, arr, fn))
                flash(f"Flight schedule {fn} was updated.", "success")
                return redirect(url_for("schedules.list_schedules"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "edit")
    return form_page(to_form(existing), "edit")


@bp.route("/<string:fn>/delete", methods=["POST"])
def delete(fn):
    used = fetch_one(
        "SELECT (SELECT COUNT(*) FROM flight_leg WHERE flight_number = %s) AS legs, "
        "(SELECT COUNT(*) FROM flight_cost WHERE flight_number = %s) AS costs", (fn, fn))
    if used and (used["legs"] > 0 or used["costs"] > 0):
        flash(f"Flight schedule {fn} cannot be deleted. It is used by {used['legs']} flight "
              f"leg(s) and {used['costs']} flight cost record(s). Remove those first.", "error")
        return redirect(url_for("schedules.list_schedules"))
    try:
        _, changed = execute("DELETE FROM flight_schedule WHERE flight_number = %s", (fn,))
        if changed == 0:
            flash(f"Flight schedule {fn} was not found.", "error")
        else:
            flash(f"Flight schedule {fn} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("schedules.list_schedules"))