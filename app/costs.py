from datetime import datetime
from decimal import Decimal, InvalidOperation
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error
from app.codes import AIRCRAFT_TYPES

bp = Blueprint("costs", __name__, url_prefix="/costs")

DUPLICATE_MSG = "A cost record already exists for that flight, aircraft type, and start date."


def schedule_numbers():
    return [r["flight_number"] for r in
            fetch_all("SELECT flight_number FROM flight_schedule ORDER BY flight_number")]


def calendar_range():
    return fetch_one("SELECT MIN(calendar_date) AS lo, MAX(calendar_date) AS hi "
                     "FROM calendar_date")


def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def in_calendar(d):
    return fetch_one("SELECT 1 AS ok FROM calendar_date WHERE calendar_date = %s", (d,)) is not None


def validate(data, editing):
    errors = []
    if data["flight_number"] not in schedule_numbers():
        errors.append("Choose a valid flight number.")
    if data["aircraft_type_code"] not in AIRCRAFT_TYPES:
        errors.append("Choose a valid aircraft type.")

    vf = parse_date(data["valid_from"])
    vt = parse_date(data["valid_to"])
    if vf is None:
        errors.append("Valid from must be a valid date.")
    if vt is None:
        errors.append("Valid to must be a valid date.")

    amount = None
    try:
        amount = Decimal(data["cost_amount"])
        if not amount.is_finite() or amount < 0:
            errors.append("Cost amount must be 0 or more.")
        elif amount > Decimal("99999999.99"):
            errors.append("Cost amount is too large.")
        elif amount.as_tuple().exponent < -2:
            errors.append("Cost amount can have at most 2 decimal places.")
    except InvalidOperation:
        errors.append("Cost amount must be a number.")

    if vf and vt:
        if vt < vf:
            errors.append("Valid to cannot be before valid from.")
        for label, d in (("Valid from", vf), ("Valid to", vt)):
            if not in_calendar(d):
                errors.append(f"{label} date {d} is not in the calendar table.")
        if not errors:
            sql = ("SELECT valid_from, valid_to FROM flight_cost "
                   "WHERE flight_number = %s AND aircraft_type_code = %s "
                   "AND valid_from <= %s AND valid_to >= %s")
            params = [data["flight_number"], data["aircraft_type_code"], vt, vf]
            if editing:
                sql += " AND valid_from <> %s"
                params.append(vf)
            clash = fetch_one(sql, tuple(params))
            if clash:
                errors.append(f"These dates overlap an existing cost record "
                              f"({clash['valid_from']} to {clash['valid_to']}) for the same "
                              "flight and aircraft type.")
    return errors, vf, vt, amount


def form_page(c, mode):
    return render_template("costs/form.html", c=c, mode=mode, flights=schedule_numbers(),
                           aircraft=AIRCRAFT_TYPES, cal=calendar_range())


def clean_form():
    names = ["flight_number", "aircraft_type_code", "valid_from", "valid_to", "cost_amount"]
    return {n: request.form.get(n, "").strip() for n in names}


@bp.route("/")
def list_costs():
    q = request.args.get("q", "").strip()
    sql = ("SELECT flight_number, aircraft_type_code, valid_from, valid_to, cost_amount "
           "FROM flight_cost WHERE flight_number LIKE %s "
           "ORDER BY flight_number, aircraft_type_code, valid_from LIMIT 200")
    try:
        rows = fetch_all(sql, (f"%{q}%",))
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("costs/list.html", costs=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors, vf, vt, amount = validate(data, editing=False)
        if not errors:
            try:
                execute("INSERT INTO flight_cost (flight_number, aircraft_type_code, "
                        "valid_from, valid_to, cost_amount) VALUES (%s, %s, %s, %s, %s)",
                        (data["flight_number"], data["aircraft_type_code"], vf, vt, amount))
                flash("Flight cost was created.", "success")
                return redirect(url_for("costs.list_costs"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e, duplicate=DUPLICATE_MSG))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "new")
    return form_page({}, "new")


@bp.route("/<string:fn>/<string:ac>/<string:vf>/edit", methods=["GET", "POST"])
def edit(fn, ac, vf):
    existing = fetch_one("SELECT * FROM flight_cost WHERE flight_number = %s "
                         "AND aircraft_type_code = %s AND valid_from = %s", (fn, ac, vf))
    if existing is None:
        flash("That flight cost record was not found.", "error")
        return redirect(url_for("costs.list_costs"))
    if request.method == "POST":
        data = clean_form()
        data.update({"flight_number": fn, "aircraft_type_code": ac, "valid_from": vf})
        errors, vf_date, vt, amount = validate(data, editing=True)
        if not errors:
            try:
                execute("UPDATE flight_cost SET valid_to = %s, cost_amount = %s "
                        "WHERE flight_number = %s AND aircraft_type_code = %s "
                        "AND valid_from = %s", (vt, amount, fn, ac, vf_date))
                flash("Flight cost was updated.", "success")
                return redirect(url_for("costs.list_costs"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "edit")
    return form_page(existing, "edit")


@bp.route("/<string:fn>/<string:ac>/<string:vf>/delete", methods=["POST"])
def delete(fn, ac, vf):
    try:
        _, changed = execute("DELETE FROM flight_cost WHERE flight_number = %s "
                             "AND aircraft_type_code = %s AND valid_from = %s", (fn, ac, vf))
        if changed == 0:
            flash("That flight cost record was not found.", "error")
        else:
            flash("Flight cost was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("costs.list_costs"))