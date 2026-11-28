import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
    )


def fetch_all(sql, params=()):
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        conn.close()


def fetch_one(sql, params=()):
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def execute(sql, params=()):
    """Run one INSERT/UPDATE/DELETE and commit. Returns (new_id, rows_changed)."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        return cur.lastrowid, cur.rowcount
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def friendly_error(err, duplicate="That value already exists.",
                   in_use="This record is still in use elsewhere and cannot be removed."):
    """Turn a MySQL error into a message a normal user can understand."""
    code = getattr(err, "errno", None)
    if code == 1062:
        return duplicate
    if code == 1451:
        return in_use
    if code == 1452:
        return "A related record you selected does not exist."
    if code == 3819:
        return "A value breaks a database rule (check dates, amounts, or airports)."
    return "A database error occurred. Please try again."


def run_in_transaction(work):
    """Run several statements as ONE transaction.
    work(cur) does the statements. If anything fails, everything is rolled back."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        result = work(cur)
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()