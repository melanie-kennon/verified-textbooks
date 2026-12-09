"""Verified Textbooks

A marketplace for used college textbooks where the BOOK is verified
first, so nobody buys the wrong edition or a fake. Every listing
starts from a real ISBN, looked up live on Open Library. If the
ISBN does not resolve to a real book, the listing is blocked.

The rules, from Melanie:
- Anyone can sell. The seller does NOT have to be a student. The
  BOOK is what gets verified.
- No fake listings. The catalog starts empty of copies: every book
  says "No copies listed yet — be the first to list this book"
  until a real person lists a real copy.
- Listings are checked every day (check_listings.py). A listing the
  seller has not confirmed in 30 days is hidden until they confirm
  it again.
- The buyer pays the book price plus a small $5 flat site fee per
  sale (config.SITE_FEE_DOLLARS, one number to change). The seller
  gets the full book price.
- Plain, simple language everywhere. No corporate talk.

Payment is wired to config.STRIPE_PAYMENT_LINK, which is empty
until Melanie sets up Stripe. While it is empty the pay page says
payment setup is in progress and the order is still saved.
"""

import os
import secrets
from datetime import date
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import catalog_seed_data
import config
import db as dbmod
import isbn_lookup

app = Flask(__name__)
# A real site on the internet needs a long random secret key kept private.
app.secret_key = "verified-textbooks-dev-key-change-this-before-going-live"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "verifiedtextbooks.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_PHOTO_EXTS = {"jpg", "jpeg", "png", "webp"}

SITE_FEE = config.SITE_FEE_DOLLARS
STALE_DAYS = config.STALE_AFTER_DAYS


# ---------- database ----------

_db_ready = False


def get_db():
    if "db" not in g:
        # Turso when TURSO_DATABASE_URL and TURSO_AUTH_TOKEN are set,
        # otherwise the local SQLite file. See db.py.
        g.db = dbmod.connect(DB_PATH)
        # First use in this process: make sure the tables exist.
        # This runs here, inside the worker that will use the
        # connection — never at import time. The Turso client spins
        # up a Rust tokio runtime when it is created, and a runtime
        # made before gunicorn forks its workers deadlocks in the
        # child: the worker hangs and never answers a request.
        global _db_ready
        if not _db_ready:
            _db_ready = True
            try:
                init_db()
            except Exception as exc:  # noqa: BLE001 - keep serving
                _db_ready = False
                print("warning: could not set up the database: %s"
                      % (exc,))
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'buyer',
            phone TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            email_verified INTEGER NOT NULL DEFAULT 0,
            verify_token TEXT,
            member_since TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            isbn TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            authors TEXT NOT NULL,
            edition TEXT NOT NULL DEFAULT '',
            publisher TEXT NOT NULL DEFAULT '',
            publish_date TEXT NOT NULL DEFAULT '',
            cover_url TEXT,
            course_code TEXT NOT NULL DEFAULT '',
            school TEXT NOT NULL DEFAULT '',
            verified_on TEXT NOT NULL,
            last_checked TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            seller_id INTEGER NOT NULL,
            condition TEXT NOT NULL,
            price INTEGER NOT NULL,
            photo TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            school TEXT NOT NULL DEFAULT '',
            course_code TEXT NOT NULL DEFAULT '',
            location TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'available',
            verified_on TEXT NOT NULL,
            last_checked TEXT NOT NULL,
            missed_checks INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            buyer_id INTEGER NOT NULL,
            book_title TEXT NOT NULL,
            price INTEGER NOT NULL,
            site_fee INTEGER NOT NULL,
            total INTEGER NOT NULL,
            buyer_name TEXT NOT NULL,
            buyer_email TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            reporter_id INTEGER,
            reason TEXT NOT NULL,
            created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS listing_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            checked_at TEXT NOT NULL,
            checked INTEGER NOT NULL,
            hidden INTEGER NOT NULL,
            reactivated INTEGER NOT NULL,
            note TEXT NOT NULL
        );
        """
    )
    db.commit()
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed(db)
        db.commit()


def seed(db):
    today = date.today().isoformat()
    db.execute(
        "INSERT INTO users (name, email, password_hash, role, phone,"
        " location, email_verified, member_since)"
        " VALUES (?, ?, ?, 'admin', '', 'Eden, NC', 1, 'Dec 2026')",
        ("Melanie Kennon", "admin@verifiedtextbooks.com",
         generate_password_hash("admin123")),
    )
    db.execute(
        "INSERT INTO users (name, email, password_hash, role, phone,"
        " location, email_verified, member_since)"
        " VALUES (?, ?, ?, 'buyer', '', 'Eden, NC', 1, 'Dec 2026')",
        ("Alex Morgan", "buyer@verifiedtextbooks.com",
         generate_password_hash("buyer123")),
    )
    for b in catalog_seed_data.CATALOG:
        db.execute(
            "INSERT INTO books (isbn, title, authors, edition, publisher,"
            " publish_date, cover_url, course_code, school, verified_on,"
            " last_checked) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (b["isbn"], b["title"], b["authors"], b["edition"],
             b["publisher"], b["publish_date"], b["cover_url"],
             b["course_code"], b["school"], today, today),
        )


# ---------- helpers ----------

def current_user():
    if "user_id" not in session:
        return None
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in first.")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user or user["role"] not in roles:
                flash("You cannot open that page.")
                return redirect(url_for("index"))
            return f(*args, **kwargs)
        return wrapper
    return deco


def available_listings_where():
    """SQL fragment: only verified, available, freshly confirmed copies."""
    return ("l.status = 'available' AND "
            "date(l.last_checked, '+%d days') >= date('now')" % STALE_DAYS)


@app.context_processor
def inject_globals():
    return {"user": current_user(), "site_fee": SITE_FEE}


# ---------- auth ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        phone = request.form.get("phone", "").strip()
        location = request.form.get("location", "").strip()
        db = get_db()
        if not name or not email or not password:
            flash("Please fill in your name, email and password.")
            return redirect(url_for("register"))
        if db.execute("SELECT id FROM users WHERE email = ?",
                      (email,)).fetchone():
            flash("That email already has an account. Try logging in.")
            return redirect(url_for("register"))
        token = secrets.token_urlsafe(24)
        db.execute(
            "INSERT INTO users (name, email, password_hash, role, phone,"
            " location, email_verified, verify_token, member_since)"
            " VALUES (?, ?, ?, 'buyer', ?, ?, 0, ?, 'Dec 2026')",
            (name, email, generate_password_hash(password), phone,
             location, token),
        )
        db.commit()
        flash("Account created. To finish, open your verification link: "
              + url_for("verify_email", token=token, _external=False))
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/verify/<token>")
def verify_email(token):
    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE verify_token = ?", (token,)).fetchone()
    if not user:
        flash("That verification link does not work. Try signing up again.")
        return redirect(url_for("register"))
    db.execute("UPDATE users SET email_verified = 1, verify_token = NULL"
               " WHERE id = ?", (user["id"],))
    db.commit()
    flash("Your email is verified, " + user["name"] + ". You can list"
          " books now.")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            flash("Welcome back, " + user["name"] + ".")
            return redirect(url_for("index"))
        flash("Wrong email or password. Try again.")
        return redirect(url_for("login"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("You are logged out.")
    return redirect(url_for("index"))


# ---------- browse & search ----------

@app.route("/")
def index():
    db = get_db()
    query = request.args.get("q", "").strip()
    course = request.args.get("course", "").strip()
    school = request.args.get("school", "").strip()
    condition = request.args.get("condition", "")
    max_price = request.args.get("max_price", "")
    sort = request.args.get("sort", "price_low")
    sql = ("SELECT b.*, COUNT(l.id) AS copies, MIN(l.price) AS low_price"
           " FROM books b LEFT JOIN listings l ON l.book_id = b.id"
           " AND " + available_listings_where() +
           " WHERE 1 = 1")
    params = []
    if query:
        sql += (" AND (b.title LIKE ? OR b.authors LIKE ? OR b.isbn LIKE ?"
                " OR b.course_code LIKE ? OR b.school LIKE ?)")
        params += ["%" + query + "%"] * 5
    if course:
        sql += " AND b.course_code LIKE ?"
        params.append("%" + course + "%")
    if school:
        sql += " AND b.school LIKE ?"
        params.append("%" + school + "%")
    if condition:
        sql += (" AND EXISTS (SELECT 1 FROM listings l2 WHERE l2.book_id"
                " = b.id AND l2.condition = ? AND "
                + available_listings_where().replace("l.", "l2.") + ")")
        params.append(condition)
    if max_price:
        try:
            sql += (" AND EXISTS (SELECT 1 FROM listings l3 WHERE"
                    " l3.book_id = b.id AND l3.price <= ? AND "
                    + available_listings_where().replace("l.", "l3.") + ")")
            params.append(int(max_price))
        except ValueError:
            pass
    sql += " GROUP BY b.id"
    if sort == "price_high":
        sql += " ORDER BY low_price DESC, b.title ASC"
    elif sort == "newest":
        sql += " ORDER BY b.id DESC"
    elif sort == "title":
        sql += " ORDER BY b.title ASC"
    else:
        sql += " ORDER BY low_price ASC, b.title ASC"
    books = db.execute(sql, params).fetchall()
    courses = [r["course_code"] for r in db.execute(
        "SELECT DISTINCT course_code FROM books ORDER BY course_code")]
    schools = [r["school"] for r in db.execute(
        "SELECT DISTINCT school FROM books ORDER BY school")]
    total_copies = db.execute(
        "SELECT COUNT(*) FROM listings l WHERE "
        + available_listings_where()).fetchone()[0]
    return render_template("index.html", books=books, courses=courses,
                           schools=schools, total_copies=total_copies,
                           filters={"q": query, "course": course,
                                    "school": school,
                                    "condition": condition,
                                    "max_price": max_price,
                                    "sort": sort})


@app.route("/book/<isbn>")
def book_detail(isbn):
    db = get_db()
    book = db.execute("SELECT * FROM books WHERE isbn = ?",
                      (isbn,)).fetchone()
    if not book:
        flash("That book is not in the catalog yet.")
        return redirect(url_for("index"))
    listings = db.execute(
        "SELECT l.*, u.name AS seller_name, u.location AS seller_location,"
        " u.member_since FROM listings l"
        " JOIN users u ON u.id = l.seller_id"
        " WHERE l.book_id = ? AND " + available_listings_where() +
        " ORDER BY l.price ASC", (book["id"],)).fetchall()
    return render_template("book_detail.html", book=book,
                           listings=listings)


@app.route("/listing/<int:listing_id>")
def listing_detail(listing_id):
    db = get_db()
    row = db.execute(
        "SELECT l.*, b.isbn, b.title, b.authors, b.edition, b.publisher,"
        " b.publish_date, b.cover_url, b.course_code, b.school,"
        " u.name AS seller_name, u.location AS seller_location,"
        " u.email_verified, u.member_since, u.id AS seller_id"
        " FROM listings l JOIN books b ON b.id = l.book_id"
        " JOIN users u ON u.id = l.seller_id WHERE l.id = ?",
        (listing_id,)).fetchone()
    if not row:
        flash("That listing does not exist.")
        return redirect(url_for("index"))
    if row["status"] != "available" and not (
            current_user() and current_user()["role"] == "admin"):
        flash("That copy is not for sale right now.")
        return redirect(url_for("book_detail", isbn=row["isbn"]))
    my_order = None
    if current_user():
        my_order = db.execute(
            "SELECT * FROM orders WHERE listing_id = ? AND buyer_id = ?"
            " AND status IN ('pending', 'paid')"
            " ORDER BY id DESC LIMIT 1",
            (listing_id, current_user()["id"])).fetchone()
    return render_template("listing_detail.html", listing=row,
                           my_order=my_order)


@app.route("/how-verification-works")
def how_it_works():
    return render_template("how_it_works.html")


# ---------- list a book: ISBN first, then the details ----------

@app.route("/list-book", methods=["GET", "POST"])
@login_required
def list_book():
    me = current_user()
    if not me["email_verified"]:
        flash("Please verify your email first. Your verification link"
              " was shown when you signed up.")
        return redirect(url_for("index"))
    if request.method == "POST" and "isbn" in request.form \
            and "confirm" not in request.form:
        raw_isbn = request.form.get("isbn", "").strip()
        found = isbn_lookup.lookup_isbn(raw_isbn)
        if found is None:
            flash("That ISBN did not match a real book. Check the"
                  " number on the back of the book and try again."
                  " A book only lists here when its ISBN checks out.")
            return redirect(url_for("list_book"))
        session["pending_book"] = found
        return render_template("list_book_confirm.html", book=found)
    if request.method == "POST" and "confirm" in request.form:
        pending = session.get("pending_book")
        if not pending:
            flash("Start again with the ISBN on the back of the book.")
            return redirect(url_for("list_book"))
        condition = request.form.get("condition", "")
        price = request.form.get("price", "")
        description = request.form.get("description", "").strip()
        school = request.form.get("school", "").strip()
        course_code = request.form.get("course_code", "").strip()
        location = request.form.get("location", "").strip()
        if condition not in ("Like New", "Good", "Fair", "Worn but usable"):
            flash("Pick the condition of your book.")
            return render_template("list_book_confirm.html",
                                   book=pending)
        try:
            price = int(price)
            if price < 1:
                raise ValueError
        except ValueError:
            flash("Enter a whole-dollar price of at least $1.")
            return render_template("list_book_confirm.html",
                                   book=pending)
        photo_file = request.files.get("photo")
        if not photo_file or not photo_file.filename:
            flash("Add a photo of the actual book you are selling."
                  " Buyers need to see the real copy.")
            return render_template("list_book_confirm.html",
                                   book=pending)
        ext = photo_file.filename.rsplit(".", 1)[-1].lower()
        if ext not in ALLOWED_PHOTO_EXTS:
            flash("That photo type does not work. Use a JPG, PNG or"
                  " WebP photo.")
            return render_template("list_book_confirm.html",
                                   book=pending)
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        safe_name = secure_filename(photo_file.filename)
        db = get_db()
        today = date.today().isoformat()
        book = db.execute("SELECT * FROM books WHERE isbn = ?",
                          (pending["isbn"],)).fetchone()
        if book is None:
            cur = db.execute(
                "INSERT INTO books (isbn, title, authors, edition,"
                " publisher, publish_date, cover_url, course_code,"
                " school, verified_on, last_checked)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (pending["isbn"], pending["title"], pending["authors"],
                 pending["edition"], pending["publisher"],
                 pending["publish_date"], pending["cover_url"],
                 course_code, school, today, today))
            book_id = cur.lastrowid
        else:
            book_id = book["id"]
            db.execute("UPDATE books SET last_checked = ? WHERE id = ?",
                       (today, book_id))
        cur = db.execute(
            "INSERT INTO listings (book_id, seller_id, condition, price,"
            " photo, description, school, course_code, location, status,"
            " verified_on, last_checked, created)"
            " VALUES (?, ?, ?, ?, '', ?, ?, ?, ?, 'available', ?, ?,"
            " datetime('now'))",
            (book_id, me["id"], condition, price, description, school,
             course_code, location, today, today))
        listing_id = cur.lastrowid
        filename = "listing-%d-%s" % (listing_id, safe_name)
        photo_file.save(os.path.join(UPLOAD_DIR, filename))
        db.execute("UPDATE listings SET photo = ? WHERE id = ?",
                   ("uploads/" + filename, listing_id))
        db.commit()
        session.pop("pending_book", None)
        flash("Your copy of " + pending["title"] + " is listed. It was"
              " verified by ISBN, so buyers can see it is the real book.")
        return redirect(url_for("listing_detail", listing_id=listing_id))
    return render_template("list_book.html")


# ---------- my listings: confirm a copy is still available ----------

@app.route("/my-listings")
@login_required
def my_listings():
    db = get_db()
    rows = db.execute(
        "SELECT l.*, b.isbn, b.title, b.authors, b.edition FROM listings l"
        " JOIN books b ON b.id = l.book_id WHERE l.seller_id = ?"
        " ORDER BY l.id DESC", (current_user()["id"],)).fetchall()
    return render_template("my_listings.html", listings=rows)


@app.route("/listing/<int:listing_id>/confirm", methods=["POST"])
@login_required
def confirm_listing(listing_id):
    db = get_db()
    row = db.execute("SELECT * FROM listings WHERE id = ?",
                     (listing_id,)).fetchone()
    if not row or row["seller_id"] != current_user()["id"]:
        flash("That is not your listing.")
        return redirect(url_for("my_listings"))
    db.execute(
        "UPDATE listings SET last_checked = ?, status = 'available',"
        " missed_checks = 0 WHERE id = ?",
        (date.today().isoformat(), listing_id))
    db.commit()
    flash("Confirmed — your copy is listed again.")
    return redirect(url_for("my_listings"))


# ---------- buy & pay ----------

@app.route("/buy/<int:listing_id>", methods=["POST"])
@login_required
def buy(listing_id):
    db = get_db()
    row = db.execute(
        "SELECT l.*, b.title FROM listings l JOIN books b"
        " ON b.id = l.book_id WHERE l.id = ?", (listing_id,)).fetchone()
    if not row or row["status"] != "available":
        flash("That copy cannot be bought right now.")
        return redirect(url_for("index"))
    me = current_user()
    if row["seller_id"] == me["id"]:
        flash("That is your own listing.")
        return redirect(url_for("listing_detail", listing_id=listing_id))
    existing = db.execute(
        "SELECT * FROM orders WHERE listing_id = ? AND buyer_id = ?"
        " AND status IN ('pending', 'paid')",
        (listing_id, me["id"])).fetchone()
    if existing:
        flash("You already have an open order for this copy.")
        return redirect(url_for("my_orders"))
    total = row["price"] + SITE_FEE
    cur = db.execute(
        "INSERT INTO orders (listing_id, buyer_id, book_title, price,"
        " site_fee, total, buyer_name, buyer_email, status, created)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', datetime('now'))",
        (listing_id, me["id"], row["title"], row["price"], SITE_FEE,
         total, me["name"], me["email"]))
    db.execute("UPDATE listings SET status = 'pending' WHERE id = ?",
               (listing_id,))
    db.commit()
    flash("Order saved. Book price $%d plus the $%d site fee is $%d in"
          " total. The seller gets the full $%d book price."
          % (row["price"], SITE_FEE, total, row["price"]))
    return redirect(url_for("pay", order_id=cur.lastrowid))


@app.route("/pay/<int:order_id>")
@login_required
def pay(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ?",
                       (order_id,)).fetchone()
    if order is None:
        abort(404)
    user = current_user()
    if user["role"] != "admin" and order["buyer_id"] != user["id"]:
        abort(403)
    return render_template(
        "pay.html", order=order,
        stripe_link=config.STRIPE_PAYMENT_LINK,
    )


@app.route("/my-orders")
@login_required
def my_orders():
    db = get_db()
    me = current_user()
    orders = db.execute(
        "SELECT o.*, l.photo FROM orders o"
        " JOIN listings l ON l.id = o.listing_id"
        " WHERE o.buyer_id = ? ORDER BY o.id DESC",
        (me["id"],)).fetchall()
    sales = db.execute(
        "SELECT o.*, l.photo FROM orders o"
        " JOIN listings l ON l.id = o.listing_id"
        " WHERE l.seller_id = ? ORDER BY o.id DESC",
        (me["id"],)).fetchall()
    return render_template("my_orders.html", orders=orders, sales=sales)


@app.route("/order/<int:order_id>/<action>", methods=["POST"])
@login_required
def order_action(order_id, action):
    db = get_db()
    order = db.execute(
        "SELECT o.*, l.seller_id FROM orders o"
        " JOIN listings l ON l.id = o.listing_id WHERE o.id = ?",
        (order_id,)).fetchone()
    if not order:
        flash("That order does not exist.")
        return redirect(url_for("my_orders"))
    me = current_user()
    if action == "cancel" and order["status"] in ("pending", "paid") \
            and (order["buyer_id"] == me["id"]
                 or me["role"] == "admin"):
        db.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?",
                   (order_id,))
        db.execute("UPDATE listings SET status = 'available'"
                   " WHERE id = ?", (order["listing_id"],))
        db.commit()
        flash("Order cancelled. The copy is listed again.")
    elif action == "paid" and order["status"] == "pending" \
            and me["role"] == "admin":
        db.execute("UPDATE orders SET status = 'paid' WHERE id = ?",
                   (order_id,))
        db.execute("UPDATE listings SET status = 'sold' WHERE id = ?",
                   (order["listing_id"],))
        db.commit()
        flash("Order marked paid. The copy is sold.")
    elif action == "complete" and order["status"] == "paid" \
            and me["role"] == "admin":
        db.execute("UPDATE orders SET status = 'complete' WHERE id = ?",
                   (order_id,))
        db.commit()
        flash("Order marked complete.")
    else:
        flash("You cannot do that step right now.")
    return redirect(url_for("my_orders"))


# ---------- report a problem ----------

@app.route("/report/<int:listing_id>", methods=["GET", "POST"])
def report_listing(listing_id):
    db = get_db()
    row = db.execute(
        "SELECT l.*, b.title FROM listings l JOIN books b"
        " ON b.id = l.book_id WHERE l.id = ?", (listing_id,)).fetchone()
    if not row:
        flash("That listing does not exist.")
        return redirect(url_for("index"))
    if request.method == "POST":
        reason = request.form.get("reason", "").strip()
        if not reason:
            flash("Tell us what is wrong with this listing.")
            return redirect(url_for("report_listing",
                                    listing_id=listing_id))
        reporter = current_user()["id"] if current_user() else None
        db.execute(
            "INSERT INTO reports (listing_id, reporter_id, reason,"
            " created) VALUES (?, ?, ?, datetime('now'))",
            (listing_id, reporter, reason))
        db.commit()
        flash("Thank you. We will check this listing. Never send money"
              " outside Verified Textbooks.")
        return redirect(url_for("listing_detail",
                                listing_id=listing_id))
    return render_template("report.html", listing=row)


# ---------- admin ----------

@app.route("/admin")
@login_required
@role_required("admin")
def admin():
    db = get_db()
    orders = db.execute(
        "SELECT o.*, u.name AS buyer FROM orders o"
        " JOIN users u ON u.id = o.buyer_id ORDER BY o.id DESC"
    ).fetchall()
    reports = db.execute(
        "SELECT r.*, b.title AS book_title FROM reports r"
        " JOIN listings l ON l.id = r.listing_id"
        " JOIN books b ON b.id = l.book_id ORDER BY r.id DESC"
    ).fetchall()
    users = db.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    checks = db.execute(
        "SELECT * FROM listing_checks ORDER BY id DESC LIMIT 5").fetchall()
    hidden = db.execute(
        "SELECT l.*, b.title FROM listings l JOIN books b"
        " ON b.id = l.book_id WHERE l.status = 'hidden'"
        " ORDER BY l.id DESC").fetchall()
    db_mode = ("Turso (live database)" if dbmod.using_turso()
               else "Local SQLite file")
    return render_template("admin.html", orders=orders, reports=reports,
                           users=users, checks=checks, hidden=hidden,
                           db_mode=db_mode)


@app.route("/admin/run-check", methods=["POST"])
@login_required
@role_required("admin")
def admin_run_check():
    import check_listings
    # No path: the checker uses the same database as the app —
    # Turso when it is configured, otherwise the local file.
    result = check_listings.run_check()
    flash("Daily check done. %d listing%s checked, %d hidden for being"
          " stale, %d re-checked fine."
          % (result["checked"],
             "" if result["checked"] == 1 else "s",
             result["hidden"], result["ok"]))
    return redirect(url_for("admin"))


# ---------- robots & sitemap ----------

@app.route("/robots.txt")
def robots():
    return ("User-agent: *\nAllow: /\nSitemap: "
            + url_for("sitemap", _external=True) + "\n",
            200, {"Content-Type": "text/plain"})


@app.route("/sitemap.xml")
def sitemap():
    db = get_db()
    books = db.execute("SELECT isbn FROM books ORDER BY id").fetchall()
    listings = db.execute(
        "SELECT id FROM listings WHERE status = 'available'"
        " ORDER BY id").fetchall()
    urls = [url_for("index", _external=True),
            url_for("how_it_works", _external=True)]
    urls += [url_for("book_detail", isbn=b["isbn"], _external=True)
             for b in books]
    urls += [url_for("listing_detail", listing_id=l["id"], _external=True)
             for l in listings]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        xml.append("<url><loc>%s</loc></url>" % u)
    xml.append("</urlset>")
    return "\n".join(xml), 200, {"Content-Type": "application/xml"}


# No database work happens at import time. The tables are created
# on first use inside the worker (see get_db above). Creating the
# Turso client at import would build its Rust tokio runtime in the
# gunicorn master process, before it forks its workers — and the
# forked runtime deadlocks, so no worker ever answers a request.
# (That was the Dec 9 crash loop: workers booted, then hung until
# the 120s timeout killed them.)


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True)
