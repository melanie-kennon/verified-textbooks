"""Seed catalog for Verified Textbooks.

Every book below is real. Each ISBN was looked up live on Open
Library (https://openlibrary.org/isbn/{isbn}.json) on Dec 9, 2026
and checked for title, authors, publisher, publish date and cover
before it went in here. No fake books, no fake copies, no fake
sellers, no fake prices.

These are common books for courses at Forsyth Technical Community
College in Winston-Salem, NC — the school Melanie goes to. Each
book starts with NO copies listed: the page says "No copies listed
yet — be the first to list this book." A copy only shows up when a
real person lists their real book, and only after the ISBN check
passes.

Fields per book: isbn, title, authors, edition, publisher,
publish_date, cover_url (None when Open Library has no real cover
image), course_code, school.
"""

SCHOOL = "Forsyth Technical Community College"

# Cover images come from Open Library's cover service. Two books
# below have no real cover image on Open Library, so cover_url is
# None and the page says so instead of showing a wrong picture.
CATALOG = [
    {
        "isbn": "9780134610610",
        "title": "Swift Programming: The Big Nerd Ranch Guide",
        "authors": "Matthew Mathias, John Gallagher",
        "edition": "2nd Edition",
        "publisher": "Big Nerd Ranch",
        "publish_date": "Dec 08, 2016",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9780134610610-M.jpg",
        "course_code": "CSC-118",
        "school": SCHOOL,
    },
    {
        "isbn": "9780393631678",
        "title": '"They Say / I Say"',
        "authors": "Gerald Graff, Cathy Birkenstein",
        "edition": "5th Edition",
        "publisher": "W. W. Norton & Company",
        "publish_date": "2018",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9780393631678-M.jpg",
        "course_code": "ENG-111",
        "school": SCHOOL,
    },
    {
        "isbn": "9780393655803",
        "title": "The Norton Field Guide to Writing",
        "authors": "Richard Bullock, Maureen Daly Goggin, Francine Weinberg",
        "edition": "Fifth edition",
        "publisher": "W. W. Norton & Company",
        "publish_date": "2019",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9780393655803-M.jpg",
        "course_code": "ENG-111",
        "school": SCHOOL,
    },
    {
        "isbn": "9780357108291",
        "title": "A+ Guide to IT Technical Support",
        "authors": "Jean Andrews, Joy Dark, Jill West",
        "edition": "11th Edition",
        "publisher": "Cengage Learning",
        "publish_date": "2019",
        "cover_url": None,
        "course_code": "CTS-120, CTS-220",
        "school": SCHOOL,
    },
    {
        "isbn": "9781337627900",
        "title": "Database Systems: Design, Implementation, & Management",
        "authors": "Carlos Coronel, Steven Morris",
        "edition": "13th Edition",
        "publisher": "Cengage Learning",
        "publish_date": "Jan 01, 2018",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9781337627900-M.jpg",
        "course_code": "DBA-110",
        "school": SCHOOL,
    },
    {
        "isbn": "9780357424377",
        "title": "CompTIA Security+ Guide to Network Security Fundamentals",
        "authors": "Mark Ciampa",
        "edition": "7th Edition",
        "publisher": "Cengage Learning",
        "publish_date": "2021",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9780357424377-M.jpg",
        "course_code": "SEC-110",
        "school": SCHOOL,
    },
    {
        "isbn": "9781337102063",
        "title": "Principles of Information Security",
        "authors": "Michael E. Whitman, Herbert J. Mattord",
        "edition": "6th Edition",
        "publisher": "Cengage Learning",
        "publish_date": "Mar 13, 2017",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9781337102063-M.jpg",
        "course_code": "SEC-110",
        "school": SCHOOL,
    },
    {
        "isbn": "9780357508138",
        "title": "CompTIA Network+ Guide to Networks",
        "authors": "Jill West",
        "edition": "9th Edition",
        "publisher": "Cengage Learning",
        "publish_date": "Jul 05, 2021",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9780357508138-M.jpg",
        "course_code": "CTI-120",
        "school": SCHOOL,
    },
    {
        "isbn": "9781590282755",
        "title": "Python Programming: An Introduction to Computer Science",
        "authors": "John M. Zelle",
        "edition": "3rd Edition",
        "publisher": "Franklin, Beedle & Associates",
        "publish_date": "Aug 08, 2016",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9781590282755-M.jpg",
        "course_code": "CSC-121",
        "school": SCHOOL,
    },
    {
        "isbn": "9781285868653",
        "title": "MCSA Guide to Installing and Configuring Windows Server 2012/R2, Exam 70-410",
        "authors": "Greg Tomsho",
        "edition": "",
        "publisher": "Cengage Learning",
        "publish_date": "2014",
        "cover_url": "https://covers.openlibrary.org/b/isbn/9781285868653-M.jpg",
        "course_code": "NOS-230",
        "school": SCHOOL,
    },
]
