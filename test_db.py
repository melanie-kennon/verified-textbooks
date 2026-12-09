"""Tests for db.py. Run with: python3 test_db.py

Checks that the local SQLite path and the Turso (libsql) path look
the same to the app: rows read by column name or by position,
cursors you can loop over, executescript, lastrowid, commit, and
the date functions the app uses. The Turso side here talks to a
throwaway local file through the real libsql client — it never
touches the live Turso database.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import db as dbmod  # noqa: E402

PASSED = 0


def check(name, ok):
    global PASSED
    assert ok, name
    PASSED += 1
    print("ok -", name)


def _missing_column_raises(conn):
    row = conn.execute("SELECT * FROM t WHERE id = ?", (1,)).fetchone()
    try:
        row["nope"]
    except IndexError:
        return True
    return False


# 1. No env vars: local SQLite.
os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)
check("no env vars means not Turso", dbmod.using_turso() is False)
check("no env vars means no settings", dbmod.turso_settings() is None)

local_path = "/tmp/test_db_local.db"
if os.path.exists(local_path):
    os.remove(local_path)
conn = dbmod.connect(local_path)
conn.executescript("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                   " name TEXT, price INTEGER);")
cur = conn.execute("INSERT INTO t (name, price) VALUES (?, ?)",
                   ("alpha", 10))
check("local insert lastrowid is 1", cur.lastrowid == 1)
conn.commit()
row = conn.execute("SELECT * FROM t WHERE id = ?", (1,)).fetchone()
check("local row reads by name", row["name"] == "alpha")
check("local row reads by index", row[0] == 1)
check("local row keys()", row.keys() == ["id", "name", "price"])
check("local date('now') works",
      conn.execute("SELECT date('now')").fetchone()[0] != "")
check("local datetime('now') works",
      conn.execute("SELECT datetime('now')").fetchone()[0] != "")
conn.execute("INSERT INTO t (name, price) VALUES ('beta', 20)")
conn.commit()
names = [r["name"] for r in conn.execute("SELECT name FROM t ORDER BY id")]
check("local cursor loops and reads by name", names == ["alpha", "beta"])
check("local fetchall reads by name",
      [r["price"] for r in conn.execute(
          "SELECT price FROM t ORDER BY id").fetchall()] == [10, 20])
conn.close()
os.remove(local_path)

# 2. Only the URL, no token: still local (both are needed).
os.environ["TURSO_DATABASE_URL"] = "/tmp/never-created.db"
check("URL without token is still local", dbmod.using_turso() is False)
os.environ.pop("TURSO_DATABASE_URL", None)

# 3. Both env vars set, pointing at a throwaway local file: the
# libsql path. The file ignores the dummy token.
turso_path = "/tmp/test_db_turso.db"
if os.path.exists(turso_path):
    os.remove(turso_path)
os.environ["TURSO_DATABASE_URL"] = turso_path
os.environ["TURSO_AUTH_TOKEN"] = "test-token"
check("both env vars mean Turso", dbmod.using_turso() is True)
check("settings give back the URL and token",
      dbmod.turso_settings() == (turso_path, "test-token"))

conn = dbmod.connect()
conn.executescript("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                   " name TEXT, price INTEGER);")
cur = conn.execute("INSERT INTO t (name, price) VALUES (?, ?)",
                   ("alpha", 10))
check("libsql insert lastrowid is 1", cur.lastrowid == 1)
conn.commit()
row = conn.execute("SELECT * FROM t WHERE id = ?", (1,)).fetchone()
check("libsql row reads by name", row["name"] == "alpha")
check("libsql row reads by index", row[0] == 1)
check("libsql row keys()", row.keys() == ["id", "name", "price"])
check("libsql date('now') works",
      conn.execute("SELECT date('now')").fetchone()[0] != "")
check("libsql datetime('now') works",
      conn.execute("SELECT datetime('now')").fetchone()[0] != "")
check("libsql date math works",
      conn.execute("SELECT date('2026-12-09', '+30 days')")
      .fetchone()[0] == "2027-01-08")
conn.execute("INSERT INTO t (name, price) VALUES ('beta', 20)")
conn.commit()
names = [r["name"] for r in conn.execute("SELECT name FROM t ORDER BY id")]
check("libsql cursor loops and reads by name", names == ["alpha", "beta"])
check("libsql fetchall reads by name",
      [r["price"] for r in conn.execute(
          "SELECT price FROM t ORDER BY id").fetchall()] == [10, 20])
check("libsql missing column raises IndexError",
      _missing_column_raises(conn))
conn.close()

# 4. The same file opens again through the plain libsql client, so
# the data the app wrote is really in the file.
import libsql  # noqa: E402

raw = libsql.connect(turso_path)
check("raw libsql sees the app's rows",
      raw.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 2)
raw.close()

os.environ.pop("TURSO_DATABASE_URL", None)
os.environ.pop("TURSO_AUTH_TOKEN", None)
os.remove(turso_path)
check("env vars cleaned up", dbmod.using_turso() is False)


print("\n%d checks passed." % PASSED)
