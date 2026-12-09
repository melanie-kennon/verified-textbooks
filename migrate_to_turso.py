"""Create the tables and seed the catalog in the Turso database.

Reads TURSO_DATABASE_URL and TURSO_AUTH_TOKEN from the environment
and runs the app's own init_db() against Turso, so the schema is
exactly the one the app uses. Safe to run again: the tables use
IF NOT EXISTS and it only seeds when the users table is empty.

Run it from a machine that has the two variables set (never put
the token in this file, on the command line, or in chat):

    TURSO_DATABASE_URL=libsql://... TURSO_AUTH_TOKEN=... \\
        python3 migrate_to_turso.py

On Render the app creates the tables itself on first boot when the
same two variables are set in the dashboard, so this script is
mostly for a first setup check from your own computer.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app as appmod  # noqa: E402
import db as dbmod  # noqa: E402

if not dbmod.using_turso():
    print("Set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN first.")
    print("See the README section 'The database (Turso)'.")
    sys.exit(2)

with appmod.app.app_context():
    appmod.init_db()
    db = appmod.get_db()
    books = db.execute("SELECT COUNT(*) FROM books").fetchone()[0]
    users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    print("Turso now has %d books and %d users." % (books, users))
