from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
from mysql.connector import Error
from functools import wraps
from datetime import datetime, date

app = Flask(__name__)
app.secret_key = "general_store_secret_key"

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "general_store"
}

def get_db():
    return mysql.connector.connect(**DB_CONFIG)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

@app.route("/")
def home():
    return redirect(url_for("dashboard") if "admin_id" in session else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        db = get_db()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT * FROM admin WHERE username=%s AND password=%s", (username, password))
        admin = cur.fetchone()
        cur.close(); db.close()
        if admin:
            session["admin_id"] = admin["admin_id"]
            session["username"] = admin["username"]
            return redirect(url_for("dashboard"))
        flash("Invalid username or password", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db(); cur = db.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) total FROM products"); products = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) total FROM customers"); customers = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) total FROM categories"); categories = cur.fetchone()["total"]
    cur.execute("SELECT COALESCE(SUM(total_amount),0) total FROM sales WHERE sale_date=CURDATE()")
    today_sales = cur.fetchone()["total"]
    cur.execute("SELECT * FROM products WHERE stock_qty <= low_stock_limit ORDER BY stock_qty ASC LIMIT 8")
    low_stock = cur.fetchall()
    cur.close(); db.close()
    return render_template("dashboard.html", products=products, customers=customers,
                           categories=categories, today_sales=today_sales, low_stock=low_stock)

@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    db = get_db(); cur = db.cursor(dictionary=True)
    if request.method == "POST":
        name = request.form["name"].strip()
        if name:
            try:
                cur.execute("INSERT INTO categories(category_name) VALUES(%s)", (name,))
                db.commit(); flash("Category added successfully", "success")
            except Error as e:
                db.rollback(); flash("Category already exists.", "danger")
        return redirect(url_for("categories"))
    cur.execute("SELECT * FROM categories ORDER BY category_id DESC")
    rows = cur.fetchall()
    cur.close(); db.close()
    return render_template("categories.html", categories=rows)

@app.route("/categories/delete/<int:id>")
@login_required
def delete_category(id):
    db = get_db(); cur = db.cursor()
    try:
        cur.execute("DELETE FROM categories WHERE category_id=%s", (id,))
        db.commit(); flash("Category deleted", "success")
    except Error:
        db.rollback(); flash("Cannot delete category used by products.", "danger")
    cur.close(); db.close()
    return redirect(url_for("categories"))

@app.route("/products", methods=["GET", "POST"])
@login_required
def products():
    db = get_db(); cur = db.cursor(dictionary=True)
    if request.method == "POST":
        name = request.form["name"].strip()
        category_id = request.form["category_id"]
        price = request.form["price"]
        stock = request.form["stock"]
        limit_ = request.form["low_stock_limit"]
        try:
            cur.execute("""INSERT INTO products(product_name, category_id, price, stock_qty, low_stock_limit)
                           VALUES(%s,%s,%s,%s,%s)""",
                        (name, category_id, price, stock, limit_))
            db.commit(); flash("Product added successfully", "success")
        except Error as e:
            db.rollback(); flash("Could not add product.", "danger")
        return redirect(url_for("products"))
    cur.execute("""SELECT p.*, c.category_name FROM products p
                   LEFT JOIN categories c ON p.category_id=c.category_id
                   ORDER BY p.product_id DESC""")
    rows = cur.fetchall()
    cur.execute("SELECT * FROM categories ORDER BY category_name")
    cats = cur.fetchall()
    cur.close(); db.close()
    return render_template("products.html", products=rows, categories=cats)

@app.route("/products/delete/<int:id>")
@login_required
def delete_product(id):
    db = get_db(); cur = db.cursor()
    try:
        cur.execute("DELETE FROM products WHERE product_id=%s", (id,))
        db.commit(); flash("Product deleted", "success")
    except Error:
        db.rollback(); flash("Cannot delete product used in sales.", "danger")
    cur.close(); db.close()
    return redirect(url_for("products"))

@app.route("/customers", methods=["GET", "POST"])
@login_required
def customers():
    db = get_db(); cur = db.cursor(dictionary=True)
    if request.method == "POST":
        name = request.form["name"].strip()
        phone = request.form["phone"].strip()
        address = request.form["address"].strip()
        cur.execute("INSERT INTO customers(customer_name, phone, address) VALUES(%s,%s,%s)",
                    (name, phone, address))
        db.commit(); flash("Customer added successfully", "success")
        return redirect(url_for("customers"))
    cur.execute("SELECT * FROM customers ORDER BY customer_id DESC")
    rows = cur.fetchall()
    cur.close(); db.close()
    return render_template("customers.html", customers=rows)

@app.route("/customers/delete/<int:id>")
@login_required
def delete_customer(id):
    db = get_db(); cur = db.cursor()
    cur.execute("DELETE FROM customers WHERE customer_id=%s", (id,))
    db.commit(); cur.close(); db.close()
    flash("Customer deleted", "success")
    return redirect(url_for("customers"))

@app.route("/billing", methods=["GET", "POST"])
@login_required
def billing():
    db = get_db(); cur = db.cursor(dictionary=True)
    if request.method == "POST":
        customer_id = request.form.get("customer_id") or None
        product_ids = request.form.getlist("product_id")
        quantities = request.form.getlist("quantity")
        if not product_ids:
            flash("Add at least one product.", "danger")
            return redirect(url_for("billing"))

        try:
            total = 0
            items = []
            for pid, qty in zip(product_ids, quantities):
                qty = int(qty)
                cur.execute("SELECT * FROM products WHERE product_id=%s FOR UPDATE", (pid,))
                p = cur.fetchone()
                if not p or qty <= 0 or p["stock_qty"] < qty:
                    raise ValueError(f"Insufficient stock for product ID {pid}.")
                amount = float(p["price"]) * qty
                total += amount
                items.append((p, qty, amount))

            cur.execute("INSERT INTO sales(customer_id,total_amount) VALUES(%s,%s)",
                        (customer_id, total))
            sale_id = cur.lastrowid
            for p, qty, amount in items:
                cur.execute("""INSERT INTO sale_items(sale_id, product_id, quantity, price, amount)
                               VALUES(%s,%s,%s,%s,%s)""",
                            (sale_id, p["product_id"], qty, p["price"], amount))
                cur.execute("UPDATE products SET stock_qty=stock_qty-%s WHERE product_id=%s",
                            (qty, p["product_id"]))
            db.commit()
            flash(f"Bill #{sale_id} created successfully. Total ₹{total:.2f}", "success")
            return redirect(url_for("billing"))
        except Exception as e:
            db.rollback()
            flash(str(e), "danger")

    cur.execute("SELECT * FROM products WHERE stock_qty > 0 ORDER BY product_name")
    products = cur.fetchall()
    cur.execute("SELECT * FROM customers ORDER BY customer_name")
    customers_ = cur.fetchall()
    cur.execute("""SELECT s.sale_id, s.sale_date, s.total_amount, c.customer_name
                   FROM sales s LEFT JOIN customers c ON s.customer_id=c.customer_id
                   ORDER BY s.sale_id DESC LIMIT 10""")
    sales = cur.fetchall()
    cur.close(); db.close()
    return render_template("billing.html", products=products, customers=customers_, sales=sales)

@app.route("/reports")
@login_required
def reports():
    db = get_db(); cur = db.cursor(dictionary=True)
    cur.execute("""SELECT s.sale_id, DATE_FORMAT(s.sale_date,'%%d-%%m-%%Y %%H:%%i') sale_date,
                   COALESCE(c.customer_name,'Walk-in Customer') customer_name, s.total_amount
                   FROM sales s LEFT JOIN customers c ON s.customer_id=c.customer_id
                   ORDER BY s.sale_id DESC""")
    sales = cur.fetchall()
    cur.execute("""SELECT p.product_name, SUM(si.quantity) qty, SUM(si.amount) revenue
                   FROM sale_items si JOIN products p ON si.product_id=p.product_id
                   GROUP BY p.product_id ORDER BY qty DESC LIMIT 10""")
    top_products = cur.fetchall()
    cur.close(); db.close()
    return render_template("reports.html", sales=sales, top_products=top_products)

@app.route("/api/product/<int:id>")
@login_required
def product_api(id):
    db = get_db(); cur = db.cursor(dictionary=True)
    cur.execute("SELECT * FROM products WHERE product_id=%s", (id,))
    p = cur.fetchone()
    cur.close(); db.close()
    if not p: return jsonify({"error": "Not found"}), 404
    return jsonify({"id": p["product_id"], "name": p["product_name"],
                    "price": float(p["price"]), "stock": p["stock_qty"]})

if __name__ == "__main__":
    app.run(debug=True)
