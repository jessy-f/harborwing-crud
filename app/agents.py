import mysql.connector
from flask import Blueprint, render_template, request, redirect, url_for, flash
from app.db import fetch_all, fetch_one, execute, friendly_error

bp = Blueprint("agents", __name__, url_prefix="/agents")


def clean_form():
    name = request.form.get("agent_name", "").strip()
    details = request.form.get("other_details", "").strip()
    return {"agent_name": name, "other_details": details or None}


def validate(data):
    errors = []
    if not data["agent_name"]:
        errors.append("Agent name is required.")
    elif len(data["agent_name"]) > 100:
        errors.append("Agent name is too long (max 100 characters).")
    if data["other_details"] and len(data["other_details"]) > 255:
        errors.append("Other details is too long (max 255 characters).")
    return errors


@bp.route("/")
def list_agents():
    q = request.args.get("q", "").strip()
    sql = ("SELECT a.agent_id, a.agent_name, a.other_details, "
           "COUNT(r.reservation_id) AS reservations "
           "FROM booking_agent a "
           "LEFT JOIN reservation r ON r.agent_id = a.agent_id "
           "WHERE a.agent_name LIKE %s "
           "GROUP BY a.agent_id, a.agent_name, a.other_details "
           "ORDER BY a.agent_name")
    try:
        rows = fetch_all(sql, (f"%{q}%",))
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
        rows = []
    return render_template("agents/list.html", agents=rows, q=q)


@bp.route("/new", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        data = clean_form()
        errors = validate(data)
        if not errors:
            try:
                new_id, _ = execute(
                    "INSERT INTO booking_agent (agent_name, other_details) VALUES (%s, %s)",
                    (data["agent_name"], data["other_details"]))
                flash(f"Agent #{new_id} was created.", "success")
                return redirect(url_for("agents.list_agents"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return render_template("agents/form.html", a=data, mode="new")
    return render_template("agents/form.html", a={}, mode="new")


@bp.route("/<int:aid>/edit", methods=["GET", "POST"])
def edit(aid):
    existing = fetch_one("SELECT * FROM booking_agent WHERE agent_id = %s", (aid,))
    if existing is None:
        flash(f"Agent #{aid} was not found.", "error")
        return redirect(url_for("agents.list_agents"))
    if request.method == "POST":
        data = clean_form()
        errors = validate(data)
        if not errors:
            try:
                execute("UPDATE booking_agent SET agent_name = %s, other_details = %s "
                        "WHERE agent_id = %s",
                        (data["agent_name"], data["other_details"], aid))
                flash(f"Agent #{aid} was updated.", "success")
                return redirect(url_for("agents.list_agents"))
            except mysql.connector.Error as e:
                errors.append(friendly_error(e))
        for msg in errors:
            flash(msg, "error")
        return render_template("agents/form.html", a=data, mode="edit")
    return render_template("agents/form.html", a=existing, mode="edit")


@bp.route("/<int:aid>/delete", methods=["POST"])
def delete(aid):
    row = fetch_one("SELECT COUNT(*) AS n FROM reservation WHERE agent_id = %s", (aid,))
    if row and row["n"] > 0:
        flash(f"Agent #{aid} cannot be deleted because they have {row['n']} reservation(s). "
              "Reassign those reservations first.", "error")
        return redirect(url_for("agents.list_agents"))
    try:
        _, changed = execute("DELETE FROM booking_agent WHERE agent_id = %s", (aid,))
        if changed == 0:
            flash(f"Agent #{aid} was not found.", "error")
        else:
            flash(f"Agent #{aid} was deleted.", "success")
    except mysql.connector.Error as e:
        flash(friendly_error(e), "error")
    return redirect(url_for("agents.list_agents"))