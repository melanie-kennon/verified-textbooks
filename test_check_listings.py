"""Tests for the daily listing checker. Run with:
python3 test_check_listings.py

Uses a throwaway database and a stubbed ISBN lookup, so the tests
never touch the live site or the real Open Library.
"""

import datetime
import os
import sys

# These tests always run against a local throwaway database, never
# the live site and never Turso. (The Turso path has its own test
# file, test_turso_path.py.)
os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as appmod  # noqa: E402
import check_listings  # noqa: E402

appmod.app.config["TESTING"] = True
TEST_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "test_verifiedtextbooks.db")
if os.path.exists(TEST_DB):
    os.remove(TEST_DB)
appmod.DB_PATH = TEST_DB
check_listings.DB_PATH = TEST_DB

client = appmod.app.test_client()

with appmod.app.app_context():
    appmod.init_db()

PASSED = 0


def check(name, ok):
    global PASSED
    assert ok, name
    PASSED += 1
    print("ok -", name)


def add_listing(isbn, seller_id, last_checked, status="available"):
    with appmod.app.app_context():
        db = appmod.get_db()
        book = db.execute("SELECT id FROM books WHERE isbn = ?",
                          (isbn,)).fetchone()
        cur = db.execute(
            "INSERT INTO listings (book_id, seller_id, condition, price,"
            " photo, description, school, course_code, location, status,"
            " verified_on, last_checked, created)"
            " VALUES (?, ?, 'Good', 20, 'uploads/test.jpg', '',"
            " 'Forsyth Technical Community College', 'CSC-121',"
            " 'Eden, NC', ?, ?, ?, datetime('now'))",
            (book["id"], seller_id, status, last_checked, last_checked))
        db.commit()
        return cur.lastrowid


today = datetime.date.today().isoformat()
forty_days_ago = (datetime.date.today()
                  - datetime.timedelta(days=40)).isoformat()

# One seller for all the test listings: the seeded demo buyer.
with appmod.app.app_context():
    seller_id = appmod.get_db().execute(
        "SELECT id FROM users WHERE email = ?",
        ("buyer@verifiedtextbooks.com",)).fetchone()["id"]

fresh_id = add_listing("9781590282755", seller_id, today)
stale_id = add_listing("9780393631678", seller_id, forty_days_ago)
gone_id = add_listing("9780357424377", seller_id, today)
error_id = add_listing("9780357508138", seller_id, today)


def stub_lookup(isbn):
    if isbn == "9780357424377":
        return None  # ISBN no longer resolves
    if isbn == "9780357508138":
        raise RuntimeError("network is down")
    return {"isbn": isbn, "title": "A real book"}


result = check_listings.run_check(TEST_DB, lookup=stub_lookup)
check("checker counts all 4 listings", result["checked"] == 4)
check("checker hides 2 listings", result["hidden"] == 2)
check("checker reports 2 fine", result["ok"] == 2)
check("checker notes the failed lookup",
      "could not be reached" in result["note"])

with appmod.app.app_context():
    db = appmod.get_db()
    status = {r["id"]: r["status"] for r in db.execute(
        "SELECT id, status FROM listings").fetchall()}
    check("fresh listing stays available",
          status[fresh_id] == "available")
    check("stale listing is hidden", status[stale_id] == "hidden")
    check("ISBN-gone listing is hidden", status[gone_id] == "hidden")
    check("lookup-error listing stays available",
          status[error_id] == "available")
    check("stale listing counted a missed check",
          db.execute("SELECT missed_checks FROM listings WHERE id = ?",
                     (stale_id,)).fetchone()["missed_checks"] == 1)
    check("check run is recorded",
          db.execute("SELECT COUNT(*) FROM listing_checks")
          .fetchone()[0] == 1)
    check("log file was written",
          os.path.exists(check_listings.LOG_PATH)
          and "HIDE stale listing" in open(check_listings.LOG_PATH).read())

# A second run hides nothing new: already-hidden listings stay hidden.
result2 = check_listings.run_check(TEST_DB, lookup=stub_lookup)
check("second run hides nothing new", result2["hidden"] == 0)

# The seller confirms the stale copy and it is listed again.
client.post("/login", data={"email": "buyer@verifiedtextbooks.com",
                            "password": "buyer123"},
            follow_redirects=True)
r = client.post("/listing/%d/confirm" % stale_id, follow_redirects=True)
check("seller can re-confirm a hidden copy",
      b"listed again" in r.data)
with appmod.app.app_context():
    db = appmod.get_db()
    row = db.execute("SELECT status, last_checked FROM listings"
                     " WHERE id = ?", (stale_id,)).fetchone()
    check("re-confirmed copy is available again",
          row["status"] == "available")
    check("re-confirmed copy has today's date",
          row["last_checked"] == today)

# A hidden copy does not show on its book page.
r = client.get("/book/9780357424377")
check("hidden copy is not on the book page",
      b"1 copy listed" not in r.data
      and b"No copies listed yet" in r.data)

print("\n%d checks passed." % PASSED)
