import json
import os
from datetime import date, datetime
from functools import wraps

from flask import Flask, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
DATA_FILE = "data.json"
USERS_FILE = "users.json"


def load_users():
    if not os.path.exists(USERS_FILE):
        return {"users": []}
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_users(data):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


def load_data():
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            all_data = json.load(f)
            if not isinstance(all_data, list):
                return []
            user_id = session.get("user_id")
            return [r for r in all_data if r.get("user_id") == user_id]
    except Exception:
        return []


def save_data(new_record):
    if not os.path.exists(DATA_FILE):
        all_data = []
    else:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            all_data = json.load(f)
    all_data.append(new_record)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)


def update_data(records):
    if not os.path.exists(DATA_FILE):
        all_data = []
    else:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            all_data = json.load(f)
    user_id = session.get("user_id")
    all_data = [r for r in all_data if r.get("user_id") != user_id]
    all_data.extend(records)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)


@app.route("/")
def index():
    return redirect(url_for("login"))


@app.route("/home")
@login_required
def home():
    records = load_data()
    selected_month = request.args.get("m", "").strip()

    def month_key(r):
        d = (r or {}).get("date", "")
        return d[:7] if len(d) >= 7 else ""

    all_months = sorted({month_key(r) for r in records if month_key(r)}, reverse=True)
    if not selected_month:
        selected_month = all_months[0] if all_months else date.today().isoformat()[:7]

    def is_in_month(r, ym):
        d = r.get("date", "")
        return len(d) >= 7 and d[:7] == ym

    month_records = [r for r in records if is_in_month(r, selected_month)]
    items = [
        {"idx": i, "rec": r}
        for i, r in enumerate(records)
        if is_in_month(r, selected_month)
    ]
    items.sort(
        key=lambda x: (x["rec"].get("date", ""), x["rec"].get("time", "")), reverse=True
    )

    income_sum = sum(
        r.get("amount", 0) for r in month_records if r.get("type") == "収入"
    )
    expense_sum = sum(
        r.get("amount", 0) for r in month_records if r.get("type") == "支出"
    )
    balance = income_sum - expense_sum

    all_income = sum(r.get("amount", 0) for r in records if r.get("type") == "収入")
    all_expense = sum(r.get("amount", 0) for r in records if r.get("type") == "支出")
    all_balance = all_income - all_expense

    return render_template(
        "records.html",
        items=items,
        months=all_months,
        selected_month=selected_month,
        total_income=income_sum,
        total_expense=expense_sum,
        balance=balance,
        all_balance=all_balance,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        users = load_users()
        if any(u["username"] == username for u in users["users"]):
            return "このユーザー名は既に使われています"
        new_id = max([u["id"] for u in users["users"]] + [0]) + 1
        hashed_pw = generate_password_hash(password)
        users["users"].append(
            {"id": new_id, "username": username, "password": hashed_pw}
        )
        save_users(users)
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        users = load_users()["users"]
        for u in users:
            if u["username"] == username and check_password_hash(
                u["password"], password
            ):
                session["user_id"] = u["id"]
                return redirect(url_for("home"))
        return "ログイン失敗"
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect(url_for("login"))


@app.route("/records")
def records_redirect():
    return redirect(url_for("home"))


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    if request.method == "POST":
        form_date = request.form.get("date", "").strip()
        form_time = request.form.get("time", "").strip()
        now = datetime.now()
        record_date = form_date if form_date else now.date().isoformat()
        record_time = form_time if form_time else now.strftime("%H:%M")
        new_record = {
            "user_id": session["user_id"],
            "type": request.form["type"],
            "amount": int(request.form["amount"]),
            "detail": request.form.get("detail", ""),
            "date": record_date,
            "time": record_time,
        }
        save_data(new_record)
        return redirect(url_for("home", m=record_date[:7]))
    return render_template("add.html")


@app.route("/edit/<int:index>", methods=["GET", "POST"])
@login_required
def edit_record(index):
    records = load_data()
    if not (0 <= index < len(records)):
        return "データが見つかりません", 404
    if request.method == "POST":
        records[index]["type"] = request.form["type"]
        records[index]["amount"] = int(request.form["amount"])
        records[index]["detail"] = request.form.get("detail", "")
        records[index]["date"] = request.form["date"]
        records[index]["time"] = request.form["time"]
        update_data(records)
        return redirect(url_for("home", m=records[index]["date"][:7]))
    return render_template("edit.html", record=records[index], index=index)


@app.route("/delete/<int:index>", methods=["POST"])
@login_required
def delete_record(index):
    records = load_data()
    month_after = None
    if 0 <= index < len(records):
        month_after = (
            records[index].get("date", "")[:7] if records[index].get("date") else None
        )
        records.pop(index)
        update_data(records)
    return redirect(url_for("home", m=month_after) if month_after else url_for("home"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5012, debug=False)
