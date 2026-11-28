from datetime import datetime
from decimal import Decimal, InvalidOperation
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error
from app.codes import PAYMENT_STATUS

bp = Blueprint("payments", __name__, url_prefix="/payments")


def clean_form():
    return {
        "payment_status_code": request.form.get("payment_status_code", "").strip(),
        "payment_date": request.form.get("payment_date", "").strip(),
        "payment_amount": request.form.get("payment_amount", "").strip(),
    }


def validate(data):
    errors = []
    if data["payment_status_code"] not in PAYMENT_STATUS:
        errors.append("Choose a valid payment status.")
    try:
        datetime.strptime(data["payment_date"], "%Y-%m-%d")
    except ValueError:
        errors.append("Payment date must be a valid date.")
    try:
        amount = Decimal(data["payment_amount"])
        if not amount.is_finite() or amount <= 0:
            errors.append("Payment amount must be greater than 0.")
        elif amount > Decimal("99999999.99"):
            errors.append("Payment amount is too large.")
        elif amount.as_tuple().exponent < -2:
            errors.append("Payment amount can have at most 2 decimal places.")
    except InvalidOperation:
        errors.append("Payment amount must be a number.")
    return errors


def form_page(p, mode):
    return render_template("payments/form.html", p=p, mode=mode, statuses=PAYMENT_STATUS)


@bp.route("/")
def list_payments():
    status = request.args.get("status", "").strip()
    sql = ("SELECT p.payment_id, p.payment_status_code, p.payment_date, p.payment_amount, "
           "(SELECT COUNT(*) FROM reservation_payment rp "
           " WHERE rp.payment_id = p.payment_id) AS reservations "
           "FROM payment p ")
    params = ()
    if status in PAYMENT_STATUS:
        sql += "WHERE p.payment_status_code = %s "
        params = (status,)
    sql += "ORDER BY p.payment_date DESC, p.payment_id DESC LIMIT 200"
    try:
        rows = fetch_all(sql, params)
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("payments/list.html", payments=rows,
                           status=status, statuses=PAYMENT_STATUS)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors = validate(data)
        if not errors:
            try:
                new_id, _ = execute(
                    "INSERT INTO payment (payment_status_code, payment_date, payment_amount) "
                    "VALUES (%s, %s, %s)",
                    (data["payment_status_code"], data["payment_date"], data["payment_amount"]))
                flash(f"Payment #{new_id} was created.", "success")
                return redirect(url_for("payments.list_payments"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "new")
    return form_page({}, "new")


@bp.route("/<int:pid>/edit", methods=["GET", "POST"])
def edit(pid):
    existing = fetch_one("SELECT * FROM payment WHERE payment_id = %s", (pid,))
    if existing is None:
        flash(f"Payment #{pid} was not found.", "error")
        return redirect(url_for("payments.list_payments"))
    if request.method == "POST":
        data = clean_form()
        errors = validate(data)
        if not errors:
            try:
                execute("UPDATE payment SET payment_status_code = %s, payment_date = %s, "
                        "payment_amount = %s WHERE payment_id = %s",
                        (data["payment_status_code"], data["payment_date"],
                         data["payment_amount"], pid))
                flash(f"Payment #{pid} was updated.", "success")
                return redirect(url_for("payments.list_payments"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "edit")
    return form_page(existing, "edit")


@bp.route("/<int:pid>/delete", methods=["POST"])
def delete(pid):
    row = fetch_one("SELECT COUNT(*) AS n FROM reservation_payment WHERE payment_id = %s", (pid,))
    if row and row["n"] > 0:
        flash(f"Payment #{pid} cannot be deleted because it is linked to {row['n']} "
              "reservation(s). Remove the link from the reservation first.", "error")
        return redirect(url_for("payments.list_payments"))
    try:
        _, changed = execute("DELETE FROM payment WHERE payment_id = %s", (pid,))
        if changed == 0:
            flash(f"Payment #{pid} was not found.", "error")
        else:
            flash(f"Payment #{pid} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("payments.list_payments"))