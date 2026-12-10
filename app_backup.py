
from flask import Flask, render_template, request, redirect, url_for
from pymongo import MongoClient
from bson.objectid import ObjectId
from datetime import datetime

app = Flask(__name__)

# Connect to MongoDB
client = MongoClient("mongodb://127.0.0.1:27017/")
db = client["expense_tracker"]
expenses_collection = db["expenses"]


# Home page - Display all expenses
@app.route("/")
def index():
    expenses = list(expenses_collection.find().sort("_id", -1))

    total = sum(expense["amount"] for expense in expenses)

    return render_template(
        "index.html",
        expenses=expenses,
        total=total
    )


# Add expense
@app.route("/add", methods=["GET", "POST"])
def add_expense():
    if request.method == "POST":
        title = request.form["title"]
        amount = float(request.form["amount"])
        category = request.form["category"]
        date = request.form["date"]

        expenses_collection.insert_one({
            "title": title,
            "amount": amount,
            "category": category,
            "date": date
        })

        return redirect(url_for("index"))

    return render_template("add_expense.html")


# Edit expense
@app.route("/edit/<id>", methods=["GET", "POST"])
def edit_expense(id):
    expense = expenses_collection.find_one({"_id": ObjectId(id)})

    if expense is None:
        return "Expense not found", 404

    if request.method == "POST":
        expenses_collection.update_one(
            {"_id": ObjectId(id)},
            {"$set": {
                "title": request.form["title"],
                "amount": float(request.form["amount"]),
                "category": request.form["category"],
                "date": request.form["date"]
            }}
        )

        return redirect(url_for("index"))

    return render_template("edit_expense.html", expense=expense)


# Delete expense
@app.route("/delete/<id>")
def delete_expense(id):
    expenses_collection.delete_one({"_id": ObjectId(id)})
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
