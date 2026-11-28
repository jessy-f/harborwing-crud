# HarborWing Air - CRUD Application

A web application that lets HarborWing Air employees work with the airline reservation database **without writing SQL**. It is built with Python, Flask, and MySQL, and it connects to the database created in the Midterm Drill.

This is **Project 2 (IT8 take-home drill 2)**. It uses the database from Project 1 and does not create a separate one.

---

## 1. Database dependency (Midterm Drill)

| Item | Value |
|---|---|
| Midterm repository | https://github.com/jessy-f/harborwing-air |
| Database name | `harborwing_air` |
| Database version used | Midterm commit `[FILL IN: run "git rev-parse --short HEAD" inside your harborwing-air folder and paste the result]` |
| MySQL version | 8.0.16 or newer (the schema uses `CHECK` constraints) |
| Schema changes made by this app | **None.** The app works with the midterm schema exactly as it is. |

Because there are no schema changes, the midterm `schema.sql` and Workbench diagram are unchanged and are not duplicated in this repository.

---

## 2. Features

| Page | Create | Read | Update | Delete | Search / filter |
|---|---|---|---|---|---|
| Passengers | Yes | Yes | Yes | Yes | Name or email |
| Booking agents | Yes | Yes | Yes | Yes | Agent name |
| Airports | Yes | Yes | Yes | Yes | Code, name, or location |
| Payments | Yes | Yes | Yes | Yes | Status filter |
| Flight schedules | Yes | Yes | Yes | Yes | Flight number or airport code |
| Flight legs | Yes | Yes | Yes | Yes | Leg ID, flight, or airport |
| Flight costs | Yes | Yes | Yes | Yes | Flight number |
| Reservations | Yes | Yes | Yes | Yes | Reservation ID, passenger name, status |

Also included:

- **Reservation detail page** showing the booking, passenger, agent, all linked flight legs, all linked payments, and the total paid.
- **Add and remove payment links** on a reservation, including **Create and link a new payment** as one transaction.
- **Add and remove flight-leg links** on a reservation.
- **Reference page** (view only) showing the calendar table and the reference codes. These are maintained by the midterm seed script, as allowed by the activity.

Removing a link never deletes the payment or the flight leg itself.

---

## 3. Requirements

- Python 3.10 or newer (developed on Python 3.14)
- MySQL Server 8.0.16 or newer, running locally
- MySQL Workbench (to run the midterm scripts)
- Git

---

## 4. Installation

```
git clone https://github.com/jessy-f/harborwing-crud.git
cd harborwing-crud
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

On macOS or Linux, activate the virtual environment with `source venv/bin/activate` instead.

The dependencies are Flask, mysql-connector-python, and python-dotenv (listed in `requirements.txt`).

---

## 5. Set up the database from the midterm drill

1. Clone the midterm repository: https://github.com/jessy-f/harborwing-air
2. Open `sql/schema.sql` in MySQL Workbench and run the whole file. **Warning:** this script drops and recreates the `harborwing_air` database, so it erases any existing data in it.
3. Run the midterm seed script from the repository's `seed` folder to fill the tables with the synthetic dataset:

   ```
   python seed/[FILL IN: your seed script file name]
   ```

   The seed script may need its own database settings. See the midterm README for details.
4. Check in Workbench that the 11 tables exist and contain rows.

All data is synthetic (generated with Faker). There is no real personal data in this project.

---

## 6. Configure database credentials

Credentials are kept outside the source code in a `.env` file, which is **not** committed to Git (it is listed in `.gitignore`).

1. Copy the example file:

   ```
   copy .env.example .env
   ```

   (On macOS or Linux: `cp .env.example .env`)

2. Open `.env` and fill in your own values:

   ```
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=your_mysql_user
   DB_PASSWORD=your_password_here
   DB_NAME=harborwing_air
   FLASK_SECRET_KEY=any-random-text
   ```

Never put a real password in `.env.example`, in the code, or in this README.

---

## 7. Start the application

```
python run.py
```

Then open http://127.0.0.1:5000 in your browser. Leave the terminal window open while you use the app, and press `Ctrl+C` in it to stop the app.

---

## 8. Performing CRUD operations

Use the navigation bar at the top.

- **Create:** open a page and click the **+ New ...** link. Fill in the form and click **Save**.
- **Read:** each page shows a table. Use the search box or dropdown to narrow it. On Reservations, click **View** to see everything about one reservation.
- **Update:** click **Edit** on a row, change the fields, and save. Primary keys (such as the airport code or flight number) cannot be changed, because other tables refer to them.
- **Delete:** click **Delete** on a row and confirm. If the record is still used elsewhere, the app refuses and explains why (see the delete policies below).
- **Link a payment or leg to a reservation:** open the reservation, then use the dropdowns under the Flight legs and Payments tables.
- **Remove a link:** click **Remove link** next to a leg or payment on the reservation page.

Success messages appear in green and error messages in red.

---

## 9. Project structure

```
harborwing-crud/
├── run.py                  # Creates the Flask app and registers every page
├── requirements.txt        # Python dependencies
├── .env.example            # Template for credentials (no secrets)
├── .gitignore              # Keeps .env and venv out of Git
├── README.md
├── docs/                   # Notes and extra documentation
└── app/
    ├── db.py               # Database connection and helper functions
    ├── codes.py            # Allowed values for the reference-code columns
    ├── passengers.py       # One file per page: routes, validation, and SQL
    ├── agents.py
    ├── airports.py
    ├── payments.py
    ├── schedules.py
    ├── legs.py
    ├── costs.py
    ├── reservations.py     # Reservations, detail page, and link management
    ├── reference.py        # View-only calendar and reference codes
    └── templates/          # HTML pages (base.html plus one folder per page)
```

---

## 10. How a user action becomes a database query

Every page follows the same path:

```
Browser form  ->  Flask route  ->  validation  ->  SQL with placeholders  ->  MySQL
```

1. The user clicks a button, and the browser sends a request to a **Flask route** (for example `POST /reservations/202/payments/create`).
2. The route reads the form values and **validates** them (valid status code, positive amount, valid date, and so on). If validation fails, the app shows error messages and nothing is sent to the database.
3. The route runs **SQL with placeholders (`%s`)**. The values travel separately from the SQL text, so user input is never pasted into a query.
4. The result goes back to the browser as a success or error message.

### Worked example: "Create and link a new payment"

The user fills in the status, date, and amount on a reservation page and clicks **Create and link**. The route in `app/reservations.py` handles it:

```python
@bp.route("/<int:rid>/payments/create", methods=["POST"])
def create_and_link_payment(rid):
    ...
    errors = validate_payment(data)          # 1. validate the input
    if errors:
        ...                                  #    show messages, stop here

    def work(cur):
        cur.execute("INSERT INTO payment (payment_status_code, payment_date, payment_amount) "
                    "VALUES (%s, %s, %s)", (...))          # 2. new payment row
        new_id = cur.lastrowid
        cur.execute("INSERT INTO reservation_payment (reservation_id, payment_id) "
                    "VALUES (%s, %s)", (rid, new_id))      # 3. link row
        return new_id

    new_id = run_in_transaction(work)        # 4. both statements in ONE transaction
```

`run_in_transaction` in `app/db.py` opens one connection, runs `work`, then commits. If anything fails, it **rolls back**, so a payment never exists without its link, and the other way around.

---

## 11. Transactions and foreign-key integrity

- **Transactions:** an operation that changes several related rows runs in one transaction through `run_in_transaction()` in `app/db.py`. "Create and link a new payment" (an insert into `payment` plus an insert into `reservation_payment`) is the main example. Single-statement changes go through `execute()`, which commits on success and rolls back on error.
- **Foreign keys:** the midterm schema uses `RESTRICT` on most relationships, so MySQL itself refuses to delete a record that other records point to. The app checks first and shows a clear message, and it also catches MySQL error 1451 (record in use) and 1452 (related record missing) as a safety net.
- **Duplicate links:** `reservation_payment` and `reservation_leg` use composite primary keys, so MySQL rejects duplicates. The app also checks before inserting and hides already-linked items from the dropdowns. Error 1062 is caught as a backup.
- **Missing records:** if an ID in a URL does not exist, the app shows "was not found" and returns to the list instead of crashing.

### Delete policies

| Record | Policy |
|---|---|
| Passenger | Blocked while the passenger has reservations. |
| Booking agent | Blocked while the agent has reservations. (The schema alone would turn those reservations into direct bookings, so the app blocks it to avoid silent changes.) |
| Airport | Blocked while any flight schedule or flight leg uses it. |
| Flight schedule | Blocked while any flight leg or flight cost refers to it. |
| Flight leg | Blocked while linked to any reservation. Unlink it first. |
| Payment | Blocked while linked to any reservation. Unlink it first. |
| Flight cost | Can be deleted freely (nothing refers to it). |
| Reservation | Blocked while it still has linked legs or payments. Remove those links first. |
| Reservation link (payment or leg) | Removes **only the link**. The payment or leg stays. |

### Other business rules enforced by the app

- A passenger email must be unique and valid.
- Airport codes are exactly 3 letters; origin and destination must be different airports (also for schedules and legs).
- Arrival must be after departure.
- A flight cost must use dates that exist in the calendar table, and the end date cannot be before the start date.
- **Overlap policy for flight costs:** the schema does not stop overlapping price periods, so the app rejects a cost whose dates overlap another cost for the same flight and aircraft type.
- Payment amounts must be greater than 0 with at most 2 decimal places.
- Status, ticket type, travel class, airline, and aircraft type must come from the allowed lists in `app/codes.py`.

---

## 12. Security

- **Parameterized queries only.** Every value reaches MySQL through `%s` placeholders. The only text joined into a query is a fixed list of column names written in the code, never user input.
- **Input validation** on every form, on the server side (browser checks are only a convenience).
- **Credentials in `.env`**, which is ignored by Git. Only `.env.example` (with no secrets) is committed.
- **Understandable messages:** database errors are translated into plain-language messages instead of showing raw errors.

---

## 13. Demonstration workflow

The explainer video follows this sequence:

1. Create a passenger (Passengers > + New passenger).
2. Create a reservation for that passenger (Reservations > + New reservation).
3. Add two flight legs on the reservation page.
4. Create and link a payment (transaction).
5. View the complete reservation.
6. Update a record (Edit reservation).
7. Remove a payment or leg link and show that the payment or leg still exists.
8. Delete an eligible record (a reservation with no links).
9. Attempt an invalid operation (for example, deleting a reservation or airport that is still in use) and show the error message.

---

## 14. Known limitations

- **No login system.** Anyone who can open the app can change data. It is meant for local use and demonstration.
- **Development server.** `run.py` starts Flask in debug mode, which is not suitable for production. Use a production server and turn debug off before any real deployment.
- **Flight number identifies a schedule.** This is a simplification inherited from the midterm schema. A real system would also store the operating date.
- **Leg airports are not forced to match the schedule's airports.** The schema does not require it, so the app does not either.
- **Reference codes are listed in `app/codes.py`.** They must match the codes used by the seed data. If the midterm seed data changes, update that file.
- **Lists show at most 200 rows** (the calendar shows up to 500) and have no page navigation. Use the search boxes to find records.
- **All times are in UTC**, matching the schema.
- **Calendar and reference records are view only.** They are maintained through the midterm seed script.

---

## 15. Troubleshooting

| Problem | Likely fix |
|---|---|
| `Access denied for user` | Check `DB_USER` and `DB_PASSWORD` in `.env`. |
| `Unknown database` | `DB_NAME` must match the schema name exactly (`harborwing_air`). |
| `Can't connect to MySQL server` | Start the MySQL service. |
| `ModuleNotFoundError` | Activate the virtual environment and run `pip install -r requirements.txt`. |
| The browser says the site can't be reached | The app is not running. Start it again with `python run.py`. |
