import re
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error

bp = Blueprint("airports", __name__, url_prefix="/airports")

CODE_RE = re.compile(r"^[A-Z]{3}$")
DUPLICATE_MSG = "An airport with that code or name already exists."


def clean_form():
    return {
        "airport_code": request.form.get("airport_code", "").strip().upper(),
        "airport_name": request.form.get("airport_name", "").strip(),
        "location": request.form.get("location", "").strip(),
        "other_details": request.form.get("other_details", "").strip() or None,
    }


def validate(data, check_code):
    errors = []
    if check_code and not CODE_RE.match(data["airport_code"]):
        errors.append("Airport code must be exactly 3 letters (for example PPS).")
    if not data["airport_name"]:
        errors.append("Airport name is required.")
    elif len(data["airport_name"]) > 120:
        errors.append("Airport name is too long (max 120 characters).")
    if not data["location"]:
        errors.append("Location is required.")
    elif len(data["location"]) > 120:
        errors.append("Location is too long (max 120 characters).")
    if data["other_details"] and len(data["other_details"]) > 255:
        errors.append("Other details is too long (max 255 characters).")
    return errors


@bp.route("/")
def list_airports():
    q = request.args.get("q", "").strip()
    like = f"%{q}%"
    sql = ("SELECT a.airport_code, a.airport_name, a.location, a.other_details, "
           "(SELECT COUNT(*) FROM flight_schedule s "
           " WHERE s.origin_airport_code = a.airport_code "
           "    OR s.destination_airport_code = a.airport_code) AS schedules "
           "FROM airport a "
           "WHERE a.airport_code LIKE %s OR a.airport_name LIKE %s OR a.location LIKE %s "
           "ORDER BY a.airport_code")
    try:
        rows = fetch_all(sql, (like, like, like))
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("airports/list.html", airports=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors = validate(data, check_code=True)
        if not errors:
            try:
                execute("INSERT INTO airport (airport_code, airport_name, location, other_details) "
                        "VALUES (%s, %s, %s, %s)",
                        (data["airport_code"], data["airport_name"],
                         data["location"], data["other_details"]))
                flash(f"Airport {data['airport_code']} was created.", "success")
                return redirect(url_for("airports.list_airports"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e, duplicate=DUPLICATE_MSG))
        for msg in errors:
            flash(msg, "error")
        return render_template("airports/form.html", a=data, mode="new")
    return render_template("airports/form.html", a={}, mode="new")


@bp.route("/<string:code>/edit", methods=["GET", "POST"])
def edit(code):
    existing = fetch_one("SELECT * FROM airport WHERE airport_code = %s", (code,))
    if existing is None:
        flash(f"Airport {code} was not found.", "error")
        return redirect(url_for("airports.list_airports"))
    if request.method == "POST":
        data = clean_form()
        data["airport_code"] = code
        errors = validate(data, check_code=False)
        if not errors:
            try:
                execute("UPDATE airport SET airport_name = %s, location = %s, other_details = %s "
                        "WHERE airport_code = %s",
                        (data["airport_name"], data["location"], data["other_details"], code))
                flash(f"Airport {code} was updated.", "success")
                return redirect(url_for("airports.list_airports"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e, duplicate=DUPLICATE_MSG))
        for msg in errors:
            flash(msg, "error")
        return render_template("airports/form.html", a=data, mode="edit")
    return render_template("airports/form.html", a=existing, mode="edit")


@bp.route("/<string:code>/delete", methods=["POST"])
def delete(code):
    used = fetch_one(
        "SELECT "
        "(SELECT COUNT(*) FROM flight_schedule "
        " WHERE origin_airport_code = %s OR destination_airport_code = %s) AS schedules, "
        "(SELECT COUNT(*) FROM flight_leg "
        " WHERE origin_airport_code = %s OR destination_airport_code = %s) AS legs",
        (code, code, code, code))
    if used and (used["schedules"] > 0 or used["legs"] > 0):
        flash(f"Airport {code} cannot be deleted. It is used by {used['schedules']} flight "
              f"schedule(s) and {used['legs']} flight leg(s). Remove or change those first.",
              "error")
        return redirect(url_for("airports.list_airports"))
    try:
        _, changed = execute("DELETE FROM airport WHERE airport_code = %s", (code,))
        if changed == 0:
            flash(f"Airport {code} was not found.", "error")
        else:
            flash(f"Airport {code} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("airports.list_airports"))