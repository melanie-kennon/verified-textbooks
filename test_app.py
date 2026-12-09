"""Tests for Verified Textbooks. Run with: python3 test_app.py

Uses a throwaway database and a stubbed ISBN lookup, so the tests
never touch the live site or the real Open Library.
"""

import io
import os
import sys

# These tests always run against a local throwaway database, never
# the live site and never Turso. (The Turso path has its own test
# file, test_turso_path.py.)
os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as appmod  # noqa: E402
import isbn_lookup  # noqa: E402

appmod.app.config["TESTING"] = True
appmod.DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "test_verifiedtextbooks.db")
if os.path.exists(appmod.DB_PATH):
    os.remove(appmod.DB_PATH)

# Stub the ISBN lookup: one real book, everything else does not exist.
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


# 0. ISBN helpers
check("hyphenated ISBN normalizes",
      isbn_lookup.normalize_isbn("978-0-393-63167-8") == "9780393631678")
check("garbage ISBN is None",
      isbn_lookup.normalize_isbn("not-an-isbn") is None)
check("bad check digit is None",
      isbn_lookup.normalize_isbn("9780393631679") is None)
# ISBN-10 -> ISBN-13: check digit for 159028275 is computed here
# from scratch, not from the module.
body9 = "159028275"
total = sum(int(ch) * (10 - i) for i, ch in enumerate(body9))
check10 = str((11 - total % 11) % 11)
check("ISBN-10 converts to ISBN-13",
      isbn_lookup.normalize_isbn(body9 + check10) == "9781590282755")

# 1. Home page loads, catalog is real, no copies yet
r = client.get("/")
check("home loads", r.status_code == 200)
check("home shows Zelle Python book",
      b"Python Programming" in r.data)
check("home shows They Say / I Say", b"They Say" in r.data)
check("home shows ISBN", b"9781590282755" in r.data)
check("home shows verified badge", b"Verified Book" in r.data)
check("home says no copies listed yet",
      b"No copies listed yet" in r.data)
check("home shows the $5 fee", b"$5 site fee" in r.data)
check("home shows 0 copies", b"0</strong> verified copies" in r.data)

# 2. Search and filters
r = client.get("/?q=Python")
check("search finds Python book", b"Python Programming" in r.data)
check("search hides They Say", b"They Say" not in r.data)
r = client.get("/?q=9780357424377")
check("search by ISBN finds Security+ book",
      b"Security+ Guide" in r.data)
r = client.get("/?course=ENG-111")
check("course filter shows Norton book",
      b"Norton Field Guide" in r.data)
check("course filter hides Python book",
      b"Python Programming" not in r.data)
r = client.get("/?q=zzzznope")
check("no-match search says so", b"No books match" in r.data)

# 3. Book page: verified, no copies yet
r = client.get("/book/9781590282755")
check("book page loads", r.status_code == 200)
check("book page shows verified badge", b"Verified Book" in r.data)
check("book page shows edition", b"3rd Edition" in r.data)
check("book page shows verified on", b"Verified on" in r.data)
check("book page shows last checked", b"Last checked" in r.data)
check("book page says no copies listed yet",
      b"No copies listed yet" in r.data)
r = client.get("/robots.txt")
check("robots.txt loads", r.status_code == 200
      and b"Sitemap:" in r.data)
r = client.get("/sitemap.xml")
check("sitemap loads and lists a book",
      r.status_code == 200 and b"9781590282755" in r.data)

# 4. Register + verify email, then log in
r = client.post("/register", data={
    "name": "Sam Seller", "email": "sam@example.com",
    "password": "sam123", "phone": "", "location": "Eden, NC"},
    follow_redirects=True)
check("register works", b"Account created" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    sam = db.execute("SELECT * FROM users WHERE email = ?",
                     ("sam@example.com",)).fetchone()
    check("new seller is not email-verified yet",
          sam["email_verified"] == 0)
    token = sam["verify_token"]
r = client.get("/verify/" + token, follow_redirects=True)
check("email verification works", b"email is verified" in r.data)
r = login("sam@example.com", "sam123")
check("seller can log in", b"Welcome back, Sam Seller" in r.data)

# 5. A seller who has NOT verified email cannot list
client.post("/register", data={
    "name": "Uma Unverified", "email": "uma@example.com",
    "password": "uma123", "phone": "", "location": "Eden, NC"},
    follow_redirects=True)
login("uma@example.com", "uma123")
r = client.get("/list-book", follow_redirects=True)
check("unverified seller is blocked from listing",
      b"verify your email first" in r.data)
client.get("/logout")

# 6. Fake ISBN is blocked
login("sam@example.com", "sam123")
r = client.post("/list-book", data={"isbn": "0000000000000"},
                follow_redirects=True)
check("fake ISBN is blocked",
      b"did not match a real book" in r.data)

# 7. Real ISBN: confirm page, then list the copy with a photo
r = client.post("/list-book", data={"isbn": "9781590282755"},
                follow_redirects=True)
check("real ISBN shows confirm page", b"Is this your book?" in r.data)
check("confirm page shows the title",
      b"Python Programming" in r.data)
check("confirm page shows ISBN verified",
      b"ISBN Verified" in r.data)
photo = (io.BytesIO(b"fake photo bytes"), "my-book.jpg")
r = client.post("/list-book", data={
    "confirm": "1", "condition": "Good", "price": "25",
    "description": "Some highlighting in chapter 2.",
    "school": "Forsyth Technical Community College",
    "course_code": "CSC-121", "location": "Eden, NC",
    "photo": photo},
    content_type="multipart/form-data", follow_redirects=True)
check("listing is created", b"is listed" in r.data)
check("listing page shows $25 price", b"$25" in r.data)
check("listing page shows $30 total (price + $5 fee)",
      b"$30 total" in r.data)
check("listing page shows verified copy", b"Verified Copy" in r.data)
check("listing page shows verified on", b"Verified on" in r.data)
check("listing page shows last checked", b"Last checked" in r.data)
check("listing page shows report link", b"Report a problem" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    listing = db.execute("SELECT * FROM listings").fetchone()
    listing_id = listing["id"]
    check("listing is available", listing["status"] == "available")
    check("listing photo saved under uploads",
          listing["photo"].startswith("uploads/listing-"))

# 8. The copy now shows on the book page and home page
r = client.get("/book/9781590282755")
check("book page now shows 1 copy for sale",
      b"1 copy for sale" in r.data)
check("book page shows the $25 copy", b"$25" in r.data)
r = client.get("/")
check("home page shows 1 verified copy",
      b"1</strong> verified copy" in r.data)
r = client.get("/sitemap.xml")
check("sitemap lists the available listing",
      r.status_code == 200
      and ("/listing/%d" % listing_id).encode() in r.data)

# 9. Buy flow: order has price + $5 fee, pay page says setup in progress
login("buyer@verifiedtextbooks.com", "buyer123")
r = client.post("/buy/%d" % listing_id, follow_redirects=True)
check("buy creates the order", b"Order saved" in r.data)
check("buy flash shows the $5 fee", b"$5 site fee" in r.data)
check("buy flash shows $30 total", b"$30 in total" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    order = db.execute("SELECT * FROM orders").fetchone()
    order_id = order["id"]
    check("order price is 25", order["price"] == 25)
    check("order site fee is 5", order["site_fee"] == 5)
    check("order total is 30", order["total"] == 30)
    check("seller gets full book price in the order",
          order["price"] == 25)
    check("listing is reserved while the order is open",
          db.execute("SELECT status FROM listings WHERE id = ?",
                     (listing_id,)).fetchone()["status"] == "pending")
r = client.get("/pay/%d" % order_id)
check("pay page loads", r.status_code == 200)
check("pay page shows $30 total", b"$30" in r.data)
check("pay page shows the fee separately",
      b"Site fee: $5" in r.data)
check("pay page says payment setup is in progress",
      b"Payment setup is in progress" in r.data)
check("pay page says the order is saved",
      b"your order is saved" in r.data)
r = client.get("/my-orders")
check("my orders shows the order", b"Python Programming" in r.data)
check("my orders shows the total", b"$30 total" in r.data)
# The buyer cannot see the seller's view of someone else's order.
login("sam@example.com", "sam123")
r = client.get("/pay/%d" % order_id)
check("a stranger cannot open someone else's pay page",
      r.status_code == 403)
# Cancel restores the listing.
login("buyer@verifiedtextbooks.com", "buyer123")
r = client.post("/order/%d/cancel" % order_id, follow_redirects=True)
check("cancel works", b"Order cancelled" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    check("cancelled order frees the listing",
          db.execute("SELECT status FROM listings WHERE id = ?",
                     (listing_id,)).fetchone()["status"] == "available")

# 10. Report a problem
r = client.post("/report/%d" % listing_id,
                data={"reason": "The photo does not match the book."},
                follow_redirects=True)
check("report is accepted", b"Thank you" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    check("report is saved",
          db.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 1)

# 11. Admin sees the order and the report
login("admin@verifiedtextbooks.com", "admin123")
r = client.get("/admin")
check("admin page loads", r.status_code == 200)
check("admin sees the order", b"Python Programming" in r.data)
check("admin sees the report",
      b"photo does not match" in r.data)
check("admin sees check history heading", b"Daily check" in r.data)

# 12. How verification works page
r = client.get("/how-verification-works")
check("how it works loads", r.status_code == 200)
check("how it works names the ISBN check",
      b"ISBN is checked" in r.data)
check("how it works names the $5 fee", b"$5 site fee" in r.data)

# 13. Footer on every page
r = client.get("/")
check("footer says Built by Melanie Kennon",
      b"Built by Melanie Kennon" in r.data)

print("\n%d checks passed." % PASSED)
