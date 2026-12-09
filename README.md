# Verified Textbooks

A marketplace for used college textbooks where the **book** is
verified first, so nobody buys the wrong edition or a fake.

Finding a real used textbook used to mean the college bookstore or
Amazon — and even then you could end up with the wrong edition.
Every book here is checked by its ISBN number before it can be
listed, and every listing is checked again every day, so sold and
gone books come off the list.

Built by Melanie Kennon.

## The rules

- **Anyone can sell.** The seller does NOT have to be a student.
  The BOOK is what gets verified (ISBN check). Never invent a
  seller, a listing, or a price.
- **No fake listings.** The catalog starts empty of copies: every
  book says "No copies listed yet — be the first to list this
  book." A copy only shows up when a real person lists their real
  book, and only after the ISBN check passes.
- **Verified only.** There is no unverified listing state. A
  listing that cannot be verified does not show up at all.
- **Real print books.** This site is for real books you can hold
  in your hand, not digital-only copies.
- **Plain, simple language.** No corporate talk anywhere in the
  app.

## How verification works

1. **The ISBN is checked.** The seller types the ISBN from the
   back of the book. The app looks it up live on Open Library
   (free, no key: `https://openlibrary.org/isbn/{isbn}.json`) and
   checks the title, author, edition and cover. If the ISBN does
   not resolve to a real book, the listing is blocked.
2. **The seller is a real person.** Every seller signs up with a
   real name and a verified email before they can list.
3. **The photo is the real book.** The seller adds a photo of the
   actual copy they are selling, not a stock photo.
4. **Listings are checked every day** (`check_listings.py`). A
   copy the seller has not confirmed in 30 days is hidden until
   they confirm it again. The ISBN is also looked up again — if
   it no longer resolves, the copies are hidden.
5. **Report a problem.** Every listing has a report button, and
   every report shows up on the admin page.

## What it costs

The buyer pays the book price plus a **$5 flat site fee** per sale.
The seller gets the full book price. The fee is one number in
`config.py` — `SITE_FEE_DOLLARS = 5` — and changing it changes
every order total, the pay page, and the fee shown on every
listing.

## What is inside

- **Find a Book** — search by title, author, ISBN, course code or
  school. Filter by course, school, condition and max price. Sort
  by price, title or newest. Only verified books show up.
- **Book pages** — verified badge, ISBN, edition, author,
  publisher, cover image, course and school, "Verified on" and
  "Last checked" dates, and the copies for sale. With no copies
  it says "No copies listed yet — be the first to list this
  book."
- **Listing pages** — the cover, a photo of the actual copy,
  condition, price, seller info, verified/last-checked dates,
  and the total (price + $5 fee) up front.
- **List a Book** — type the ISBN, the app fills in the title,
  author, edition and cover from Open Library, you check it is
  really your book, then add a photo, condition, price, school
  and course.
- **Buy & pay** — the order shows the book price, the $5 fee and
  the total separately. Payment goes through the Stripe link in
  `config.py` (`STRIPE_PAYMENT_LINK`, empty for now — while it
  is empty the pay page says payment setup is in progress and the
  order is still saved). Admin marks an order paid or complete;
  the buyer can cancel and the copy is listed again.
- **My Listings** — confirm a copy is still available (this is
  what keeps it from going stale).
- **My Orders** — buyers see their orders, sellers see their
  sales. Nobody sees anyone else's orders.
- **Report a problem** — on every listing.
- **Admin page** — all orders, reports, users, hidden listings,
  check history, and a "Run daily check now" button.
- **robots.txt and sitemap.xml** — served by the app.

## The catalog

10 real books for courses at Forsyth Technical Community College
in Winston-Salem, NC. Each ISBN was looked up live on Open
Library on Dec 9, 2026 and checked for title, authors, publisher,
publish date and cover before it went in. See
`catalog_seed_data.py`.

| Course | Book | ISBN |
| ------ | ---- | ---- |
| CSC-118 | Swift Programming: The Big Nerd Ranch Guide, 2nd Edition | 9780134610610 |
| ENG-111 | "They Say / I Say", 5th Edition | 9780393631678 |
| ENG-111 | The Norton Field Guide to Writing, Fifth edition | 9780393655803 |
| CTS-120, CTS-220 | A+ Guide to IT Technical Support, 11th Edition | 9780357108291 |
| DBA-110 | Database Systems: Design, Implementation, & Management, 13th Edition | 9781337627900 |
| SEC-110 | CompTIA Security+ Guide to Network Security Fundamentals, 7th Edition | 9780357424377 |
| SEC-110 | Principles of Information Security, 6th Edition | 9781337102063 |
| CTI-120 | CompTIA Network+ Guide to Networks, 9th Edition | 9780357508138 |
| CSC-121 | Python Programming: An Introduction to Computer Science, 3rd Edition | 9781590282755 |
| NOS-230 | MCSA Guide to Installing and Configuring Windows Server 2012/R2, Exam 70-410 | 9781285868653 |

One book has no real cover image on Open Library (the A+ Guide),
so its page says so instead of showing a wrong picture. The Swift
book uses the 2nd edition, which does have a cover.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Open http://127.0.0.1:5000.

Demo logins (seeded on first run):

- Admin: `admin@verifiedtextbooks.com` / `admin123`
- Buyer: `buyer@verifiedtextbooks.com` / `buyer123`

New accounts verify their email by opening the verification link
shown after sign-up. (There is no mail server wired up yet — the
link is shown on screen. Wire real email sending before this goes
live for strangers.)

## Daily checker

```bash
python3 check_listings.py
```

Run it every day with cron (on a Mac, `crontab -e`):

```
0 8 * * * cd /path/to/verified-textbooks && /path/to/.venv/bin/python check_listings.py
```

Runs are written to `listing_check.log` and to the
`listing_checks` table, shown on the admin page.

## Tests

```bash
.venv/bin/python test_app.py
.venv/bin/python test_check_listings.py
.venv/bin/python test_db.py
.venv/bin/python test_turso_path.py
```

The tests use a throwaway database and a stubbed ISBN lookup, so
they never touch the live site or the real Open Library. The first
two run against local SQLite; `test_db.py` checks the connection
layer itself, and `test_turso_path.py` runs the whole app through
the real libsql client against a throwaway local file, to prove
the Turso path works end to end.

## The database (Turso)

The app keeps its books, listings, orders and users in a Turso
database, so nothing resets when the site restarts or redeploys.
Turso is SQLite-compatible, so all the SQL stayed the same — only
the connection changed (see `db.py`).

- Database: `verified-textbooks`, AWS US East (Virginia), free
  plan, $0 a month.
- Database URL:
  `libsql://verified-textbooks-melanie-kennon.aws-us-east-1.turso.io`
- The app talks to Turso with the official `libsql` Python client
  (`pip install libsql`). When the two variables below are set,
  the app uses Turso; when they are missing it falls back to the
  local SQLite file, so local development works with nothing set.

Set these two in the Render dashboard (Environment):

- `TURSO_DATABASE_URL` — the URL above.
- `TURSO_AUTH_TOKEN` — a database token, Read & Write, never
  expiring. The token is secret: it is never in this repo, never
  in `render.yaml` (that file only says `sync: false` for it, so
  Render never overwrites the dashboard value), and never in chat.

To create the tables and seed the catalog in Turso from your own
computer, with the two variables set in your shell:

```bash
python3 migrate_to_turso.py
```

The admin page says which database the live app is using
("Turso (live database)" or "Local SQLite file"), so you can see
at a glance that the switch worked.

## Deploy

Live at https://verified-textbooks.onrender.com (Render free web
service, `gunicorn app:app`, auto-deploys on every push). After a
deploy, add the two Turso variables above in the Render
dashboard or the app falls back to its throwaway local SQLite
file — the site still works, but listings would not survive a
restart. The admin page shows which database is in use.

Built by Melanie Kennon.
