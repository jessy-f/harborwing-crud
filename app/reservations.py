from datetime import datetime, timezone
from decimal import Decimal
import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, run_in_transaction, friendly_error
from app.codes import RESERVATION_STATUS, TICKET_TYPE, TRAVEL_CLASS, PAYMENT_STATUS
from app.payments import validate as validate_payment

bp = Blueprint("reservations", __name__, url_prefix="/reservations")


def passenger_choices():
    return fetch_all("SELECT passenger_id, first_name, last_name, email_address "
                     "FROM passenger ORDER BY last_name, first_name")


def agent_choices():
    return fetch_all("SELECT agent_id, agent_name FROM booking_agent ORDER BY agent_name")


def clean_form():
    names = ["passenger_id", "agent_id", "reservation_status_code",
             "ticket_type_code", "travel_class_code", "party_size"]
    return {n: request.form.get(n, "").strip() for n in names}


def validate(data):
    errors = []
    if data["passenger_id"] not in {str(p["passenger_id"]) for p in passenger_choices()}:
        errors.append("Choose a valid passenger.")
    if data["agent_id"] and data["agent_id"] not in {str(a["agent_id"]) for a in agent_choices()}:
        errors.append("Choose a valid booking agent, or leave it blank for a direct booking.")
    if data["reservation_status_code"] not in RESERVATION_STATUS:
        errors.append("Choose a valid reservation status.")
    if data["ticket_type_code"] not in TICKET_TYPE:
        errors.append("Choose a valid ticket type.")
    if data["travel_class_code"] not in TRAVEL_CLASS:
        errors.append("Choose a valid travel class.")
    party = None
    try:
        party = int(data["party_size"])
        if party < 1 or party > 500:
            errors.append("Party size must be between 1 and 500.")
    except ValueError:
        errors.append("Party size must be a whole number.")
    return errors, party


def form_page(r, mode):
    return render_template("reservations/form.html", r=r, mode=mode,
                           passengers=passenger_choices(), agents=agent_choices(),
                           statuses=RESERVATION_STATUS, tickets=TICKET_TYPE,
                           classes=TRAVEL_CLASS)


@bp.route("/")
def list_reservations():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    like = f"%{q}%"
    sql = ("SELECT r.reservation_id, CONCAT(p.first_name, ' ', p.last_name) AS passenger_name, "
           "COALESCE(a.agent_name, 'Direct booking') AS agent_name, "
           "r.reservation_status_code, r.ticket_type_code, r.travel_class_code, "
           "r.party_size, r.created_at_utc, "
           "(SELECT COUNT(*) FROM reservation_leg rl "
           " WHERE rl.reservation_id = r.reservation_id) AS legs, "
           "(SELECT COUNT(*) FROM reservation_payment rp "
           " WHERE rp.reservation_id = r.reservation_id) AS payments "
           "FROM reservation r "
           "JOIN passenger p ON p.passenger_id = r.passenger_id "
           "LEFT JOIN booking_agent a ON a.agent_id = r.agent_id "
           "WHERE (CAST(r.reservation_id AS CHAR) LIKE %s OR p.first_name LIKE %s "
           "OR p.last_name LIKE %s OR CONCAT(p.first_name, ' ', p.last_name) LIKE %s)")
    params = [like, like, like, like]
    if status in RESERVATION_STATUS:
        sql += " AND r.reservation_status_code = %s"
        params.append(status)
    sql += " ORDER BY r.reservation_id DESC LIMIT 200"
    try:
        rows = fetch_all(sql, tuple(params))
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("reservations/list.html", reservations=rows, q=q,
                           status=status, statuses=RESERVATION_STATUS)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors, party = validate(data)
        if not errors:
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
            try:
                new_id, _ = execute(
                    "INSERT INTO reservation (passenger_id, agent_id, reservation_status_code, "
                    "ticket_type_code, travel_class_code, created_at_utc, party_size) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (int(data["passenger_id"]), int(data["agent_id"]) if data["agent_id"] else None,
                     data["reservation_status_code"], data["ticket_type_code"],
                     data["travel_class_code"], now_utc, party))
                flash(f"Reservation #{new_id} was created. You can now view it.", "success")
                return redirect(url_for("reservations.detail", rid=new_id))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "new")
    return form_page({}, "new")


@bp.route("/<int:rid>")
def detail(rid):
    r = fetch_one(
        "SELECT r.*, p.first_name, p.second_name, p.last_name, p.email_address, "
        "p.phone_number, p.city, p.country, a.agent_name, a.other_details AS agent_details "
        "FROM reservation r JOIN passenger p ON p.passenger_id = r.passenger_id "
        "LEFT JOIN booking_agent a ON a.agent_id = r.agent_id "
        "WHERE r.reservation_id = %s", (rid,))
    if r is None:
        flash(f"Reservation #{rid} was not found.", "error")
        return redirect(url_for("reservations.list_reservations"))
    legs = fetch_all(
        "SELECT l.leg_id, l.flight_number, l.origin_airport_code, l.destination_airport_code, "
        "l.actual_departure_utc, l.actual_arrival_utc, s.scheduled_departure_utc "
        "FROM reservation_leg rl JOIN flight_leg l ON l.leg_id = rl.leg_id "
        "JOIN flight_schedule s ON s.flight_number = l.flight_number "
        "WHERE rl.reservation_id = %s ORDER BY s.scheduled_departure_utc, l.leg_id", (rid,))
    payments = fetch_all(
        "SELECT p.payment_id, p.payment_status_code, p.payment_date, p.payment_amount "
        "FROM reservation_payment rp JOIN payment p ON p.payment_id = rp.payment_id "
        "WHERE rp.reservation_id = %s ORDER BY p.payment_date, p.payment_id", (rid,))
    total_paid = sum((p["payment_amount"] for p in payments
                      if p["payment_status_code"] == "PAID"), Decimal("0"))
    available_legs = fetch_all(
        "SELECT l.leg_id, l.flight_number, l.origin_airport_code, l.destination_airport_code "
        "FROM flight_leg l WHERE l.leg_id NOT IN "
        "(SELECT leg_id FROM reservation_leg WHERE reservation_id = %s) "
        "ORDER BY l.leg_id", (rid,))
    available_payments = fetch_all(
        "SELECT p.payment_id, p.payment_status_code, p.payment_date, p.payment_amount "
        "FROM payment p WHERE p.payment_id NOT IN "
        "(SELECT payment_id FROM reservation_payment WHERE reservation_id = %s) "
        "ORDER BY p.payment_id", (rid,))
    return render_template("reservations/detail.html", r=r, legs=legs, payments=payments,
                           total_paid=total_paid, available_legs=available_legs,
                           available_payments=available_payments,
                           payment_statuses=PAYMENT_STATUS)


@bp.route("/<int:rid>/edit", methods=["GET", "POST"])
def edit(rid):
    existing = fetch_one("SELECT * FROM reservation WHERE reservation_id = %s", (rid,))
    if existing is None:
        flash(f"Reservation #{rid} was not found.", "error")
        return redirect(url_for("reservations.list_reservations"))
    if request.method == "POST":
        data = clean_form()
        errors, party = validate(data)
        if not errors:
            try:
                execute("UPDATE reservation SET passenger_id = %s, agent_id = %s, "
                        "reservation_status_code = %s, ticket_type_code = %s, "
                        "travel_class_code = %s, party_size = %s WHERE reservation_id = %s",
                        (int(data["passenger_id"]),
                         int(data["agent_id"]) if data["agent_id"] else None,
                         data["reservation_status_code"], data["ticket_type_code"],
                         data["travel_class_code"], party, rid))
                flash(f"Reservation #{rid} was updated.", "success")
                return redirect(url_for("reservations.detail", rid=rid))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return form_page(data, "edit")
    form_data = dict(existing)
    form_data["passenger_id"] = str(existing["passenger_id"])
    form_data["agent_id"] = str(existing["agent_id"]) if existing["agent_id"] else ""
    return form_page(form_data, "edit")


@bp.route("/<int:rid>/delete", methods=["POST"])
def delete(rid):
    used = fetch_one(
        "SELECT (SELECT COUNT(*) FROM reservation_leg WHERE reservation_id = %s) AS legs, "
        "(SELECT COUNT(*) FROM reservation_payment WHERE reservation_id = %s) AS payments",
        (rid, rid))
    if used and (used["legs"] > 0 or used["payments"] > 0):
        flash(f"Reservation #{rid} cannot be deleted. It still has {used['legs']} flight leg "
              f"link(s) and {used['payments']} payment link(s). Remove those links first.", "error")
        return redirect(url_for("reservations.list_reservations"))
    try:
        _, changed = execute("DELETE FROM reservation WHERE reservation_id = %s", (rid,))
        if changed == 0:
            flash(f"Reservation #{rid} was not found.", "error")
        else:
            flash(f"Reservation #{rid} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("reservations.list_reservations"))


# ---------------------------------------------------------------
# Link management: add / remove legs and payments on a reservation
# ---------------------------------------------------------------
def reservation_exists(rid):
    return fetch_one("SELECT 1 AS ok FROM reservation WHERE reservation_id = %s",
                     (rid,)) is not None


def back_to_detail(rid):
    return redirect(url_for("reservations.detail", rid=rid))


@bp.route("/<int:rid>/legs/add", methods=["POST"])
def add_leg(rid):
    if not reservation_exists(rid):
        flash(f"Reservation #{rid} was not found.", "error")
        return redirect(url_for("reservations.list_reservations"))
    raw = request.form.get("leg_id", "").strip()
    if not raw.isdigit():
        flash("Choose a flight leg to add.", "error")
        return back_to_detail(rid)
    leg_id = int(raw)
    if fetch_one("SELECT 1 AS ok FROM flight_leg WHERE leg_id = %s", (leg_id,)) is None:
        flash(f"Flight leg #{leg_id} does not exist.", "error")
        return back_to_detail(rid)
    if fetch_one("SELECT 1 AS ok FROM reservation_leg WHERE reservation_id = %s "
                 "AND leg_id = %s", (rid, leg_id)):
        flash(f"Flight leg #{leg_id} is already linked to this reservation.", "error")
        return back_to_detail(rid)
    try:
        execute("INSERT INTO reservation_leg (reservation_id, leg_id) VALUES (%s, %s)",
                (rid, leg_id))
        flash(f"Flight leg #{leg_id} was added to reservation #{rid}.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e, duplicate="That flight leg is already linked to this "
                                          "reservation."), "error")
    return back_to_detail(rid)


@bp.route("/<int:rid>/legs/<int:leg_id>/remove", methods=["POST"])
def remove_leg(rid, leg_id):
    try:
        _, changed = execute("DELETE FROM reservation_leg WHERE reservation_id = %s "
                             "AND leg_id = %s", (rid, leg_id))
        if changed == 0:
            flash("That flight leg is not linked to this reservation.", "error")
        else:
            flash(f"Flight leg #{leg_id} was unlinked from reservation #{rid}. "
                  "The flight leg itself was not deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return back_to_detail(rid)


@bp.route("/<int:rid>/payments/add", methods=["POST"])
def add_payment(rid):
    if not reservation_exists(rid):
        flash(f"Reservation #{rid} was not found.", "error")
        return redirect(url_for("reservations.list_reservations"))
    raw = request.form.get("payment_id", "").strip()
    if not raw.isdigit():
        flash("Choose a payment to link.", "error")
        return back_to_detail(rid)
    payment_id = int(raw)
    if fetch_one("SELECT 1 AS ok FROM payment WHERE payment_id = %s", (payment_id,)) is None:
        flash(f"Payment #{payment_id} does not exist.", "error")
        return back_to_detail(rid)
    if fetch_one("SELECT 1 AS ok FROM reservation_payment WHERE reservation_id = %s "
                 "AND payment_id = %s", (rid, payment_id)):
        flash(f"Payment #{payment_id} is already linked to this reservation.", "error")
        return back_to_detail(rid)
    try:
        execute("INSERT INTO reservation_payment (reservation_id, payment_id) VALUES (%s, %s)",
                (rid, payment_id))
        flash(f"Payment #{payment_id} was linked to reservation #{rid}.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e, duplicate="That payment is already linked to this "
                                          "reservation."), "error")
    return back_to_detail(rid)


@bp.route("/<int:rid>/payments/<int:payment_id>/remove", methods=["POST"])
def remove_payment(rid, payment_id):
    try:
        _, changed = execute("DELETE FROM reservation_payment WHERE reservation_id = %s "
                             "AND payment_id = %s", (rid, payment_id))
        if changed == 0:
            flash("That payment is not linked to this reservation.", "error")
        else:
            flash(f"Payment #{payment_id} was unlinked from reservation #{rid}. "
                  "The payment itself was not deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return back_to_detail(rid)


@bp.route("/<int:rid>/payments/create", methods=["POST"])
def create_and_link_payment(rid):
    if not reservation_exists(rid):
        flash(f"Reservation #{rid} was not found.", "error")
        return redirect(url_for("reservations.list_reservations"))
    data = {
        "payment_status_code": request.form.get("payment_status_code", "").strip(),
        "payment_date": request.form.get("payment_date", "").strip(),
        "payment_amount": request.form.get("payment_amount", "").strip(),
    }
    errors = validate_payment(data)
    if errors:
        for msg in errors:
            flash(msg, "error")
        return back_to_detail(rid)

    def work(cur):
        # Both statements run in ONE transaction: both succeed or neither is saved.
        cur.execute("INSERT INTO payment (payment_status_code, payment_date, payment_amount) "
                    "VALUES (%s, %s, %s)",
                    (data["payment_status_code"], data["payment_date"], data["payment_amount"]))
        new_id = cur.lastrowid
        cur.execute("INSERT INTO reservation_payment (reservation_id, payment_id) "
                    "VALUES (%s, %s)", (rid, new_id))
        return new_id

    try:
        new_id = run_in_transaction(work)
        flash(f"Payment #{new_id} was created and linked to reservation #{rid}.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e) + " Nothing was saved because the whole operation "
                                  "was rolled back.", "error")
    return back_to_detail(rid)