"""Daily listing check for Verified Textbooks.

Every day this script looks at every copy listed on the site and
keeps the list honest:

- a listing the seller has not confirmed in 30 days is hidden until
  the seller confirms it is still available. The seller confirms
  from "My Listings" and the copy shows up again right away.
- the book's ISBN is looked up again on Open Library. If the ISBN
  no longer resolves to a real book, the copies of that book are
  hidden and the problem is written to the log.
- nothing is ever deleted. Hidden listings come back as soon as the
  seller confirms them, or the admin fixes the book.
- if Open Library cannot be reached, nothing is hidden for that
  reason — the problem is written to the log instead, and the check
  tries again tomorrow.

Run it by hand with:  python3 check_listings.py
Run it every day with cron (see the README), or press the
"Run daily check now" button on the admin page in the app.

The tests in test_check_listings.py use a small throwaway database
and a fake ISBN lookup, so they never touch the live site or the
real Open Library.
"""

import datetime
import os

import config
import db as dbmod
import isbn_lookup

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "verifiedtextbooks.db")
LOG_PATH = os.path.join(BASE_DIR, "listing_check.log")

STALE_AFTER_DAYS = config.STALE_AFTER_DAYS


def _log(line):
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    with open(LOG_PATH, "a") as f:
        f.write(stamp + " " + line + "\n")


def _ensure_db(db_path=None):
    """Make sure the tables exist (the app normally creates them on
    its first run; the checker must not crash if it runs first).

    Uses the same database as the app: Turso when it is configured,
    otherwise the local file at db_path (or the default file).
    """
    db = dbmod.connect(db_path)
    try:
        db.execute("SELECT 1 FROM listings LIMIT 1")
        return
    except Exception:
        pass
    finally:
        db.close()
    import app as appmod
    if db_path is not None:
        appmod.DB_PATH = db_path
    with appmod.app.app_context():
        appmod.init_db()


def run_check(db_path=None, lookup=None):
    """Check every listing once. Returns a dict of counts.

    db_path is the local SQLite file to check. Leave it out to
    check the same database the app uses (Turso when configured).
    """
    lookup = lookup or isbn_lookup.lookup_isbn
    _ensure_db(db_path)
    db = dbmod.connect(db_path)
    today = datetime.date.today()
    stale_date = (today - datetime.timedelta(days=STALE_AFTER_DAYS)
                  ).isoformat()
    checked = 0
    hidden = 0
    ok = 0
    notes = []

    listings = db.execute(
        "SELECT l.*, b.isbn, b.title FROM listings l"
        " JOIN books b ON b.id = l.book_id"
        " WHERE l.status IN ('available', 'hidden')").fetchall()
    checked_books = {}
    for row in listings:
        checked += 1
        # Stale: seller has not confirmed the copy in 30 days.
        if row["last_checked"] <= stale_date:
            if row["status"] != "hidden":
                db.execute(
                    "UPDATE listings SET status = 'hidden',"
                    " missed_checks = missed_checks + 1 WHERE id = ?",
                    (row["id"],))
                hidden += 1
                _log("HIDE stale listing %d (%s): last confirmed %s"
                     % (row["id"], row["title"], row["last_checked"]))
            continue
        # Fresh: re-check the ISBN once per book, not once per copy.
        isbn = row["isbn"]
        if isbn not in checked_books:
            try:
                found = lookup(isbn)
            except Exception as exc:  # network trouble: change nothing
                found = "error"
                notes.append("Open Library could not be reached for "
                             "ISBN " + isbn + " (" + str(exc) + ")")
                _log("SKIP ISBN %s: lookup failed (%s)" % (isbn, exc))
            checked_books[isbn] = found
        found = checked_books[isbn]
        if found == "error":
            ok += 1
            continue
        if found is None:
            if row["status"] != "hidden":
                db.execute(
                    "UPDATE listings SET status = 'hidden',"
                    " missed_checks = missed_checks + 1 WHERE id = ?",
                    (row["id"],))
                hidden += 1
                _log("HIDE listing %d (%s): ISBN %s no longer resolves"
                     % (row["id"], row["title"], isbn))
            continue
        ok += 1
        db.execute("UPDATE books SET last_checked = ? WHERE isbn = ?",
                   (today.isoformat(), isbn))

    note = "; ".join(notes) if notes else ""
    db.execute(
        "INSERT INTO listing_checks (checked_at, checked, hidden,"
        " reactivated, note) VALUES (datetime('now'), ?, ?, 0, ?)",
        (checked, hidden, note))
    db.commit()
    db.close()
    _log("CHECK done: %d checked, %d hidden, %d ok%s"
         % (checked, hidden, ok, (" — " + note) if note else ""))
    return {"checked": checked, "hidden": hidden, "ok": ok,
            "note": note}


if __name__ == "__main__":
    result = run_check()
    print("Checked %(checked)d listings, hid %(hidden)d stale ones,"
          " %(ok)d fine." % result)
    if result["note"]:
        print("Note:", result["note"])
