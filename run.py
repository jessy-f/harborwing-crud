import os
from dotenv import load_dotenv
from flask import Flask, redirect, url_for
from app import passengers, agents, airports, payments, schedules, legs, costs, reservations, reference

load_dotenv()

app = Flask(__name__, template_folder="app/templates", static_folder="app/static")
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-only")
app.register_blueprint(passengers.bp)
app.register_blueprint(agents.bp)
app.register_blueprint(airports.bp)
app.register_blueprint(payments.bp)
app.register_blueprint(schedules.bp)
app.register_blueprint(legs.bp)
app.register_blueprint(costs.bp)
app.register_blueprint(reservations.bp)
app.register_blueprint(reference.bp)


@app.route("/")
def index():
    return redirect(url_for("passengers.list_passengers"))


if __name__ == "__main__":
    app.run(debug=True)