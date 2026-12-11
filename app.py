from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash
from pymongo import MongoClient
from bson.objectid import ObjectId
import requests
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import os
import secrets
import hashlib
import smtplib
from email.message import EmailMessage
app = Flask(__name__)
from google import genai

app.secret_key = os.environ.get("SECRET_KEY")

# MongoDB connection

from dotenv import load_dotenv
import os

load_dotenv(override=True)

MONGO_URI = os.getenv("MONGO_URI")

client = MongoClient(MONGO_URI)
db = client["expense_tracker"]

expenses_collection = db["expenses"]
budgets_collection = db["budgets"]
savings_collection = db["savings_goals"]
users_collection = db["users"]
password_resets_collection = db["password_resets"]
# Send OTP email using Brevo
def send_otp_email(receiver_email, otp):

    smtp_server = os.getenv("BREVO_SMTP_SERVER")
    smtp_port = int(os.getenv("BREVO_SMTP_PORT", 587))
    smtp_login = os.getenv("BREVO_SMTP_LOGIN")
    smtp_key = os.getenv("BREVO_SMTP_KEY")
    sender_email = os.getenv("BREVO_SENDER_EMAIL")

    message = EmailMessage()

    message["Subject"] = "Finwise - Password Reset OTP"
    message["From"] = f"Finwise <{sender_email}>"
    message["To"] = receiver_email

    message.set_content(f"""
Hello,

You requested to reset your Finwise password.

Your OTP is: {otp}

This OTP is valid for 5 minutes.

If you did not request this, please ignore this email.

Thank you,
Finwise Team
""")

    with smtplib.SMTP(smtp_server, smtp_port) as server:
        server.starttls()
        server.login(smtp_login, smtp_key)
        server.send_message(message)


# Login required decorator
def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper

# User Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not full_name or not email or not password:
            flash("Please fill in all fields.", "error")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("register"))

        if len(password) < 6:
            flash("Password must contain at least 6 characters.", "error")
            return redirect(url_for("register"))

        if users_collection.find_one({"email": email}):
            flash("Email already registered. Please login.", "error")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        result = users_collection.insert_one({
            "full_name": full_name,
            "email": email,
            "password": hashed_password,
            "created_at": datetime.now()
        })

        new_user_id = str(result.inserted_id)

        # Assign existing records to the first registered user
        expenses_collection.update_many(
            {"user_id": {"$exists": False}},
            {"$set": {"user_id": new_user_id}}
        )

        budgets_collection.update_many(
            {"user_id": {"$exists": False}},
            {"$set": {"user_id": new_user_id}}
        )

        savings_collection.update_many(
            {"user_id": {"$exists": False}},
            {"$set": {"user_id": new_user_id}}
        )

        flash("Registration successful. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


# User Login

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = users_collection.find_one({"email": email})

        if not user:
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        if not check_password_hash(user["password"], password):
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        session["user_id"] = str(user["_id"])
        flash("Login successful.", "success")
        return redirect(url_for("index"))

    return render_template("login.html")

@app.route("/")
@login_required
def index():
    current_user_id = session["user_id"]

    # Get only the logged-in user's expenses
    expenses = list(
        expenses_collection.find({
            "user_id": current_user_id
        }).sort("_id", -1)
    )

    total = sum(
        float(expense.get("amount", 0))
        for expense in expenses
    )

    monthly_totals = {}
    category_totals = {}

    current_month = datetime.now().strftime("%Y-%m")
    monthly_spent = 0

    for expense in expenses:
        amount = float(expense.get("amount", 0))
        category = expense.get("category", "Other")

        category_totals[category] = (
            category_totals.get(category, 0) + amount
        )

        expense_date = str(expense.get("date", ""))

        if len(expense_date) >= 7:
            month = expense_date[:7]

            monthly_totals[month] = (
                monthly_totals.get(month, 0) + amount
            )

            if month == current_month:
                monthly_spent += amount

    # Monthly graph data
    sorted_months = sorted(monthly_totals.keys())

    monthly_labels = []
    monthly_amounts = []

    for month in sorted_months:
        month_name = datetime.strptime(
            month, "%Y-%m"
        ).strftime("%b %Y")

        monthly_labels.append(month_name)
        monthly_amounts.append(
            round(monthly_totals[month], 2)
        )

    # Category graph data
    category_labels = list(category_totals.keys())

    category_amounts = [
        round(amount, 2)
        for amount in category_totals.values()
    ]

    # Get only this user's monthly budget
    budget = budgets_collection.find_one({
        "month": current_month,
        "user_id": current_user_id
    })

    monthly_budget = (
        float(budget.get("amount", 0))
        if budget else 0
    )

    remaining_budget = monthly_budget - monthly_spent

    budget_percentage = 0

    if monthly_budget > 0:
        budget_percentage = min(
            (monthly_spent / monthly_budget) * 100,
            100
        )

    return render_template(
        "index.html",
        expenses=expenses,
        total=total,
        monthly_labels=monthly_labels,
        monthly_amounts=monthly_amounts,
        category_labels=category_labels,
        category_amounts=category_amounts,
        monthly_spent=monthly_spent,
        monthly_budget=monthly_budget,
        remaining_budget=remaining_budget,
        budget_percentage=budget_percentage
    )



# Set Monthly Budget
@app.route("/set-budget", methods=["POST"])
@login_required
def set_budget():
    try:
        current_user_id = session["user_id"]

        amount = float(request.form["budget_amount"])
        month = datetime.now().strftime("%Y-%m")

        if amount <= 0:
            return "Budget must be greater than zero.", 400

        budgets_collection.update_one(
            {
                "month": month,
                "user_id": current_user_id
            },
            {
                "$set": {
                    "month": month,
                    "amount": amount,
                    "user_id": current_user_id
                }
            },
            upsert=True
        )

        return redirect(url_for("budget_page"))

    except ValueError:
        return "Please enter a valid budget amount.", 400


# Monthly Budget Page
@app.route("/budget")
@login_required
def budget_page():
    current_user_id = session["user_id"]

    current_month = datetime.now().strftime("%Y-%m")

    expenses = list(
        expenses_collection.find({
            "user_id": current_user_id
        })
    )

    monthly_spent = 0

    for expense in expenses:
        expense_date = str(expense.get("date", ""))

        if expense_date[:7] == current_month:
            monthly_spent += float(expense.get("amount", 0))

    budget = budgets_collection.find_one({
        "month": current_month,
        "user_id": current_user_id
    })

    monthly_budget = (
        float(budget.get("amount", 0))
        if budget else 0
    )

    remaining_budget = monthly_budget - monthly_spent

    budget_percentage = 0

    if monthly_budget > 0:
        budget_percentage = min(
            (monthly_spent / monthly_budget) * 100,
            100
        )

    return render_template(
        "budget.html",
        monthly_budget=monthly_budget,
        monthly_spent=monthly_spent,
        remaining_budget=remaining_budget,
        budget_percentage=budget_percentage
    )


# Monthly Expenses Page
@app.route("/monthly-expenses")
@login_required
def monthly_expenses():
    current_user_id = session["user_id"]

    current_month = datetime.now().strftime("%Y-%m")

    monthly_expenses = list(
        expenses_collection.find({
            "user_id": current_user_id,
            "date": {"$regex": f"^{current_month}"}
        }).sort("date", -1)
    )

    monthly_total = sum(
        float(expense.get("amount", 0))
        for expense in monthly_expenses
    )

    expense_count = len(monthly_expenses)

    return render_template(
        "monthly_expenses.html",
        monthly_expenses=monthly_expenses,
        monthly_total=monthly_total,
        expense_count=expense_count
    )


# Category Analysis Page
@app.route("/category-analysis")
@login_required
def category_analysis():
    current_user_id = session["user_id"]

    expenses = list(
        expenses_collection.find({
            "user_id": current_user_id
        })
    )

    category_totals = {}

    for expense in expenses:
        category = expense.get("category", "Other")
        amount = float(expense.get("amount", 0))

        category_totals[category] = (
            category_totals.get(category, 0) + amount
        )

    total_spent = sum(category_totals.values())

    category_data = []

    for category, amount in category_totals.items():
        percentage = (
            (amount / total_spent) * 100
            if total_spent > 0 else 0
        )

        category_data.append({
            "name": category,
            "amount": amount,
            "percentage": round(percentage, 1)
        })

    category_data.sort(
        key=lambda item: item["amount"],
        reverse=True
    )

    highest_category = (
        category_data[0]["name"] if category_data else "None"
    )

    return render_template(
        "category_analysis.html",
        category_data=category_data,
        total_spent=total_spent,
        highest_category=highest_category
    )


# Recent Transactions Page
@app.route("/transactions")
@login_required
def transactions():
    current_user_id = session["user_id"]

    all_expenses = list(
        expenses_collection.find({
            "user_id": current_user_id
        }).sort("date", -1)
    )

    total_transactions = len(all_expenses)

    total_spent = sum(
        float(expense.get("amount", 0))
        for expense in all_expenses
    )

    categories = sorted({
        expense.get("category", "Other")
        for expense in all_expenses
    })

    return render_template(
        "transactions.html",
        all_expenses=all_expenses,
        total_transactions=total_transactions,
        total_spent=total_spent,
        categories=categories
    )


# Reports Page
@app.route("/reports")
@login_required
def reports():
    current_user_id = session["user_id"]

    all_expenses = list(
        expenses_collection.find({
            "user_id": current_user_id
        })
    )

    current_year = datetime.now().year

    # Get all years that have expense records
    available_years = sorted({
        str(expense.get("date", ""))[:4]
        for expense in all_expenses
        if len(str(expense.get("date", ""))) >= 7
        and str(expense.get("date", ""))[:4].isdigit()
    }, reverse=True)

    # Always include the current year
    if str(current_year) not in available_years:
        available_years.insert(0, str(current_year))

    # Get selected year from dropdown
    selected_year = request.args.get("year", str(current_year))

    # Validate selected year
    if selected_year not in available_years:
        selected_year = str(current_year)

    # Filter expenses for selected year
    yearly_expenses = [
        expense for expense in all_expenses
        if str(expense.get("date", "")).startswith(selected_year)
    ]

    # Total yearly expenses
    total_yearly_expenses = sum(
        float(expense.get("amount", 0))
        for expense in yearly_expenses
    )

    total_transactions = len(yearly_expenses)

    # Monthly expense calculations
    monthly_totals = {}

    for month_number in range(1, 13):
        month = f"{selected_year}-{month_number:02d}"
        monthly_totals[month] = 0

    for expense in yearly_expenses:
        date = str(expense.get("date", ""))

        if len(date) >= 7:
            month = date[:7]

            if month in monthly_totals:
                monthly_totals[month] += float(
                    expense.get("amount", 0)
                )

    # Highest spending month
    highest_month = "--"

    if any(monthly_totals.values()):
        highest_month = max(
            monthly_totals,
            key=monthly_totals.get
        )

        highest_month = datetime.strptime(
            highest_month, "%Y-%m"
        ).strftime("%B")

    # Average monthly expense
    average_monthly_expense = total_yearly_expenses / 12

    # Monthly chart data
    month_names = [
        "Jan", "Feb", "Mar", "Apr",
        "May", "Jun", "Jul", "Aug",
        "Sep", "Oct", "Nov", "Dec"
    ]

    monthly_labels = month_names

    monthly_data = [
        round(monthly_totals[f"{selected_year}-{month:02d}"], 2)
        for month in range(1, 13)
    ]

    # Category-wise chart data
    category_totals = {}

    for expense in yearly_expenses:
        category = expense.get("category", "Other")

        category_totals[category] = (
            category_totals.get(category, 0)
            + float(expense.get("amount", 0))
        )

    category_labels = list(category_totals.keys())

    category_data = [
        round(amount, 2)
        for amount in category_totals.values()
    ]

    return render_template(
        "reports.html",
        total_yearly_expenses=total_yearly_expenses,
        highest_month=highest_month,
        total_transactions=total_transactions,
        average_monthly_expense=average_monthly_expense,
        monthly_labels=monthly_labels,
        monthly_data=monthly_data,
        category_labels=category_labels,
        category_data=category_data,
        available_years=available_years,
        selected_year=selected_year
    )




# Savings Goals Page
@app.route("/savings-goals")
@login_required
def savings_goals():
    current_user_id = session["user_id"]

    goals = list(
        savings_collection.find({
            "user_id": current_user_id
        }).sort("_id", -1)
    )

    total_goals = len(goals)

    total_target = sum(
        float(goal.get("target_amount", 0))
        for goal in goals
    )

    total_saved = sum(
        float(goal.get("saved_amount", 0))
        for goal in goals
    )

    return render_template(
        "savings_goals.html",
        goals=goals,
        total_goals=total_goals,
        total_target=total_target,
        total_saved=total_saved
    )


# Add Savings Goal
@app.route("/add-savings-goal", methods=["POST"])
@login_required
def add_savings_goal():
    current_user_id = session["user_id"]

    goal_name = request.form.get("goal_name")
    target_amount = float(request.form.get("target_amount", 0))
    saved_amount = float(request.form.get("saved_amount", 0))
    deadline = request.form.get("deadline")

    if not goal_name or target_amount <= 0 or saved_amount < 0:
        return redirect(url_for("savings_goals"))

    savings_collection.insert_one({
        "goal_name": goal_name,
        "target_amount": target_amount,
        "saved_amount": saved_amount,
        "deadline": deadline,
        "user_id": current_user_id
    })

    return redirect(url_for("savings_goals"))


# Add Expense
@app.route("/add", methods=["GET", "POST"])
@login_required
def add_expense():

    if request.method == "POST":
        current_user_id = session["user_id"]

        title = request.form["title"]
        amount = float(request.form["amount"])
        category = request.form["category"]
        date = request.form["date"]

        # Prevent future dates
        today = datetime.now().date().isoformat()

        if date > today:
            flash("Future dates are not allowed. Please select today or an earlier date.", "error")
            return redirect(url_for("add_expense"))

        expenses_collection.insert_one({
            "title": title,
            "amount": amount,
            "category": category,
            "date": date,
            "user_id": current_user_id
        })

        flash("Expense added successfully!", "success")
        return redirect(url_for("index"))

    return render_template(
        "add_expense.html",
        today=datetime.now().date().isoformat()
    )



# Edit Expense
@app.route("/edit/<id>", methods=["GET", "POST"])
@login_required
def edit_expense(id):
    current_user_id = session["user_id"]

    expense = expenses_collection.find_one({
        "_id": ObjectId(id),
        "user_id": current_user_id
    })

    if expense is None:
        return "Expense not found", 404

    if request.method == "POST":
        expenses_collection.update_one(
            {
                "_id": ObjectId(id),
                "user_id": current_user_id
            },
            {
                "$set": {
                    "title": request.form["title"],
                    "amount": float(request.form["amount"]),
                    "category": request.form["category"],
                    "date": request.form["date"]
                }
            }
        )

        return redirect(url_for("index"))

    return render_template("edit_expense.html", expense=expense)


# Delete Expense
@app.route("/delete/<id>")
@login_required
def delete_expense(id):
    current_user_id = session["user_id"]

    expenses_collection.delete_one({
        "_id": ObjectId(id),
        "user_id": current_user_id
    })

    return redirect(url_for("index"))




# AI Finance Assistant
@app.route("/api/chat", methods=["POST"])
@login_required
def chat():

    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()

    if not message:
        return jsonify({"error": "Please enter a message."}), 400

    # Get only the logged-in user's expenses
    current_user_id = session["user_id"]

    expenses = list(
        expenses_collection.find({
            "user_id": current_user_id
        }).sort("_id", -1)
    )

    total = sum(
        float(expense.get("amount", 0))
        for expense in expenses
    )

    # Calculate spending by category
    category_totals = {}

    for expense in expenses:
        category = expense.get("category", "Other")
        amount = float(expense.get("amount", 0))

        category_totals[category] = (
            category_totals.get(category, 0) + amount
        )

    # Prepare expense information for AI
    expense_context = f"""
User's total expenses: Rs. {total:.2f}
Number of expense records: {len(expenses)}

Individual expense records:
"""

    if expenses:
        for expense in expenses:
            expense_context += f"""
Expense: {expense.get('title', 'Unknown')}
Category: {expense.get('category', 'Other')}
Date: {expense.get('date', 'Unknown')}
Amount: Rs. {expense.get('amount', 0)}
"""
    else:
        expense_context += "\nNo expenses recorded yet."

    # Add category totals
    expense_context += "\nSpending by category:\n"

    if category_totals:
        for category, amount in category_totals.items():
            expense_context += f"\n{category}: Rs. {amount:.2f}"
    else:
        expense_context += "\nNo category information available."

    # Connect to Gemini
    try:

        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            return jsonify({
                "error": "Gemini API key is not configured."
            }), 500

        client = genai.Client(api_key=api_key)

        prompt = f"""
You are Finwise, a friendly personal finance assistant.

Follow these instructions:
- Answer in simple English.
- Use the user's actual expense records.
- Use dates to calculate monthly expenses.
- Use expense names to answer questions about specific expenses.
- Give practical budgeting and saving suggestions.
- Never invent expense records.
- If information is missing, say so.
- Do not claim to be a professional financial advisor.

User's expense information:

{expense_context}

User's question:
{message}
"""

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        reply = response.text

        if not reply:
            return jsonify({
                "error": "Gemini returned an empty response."
            }), 500

        return jsonify({"reply": reply})

    except Exception as e:
        print("Gemini API error:", str(e))

        return jsonify({
            "error": "Could not connect to the Gemini AI assistant. Please try again."
        }), 500

# Forgot Password - Generate OTP
# Forgot Password - Generate OTP
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()

        user = users_collection.find_one({"email": email})

        if not user:
            flash("If the account exists, an OTP will be generated.", "info")
            return redirect(url_for("forgot_password"))

        # Generate 6-digit OTP
        otp = str(secrets.randbelow(900000) + 100000)

        # Hash OTP
        otp_hash = hashlib.sha256(otp.encode()).hexdigest()

        # Remove previous OTP
        password_resets_collection.delete_many({
            "user_id": str(user["_id"])
        })

        # Store new OTP
        password_resets_collection.insert_one({
            "user_id": str(user["_id"]),
            "email": email,
            "otp_hash": otp_hash,
            "expires_at": datetime.now() + timedelta(minutes=5),
            "attempts": 0,
            "verified": False
        })

        # Send OTP email
        try:
            send_otp_email(email, otp)

        except Exception as e:
            print("Brevo email error:", str(e))

            password_resets_collection.delete_many({
                "user_id": str(user["_id"])
            })

            flash("Unable to send OTP email. Please try again later.", "error")
            return redirect(url_for("forgot_password"))

        session["reset_email"] = email

        flash("OTP sent to your registered email. Please check your inbox.", "success")

        return redirect(url_for("verify_otp"))

    return render_template("forgot_password.html")
# Verify OTP
@app.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():

    email = session.get("reset_email")

    if not email:
        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        entered_otp = request.form.get("otp", "").strip()

        reset_data = password_resets_collection.find_one({
            "email": email
        })

        if not reset_data:
            flash("Please generate a new OTP.", "error")
            return redirect(url_for("forgot_password"))

        if reset_data["expires_at"] < datetime.now():
            password_resets_collection.delete_one({
                "_id": reset_data["_id"]
            })
            flash("OTP expired. Please generate a new OTP.", "error")
            return redirect(url_for("forgot_password"))

        if reset_data.get("attempts", 0) >= 5:
            password_resets_collection.delete_one({
                "_id": reset_data["_id"]
            })
            flash("Too many attempts. Generate a new OTP.", "error")
            return redirect(url_for("forgot_password"))

        entered_hash = hashlib.sha256(entered_otp.encode()).hexdigest()

        if entered_hash != reset_data["otp_hash"]:

            password_resets_collection.update_one(
                {"_id": reset_data["_id"]},
                {"$inc": {"attempts": 1}}
            )

            flash("Invalid OTP. Please try again.", "error")
            return redirect(url_for("verify_otp"))

        password_resets_collection.update_one(
            {"_id": reset_data["_id"]},
            {"$set": {"verified": True}}
        )

        session["otp_verified"] = True

        return redirect(url_for("reset_password"))

    return render_template("verify_otp.html")


# Reset Password
@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():

    email = session.get("reset_email")

    if not email or not session.get("otp_verified"):
        return redirect(url_for("forgot_password"))

    reset_data = password_resets_collection.find_one({
        "email": email,
        "verified": True
    })

    if not reset_data:
        session.pop("reset_email", None)
        session.pop("otp_verified", None)
        return redirect(url_for("forgot_password"))

    if reset_data["expires_at"] < datetime.now():
        password_resets_collection.delete_one({
            "_id": reset_data["_id"]
        })
        session.pop("reset_email", None)
        session.pop("otp_verified", None)
        flash("OTP expired. Please try again.", "error")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(new_password) < 6:
            flash("Password must contain at least 6 characters.", "error")
            return redirect(url_for("reset_password"))

        if new_password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("reset_password"))

        user_id = reset_data["user_id"]

        users_collection.update_one(
            {"_id": ObjectId(user_id)},
            {
                "$set": {
                    "password": generate_password_hash(new_password)
                }
            }
        )

        password_resets_collection.delete_one({
            "_id": reset_data["_id"]
        })

        session.pop("reset_email", None)
        session.pop("otp_verified", None)

        flash("Password changed successfully. Please login.", "success")
        return redirect(url_for("login"))

    return render_template("reset_password.html")
    return render_template("reset_password.html")


if __name__ == "__main__":
    app.run(debug=True)