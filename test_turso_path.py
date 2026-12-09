"""End-to-end test of the Turso path. Run with:
python3 test_turso_path.py

Points TURSO_DATABASE_URL at a throwaway local file and runs the
app through the real libsql client: home page, book page, sign-up,
listing a book, buying it, and the admin page saying Turso. It
never touches the live Turso database or the real Open Library
(the ISBN lookup is stubbed, like the other tests).
"""

import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TURSO_FILE = "/tmp/test_turso_path.db"
if os.path.exists(TURSO_FILE):
    os.remove(TURSO_FILE)
os.environ["TURSO_DATABASE_URL"] = TURSO_FILE
os.environ["TURSO_AUTH_TOKEN"] = "test-token"

import db as dbmod  # noqa: E402
import app as appmod  # noqa: E402
import catalog_seed_data  # noqa: E402
import isbn_lookup  # noqa: E402

SEED_COUNT = len(catalog_seed_data.CATALOG)

appmod.app.config["TESTING"] = True

FAKE_BOOK = {
    "isbn": "9781590282755",
    "title": "Python Programming: An Introduction to Computer Science",
    "authors": "John M. Zelle",
    "edition": "3rd Edition",
    "publisher": "Franklin, Beedle & Associates",
    "publish_date": "Aug 08, 2016",
    "cover_url": "https://covers.openlibrary.org/b/isbn/9781590282755-M.jpg",
}


def stub_lookup(raw_isbn):
    if isbn_lookup.normalize_isbn(raw_isbn) == "9781590282755":
        return dict(FAKE_BOOK)
    return None


isbn_lookup.lookup_isbn = stub_lookup

client = appmod.app.test_client()

with appmod.app.app_context():
    appmod.init_db()

PASSED = 0


def check(name, ok):
    global PASSED
    assert ok, name
    PASSED += 1
    print("ok -", name)


def login(email, password):
    return client.post("/login", data={"email": email, "password": password},
                       follow_redirects=True)


check("app knows it is on Turso", dbmod.using_turso() is True)

# Home page: all seeded books, no copies yet.
r = client.get("/")
check("home loads on Turso", r.status_code == 200)
check("home shows Python book", b"Python Programming" in r.data)
check("home shows They Say / I Say", b"They Say" in r.data)
check("home shows all seeded books",
      r.data.count(b"No copies listed yet") == SEED_COUNT)
check("home shows the $5 fee", b"$5 site fee" in r.data)

# Book page.
r = client.get("/book/9781590282755")
check("book page loads on Turso", r.status_code == 200)
check("book page shows verified badge", b"Verified Book" in r.data)
check("book page says no copies listed yet",
      b"No copies listed yet" in r.data)

# Sign up, verify, log in.
r = client.post("/register", data={
    "name": "Tara Turso", "email": "tara@example.com",
    "password": "tara123", "phone": "", "location": "Eden, NC"},
    follow_redirects=True)
check("register works on Turso", b"Account created" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    token = db.execute("SELECT verify_token FROM users WHERE email = ?",
                       ("tara@example.com",)).fetchone()["verify_token"]
r = client.get("/verify/" + token, follow_redirects=True)
check("email verification works on Turso", b"email is verified" in r.data)
r = login("tara@example.com", "tara123")
check("seller can log in on Turso", b"Welcome back, Tara Turso" in r.data)

# List a copy of the Python book with a photo.
r = client.post("/list-book", data={"isbn": "9781590282755"},
                follow_redirects=True)
check("real ISBN shows confirm page", b"Is this your book?" in r.data)
photo = (io.BytesIO(b"fake photo bytes"), "my-book.jpg")
r = client.post("/list-book", data={
    "confirm": "1", "condition": "Good", "price": "25",
    "description": "Some highlighting in chapter 2.",
    "school": "Forsyth Technical Community College",
    "course_code": "CSC-121", "location": "Eden, NC",
    "photo": photo},
    content_type="multipart/form-data", follow_redirects=True)
check("listing is created on Turso", b"is listed" in r.data)
check("listing page shows $30 total (price + $5 fee)",
      b"$30 total" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    listing = db.execute("SELECT * FROM listings").fetchone()
    listing_id = listing["id"]
    check("listing is available", listing["status"] == "available")

# The copy shows on the book page and the home page.
r = client.get("/book/9781590282755")
check("book page now shows 1 copy for sale",
      b"1 copy for sale" in r.data)
r = client.get("/")
check("home page shows 1 verified copy",
      b"1</strong> verified copy" in r.data)

# Buy it: order is price + $5 fee, pay page says setup in progress.
login("buyer@verifiedtextbooks.com", "buyer123")
r = client.post("/buy/%d" % listing_id, follow_redirects=True)
check("buy creates the order", b"Order saved" in r.data)
check("buy flash shows $30 total", b"$30 in total" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    order = db.execute("SELECT * FROM orders").fetchone()
    order_id = order["id"]
    check("order site fee is 5", order["site_fee"] == 5)
    check("order total is 30", order["total"] == 30)
r = client.get("/pay/%d" % order_id)
check("pay page shows the fee separately", b"Site fee: $5" in r.data)
check("pay page says payment setup is in progress",
      b"Payment setup is in progress" in r.data)

# Admin page says the app is on Turso.
login("admin@verifiedtextbooks.com", "admin123")
r = client.get("/admin")
check("admin page loads on Turso", r.status_code == 200)
check("admin page says Turso (live database)",
      b"Turso (live database)" in r.data)
check("admin sees the order", b"Python Programming" in r.data)

# The data the app wrote is really in the file, read back through
# a plain libsql connection — so the app truly talked to Turso's
# client, not a hidden SQLite file.
import libsql  # noqa: E402

raw = libsql.connect(TURSO_FILE)
check("raw libsql sees all seeded books",
      raw.execute("SELECT COUNT(*) FROM books").fetchone()[0] == SEED_COUNT)
check("raw libsql sees the listing",
      raw.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 1)
check("raw libsql sees the order",
      raw.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1)
check("raw libsql sees the new user",
      raw.execute("SELECT COUNT(*) FROM users WHERE email = ?",
                  ("tara@example.com",)).fetchone()[0] == 1)
raw.close()

# Cancel the order so the copy is listed again, then run the daily
# checker against the same Turso file.
login("buyer@verifiedtextbooks.com", "buyer123")
r = client.post("/order/%d/cancel" % order_id, follow_redirects=True)
check("cancel works on Turso", b"Order cancelled" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    check("cancelled order frees the listing",
          db.execute("SELECT status FROM listings WHERE id = ?",
                     (listing_id,)).fetchone()["status"] == "available")

# Daily checker runs against the same Turso file.
import check_listings  # noqa: E402

result = check_listings.run_check(lookup=stub_lookup)
check("daily check runs on Turso", result["checked"] == 1)
check("daily check hides nothing fresh", result["hidden"] == 0)

os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)
os.remove(TURSO_FILE)
check("env vars cleaned up", dbmod.using_turso() is False)

print("\n%d checks passed." % PASSED)
