"""ISBN lookup for Verified Textbooks.

Every book on this site is checked against the Open Library API
(free, no key needed) before it can be listed. The ISBN has to
resolve to a real book, with a real title, author and edition.
If it does not resolve, the listing is blocked — no exceptions.

    https://openlibrary.org/isbn/{isbn}.json
    https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg

Only the standard library plus `requests` is used, and the SQL in
this project uses `?` placeholders throughout, so the same code can
move to Turso (libsql) later with only the connection changed.
"""

import re

import requests

OPEN_LIBRARY_ISBN_URL = "https://openlibrary.org/isbn/{isbn}.json"
OPEN_LIBRARY_COVER_URL = "https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg"
USER_AGENT = "VerifiedTextbooks/1.0 (verified college textbooks)"


def normalize_isbn(raw):
    """Clean an ISBN and return the 13-digit form, or None.

    Accepts ISBN-10 or ISBN-13, with or without hyphens and spaces.
    An ISBN-10 is converted to ISBN-13 (with a fresh check digit).
    Anything else returns None.
    """
    if not raw:
        return None
    digits = re.sub(r"[^0-9Xx]", "", str(raw)).upper()
    if len(digits) == 13 and digits.isdigit():
        if _isbn13_ok(digits):
            return digits
        return None
    if len(digits) == 10 and digits[:9].isdigit():
        if not _isbn10_ok(digits):
            return None
        body = "978" + digits[:9]
        return body + _isbn13_check(body)
    return None


def _isbn13_check(body12):
    total = 0
    for i, ch in enumerate(body12):
        total += int(ch) * (1 if i % 2 == 0 else 3)
    return str((10 - total % 10) % 10)


def _isbn13_ok(isbn13):
    return _isbn13_check(isbn13[:12]) == isbn13[12]


def _isbn10_ok(isbn10):
    total = 0
    for i, ch in enumerate(isbn10):
        value = 10 if ch == "X" else int(ch)
        total += value * (10 - i)
    return total % 11 == 0


def _edition_from_title(title):
    """Pull an edition like '2nd Edition' or '3rd Ed.' out of a title."""
    if not title:
        return ""
    match = re.search(r"\((\d+(?:st|nd|rd|th)\s+Edition[^)]*)\)", title,
                      re.IGNORECASE)
    if match:
        return match.group(1).strip()
    match = re.search(r",\s*(\d+(?:st|nd|rd|th)\s+Ed\.?)\s*$", title,
                      re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


def lookup_isbn(raw_isbn, session=None):
    """Look an ISBN up on Open Library.

    Returns a dict with isbn, title, authors, edition, publisher,
    publish_date and cover_url (or None for the cover when Open
    Library has no real cover image), or None when the ISBN does not
    resolve to a real book.
    """
    isbn = normalize_isbn(raw_isbn)
    if isbn is None:
        return None
    get = (session or requests).get
    try:
        resp = get(OPEN_LIBRARY_ISBN_URL.format(isbn=isbn),
                   headers={"User-Agent": USER_AGENT}, timeout=15)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    try:
        data = resp.json()
    except ValueError:
        return None
    title = (data.get("title") or "").strip()
    if not title:
        return None
    authors = []
    for entry in data.get("authors") or []:
        key = entry.get("key")
        if not key:
            continue
        try:
            aresp = get("https://openlibrary.org" + key + ".json",
                        headers={"User-Agent": USER_AGENT}, timeout=15)
            if aresp.status_code == 200:
                name = (aresp.json().get("name") or "").strip()
                if name:
                    authors.append(name)
        except requests.RequestException:
            continue
    publishers = data.get("publishers") or []
    edition = (data.get("edition_name") or "").strip()
    if not edition:
        edition = _edition_from_title(title)
    cover_url = None
    if data.get("covers"):
        # Only trust the cover when the image is a real picture, not
        # the tiny blank placeholder Open Library serves for missing
        # covers (43 bytes).
        try:
            cresp = get(OPEN_LIBRARY_COVER_URL.format(isbn=isbn),
                        headers={"User-Agent": USER_AGENT}, timeout=15)
            if cresp.status_code == 200 and len(cresp.content) > 1000:
                cover_url = OPEN_LIBRARY_COVER_URL.format(isbn=isbn)
        except requests.RequestException:
            cover_url = None
    return {
        "isbn": isbn,
        "title": title,
        "authors": ", ".join(authors),
        "edition": edition,
        "publisher": publishers[0] if publishers else "",
        "publish_date": (data.get("publish_date") or "").strip(),
        "cover_url": cover_url,
    }
