import re
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error

bp = Blueprint("passengers", __name__, url_prefix="/passengers")

FIELDS = ["first_name", "second_name", "last_name", "phone_number", "email_address",
          "address_line1", "address_line2", "city", "state_province_county",
          "country", "other_details"]
REQUIRED = ["first_name", "last_name", "phone_number", "email_address",
            "address_line1", "city", "state_province_county", "country"]
MAX_LEN = {"first_name": 50, "second_name": 50, "last_name": 50, "phone_number": 30,
           "email_address": 120, "address_line1": 120, "address_line2": 120,
           "city": 80, "state_province_county": 80, "country": 80, "other_details": 255}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_form():
    data = {}
    for f in FIELDS:
        value = request.form.get(f, "").strip()
        data[f] = value if value else None
    return data


def validate(data):
    errors = []
    for f in REQUIRED:
        if not data[f]:
            errors.append(f"{f.replace('_', ' ').title()} is required.")
    for f in FIELDS:
        if data[f] and len(data[f]) > MAX_LEN[f]:
            errors.append(f"{f.replace('_', ' ').title()} is too long (max {MAX_LEN[f]}).")
    if data["email_address"] and not EMAIL_RE.match(data["email_address"]):
        errors.append("Email address is not valid.")
    return errors


def form_page(p, mode):
    return render_template("passengers/form.html", p=p, mode=mode,
                           fields=FIELDS, required=REQUIRED, max_len=MAX_LEN)


@bp.route("/")
def list_passengers():
    q = request.args.get("q", "").strip()
    sql = ("SELECT passenger_id, first_name, last_name, email_address, "
           "phone_number, country FROM passenger ")
    params = ()
    if q:
        like = f"%{q}%"
        sql += ("WHERE first_name LIKE %s OR last_name LIKE %s OR email_address LIKE %s "
                "OR CONCAT(first_name, ' ', last_name) LIKE %s ")
        params = (like, like, like, like)
    sql += "ORDER BY last_name, first_name LIMIT 200"
    try:
        rows = fetch_all(sql, params)
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("passengers/list.html", passengers=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors = validate(data)
        if not errors:
            sql = (f"INSERT INTO passenger ({', '.join(FIELDS)}) "
                   f"VALUES ({', '.join(['%s'] * len(FIELDS))})")
            try:
                new_id, _ = execute(sql, tuple(data[f] for f in FIELDS))
                flash(f"Passenger #{new_id} was created.", "success")
                return redirect(url_for("passengers.list_passengers"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(
                    e, duplicate="That email address already belongs to another passenger."))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "new")
    return form_page({}, "new")


@bp.route("/<int:pid>/edit", methods=["GET", "POST"])
def edit(pid):
    existing = fetch_one("SELECT * FROM passenger WHERE passenger_id = %s", (pid,))
    if existing is None:
        flash(f"Passenger #{pid} was not found.", "error")
        return redirect(url_for("passengers.list_passengers"))
    if request.method == "POST":
        data = clean_form()
        errors = validate(data)
        if not errors:
            sets = ", ".join(f"{f} = %s" for f in FIELDS)
            try:
                execute(f"UPDATE passenger SET {sets} WHERE passenger_id = %s",
                        tuple(data[f] for f in FIELDS) + (pid,))
                flash(f"Passenger #{pid} was updated.", "success")
                return redirect(url_for("passengers.list_passengers"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(
                    e, duplicate="That email address already belongs to another passenger."))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "edit")
    return form_page(existing, "edit")


@bp.route("/<int:pid>/delete", methods=["POST"])
def delete(pid):
    try:
        _, changed = execute("DELETE FROM passenger WHERE passenger_id = %s", (pid,))
        if changed == 0:
            flash(f"Passenger #{pid} was not found.", "error")
        else:
            flash(f"Passenger #{pid} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(
            e, in_use=f"Passenger #{pid} cannot be deleted because they have reservations. "
                      "Remove or reassign those reservations first."), "error")
    return redirect(url_for("passengers.list_passengers"))