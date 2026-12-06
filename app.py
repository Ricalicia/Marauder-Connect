import os
import re
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# Signs the session cookie so users can't fake being logged in.
# In a real deployment, set MARAUDER_SECRET to a long random value.
app.secret_key = os.environ.get("MARAUDER_SECRET", "dev-only-change-me")
# Keep the database next to app.py, wherever the app is run from
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "marauder.db")

# Password for the demo rep accounts created with the sample data
DEMO_REP_PASSWORD = "marauder123"


# ---------- Template helpers ----------

@app.template_filter("initials")
def initials(name):
    # First letter of each word, up to 3: "Praise in Motion" -> "PIM"
    # A name ending in an abbreviation uses it: "Marauder Activity Board (MAB)" -> "MAB"
    # A one-word name keeps up to 4 letters: "FCLA" -> "FCLA"
    match = re.search(r"\(([A-Za-z]{2,4})\)\s*$", name)
    if match:
        return match.group(1).upper()
    words = name.split()
    if len(words) == 1:
        return words[0][:4].upper()
    return "".join(w[0] for w in words[:3]).upper()


def pretty_date(value):
    # "2026-12-08" -> "Tue, Dec 8"
    d = datetime.strptime(value, "%Y-%m-%d")
    return f"{d:%a, %b} {d.day}"


def pretty_time(value):
    # "18:00" -> "6:00 PM"
    if not value:
        return ""
    t = datetime.strptime(value, "%H:%M")
    return t.strftime("%I:%M %p").lstrip("0")


def slugify(name):
    # "Chess Club" -> "chess-club" (used for demo rep emails)
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# ---------- Database ----------

# Orgs loaded into the database. New rows here are added on the next start.
# Orgs that were removed from the list above. They are deleted on the next start,
# along with their events, follows, and demo rep account.
RETIRED_ORGS = ["Caribbean Student Association"]  # replaced by the real ISO

SEED_ORGS = [
    # Real CSU organizations (verify details with each org)
    ("Illmatic Expression", "Arts", "A creative space to express yourself through poetry, stories, songs, and more.", None, None, None, 15, "illmaticexpression"),
    ("CSU ACM Student Chapter", "Academic", "Central State's chapter of the Association for Computing Machinery, exploring a wide range of computer science topics.", None, None, None, 25, "csu_acm_1887"),
    ("HCASC Trivia Team", "Academic", "Central State's trivia team competing in the Honda Campus All-Star Challenge.", None, None, None, 10, "the_hcasc"),
    ("Praise in Motion", "Arts", "A Christian praise dance organization that also hosts Bible study and events to help you grow in your relationship with God.", None, None, None, 20, "praise.inmotion"),
    ("Family, Community & Leadership in Action (FCLA)", "Service", "A community service organization building family, community, and leadership through action.", None, None, None, 15, "fcla_centralstate"),
    ("International Student Organization (ISO)", "Cultural", "Supports international students and celebrates cultures from around the world at Central State.", None, None, None, 25, "cstate_iso"),
    ("Marauder Activity Board (MAB)", "Leadership", "Plans and hosts events and activities on campus.", None, None, None, 30, "mab_csu"),
    # Sample organizations (placeholder data for demo)
    ("Math Society", "Academic", "Problem-solving nights and tutoring.", "Wed 5 PM", "Math Bldg 204", "math@centralstate.edu", 12, None),
    ("Environmental Action Club", "Service", "Campus cleanups and sustainability projects.", "Sat 10 AM", "Ag Building", "green@centralstate.edu", 14, None),
    ("Chess Club", "Recreation", "Casual games and tournaments, all levels.", "Tue 8 PM", "Student Center", "chess@centralstate.edu", 8, None),
]


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
    CREATE TABLE IF NOT EXISTS Organization (
        org_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        category TEXT NOT NULL,
        description TEXT,
        meeting_time TEXT,
        location TEXT,
        contact_email TEXT,
        member_count INTEGER DEFAULT 0,
        instagram TEXT
    )
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS Event (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        event_date TEXT NOT NULL,
        start_time TEXT,
        location TEXT,
        FOREIGN KEY (org_id) REFERENCES Organization(org_id) ON DELETE CASCADE
    )
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS User (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('student', 'rep')),
        org_id INTEGER,
        FOREIGN KEY (org_id) REFERENCES Organization(org_id) ON DELETE SET NULL
    )
    """)
    conn.execute("""
    CREATE TABLE IF NOT EXISTS Follow (
        user_id INTEGER NOT NULL,
        org_id INTEGER NOT NULL,
        PRIMARY KEY (user_id, org_id),
        FOREIGN KEY (user_id) REFERENCES User(user_id) ON DELETE CASCADE,
        FOREIGN KEY (org_id) REFERENCES Organization(org_id) ON DELETE CASCADE
    )
    """)

    # Honors extension: counts how often each club is featured
    conn.execute("""
    CREATE TABLE IF NOT EXISTS Visibility (
        org_id INTEGER PRIMARY KEY,
        spotlight_views INTEGER NOT NULL DEFAULT 0,
        discover_picks INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY (org_id) REFERENCES Organization(org_id) ON DELETE CASCADE
    )
    """)

    # Adds any club from SEED_ORGS that isn't in the database yet.
    # INSERT OR IGNORE skips names that already exist, so existing clubs,
    # accounts, follows, and rep edits are never overwritten.
    conn.executemany("""
        INSERT OR IGNORE INTO Organization
        (name, category, description, meeting_time, location, contact_email, member_count, instagram)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", SEED_ORGS)

    for name in RETIRED_ORGS:
        conn.execute("DELETE FROM User WHERE role = 'rep' AND email = ?", (f"{slugify(name)}@rep.demo",))
        conn.execute("DELETE FROM Organization WHERE name = ?", (name,))  # events, follows cascade

    ids = {r["name"]: r["org_id"] for r in conn.execute("SELECT org_id, name FROM Organization")}

    if conn.execute("SELECT COUNT(*) FROM Event").fetchone()[0] == 0:
        # Times are stored as 24-hour "HH:MM" so they sort correctly
        conn.executemany("""
            INSERT INTO Event (org_id, title, description, event_date, start_time, location)
            VALUES (?, ?, ?, ?, ?, ?)""", [
            (ids["Math Society"], "Finals Study Jam", "Group study and free tutoring before exams. Snacks provided.", "2026-12-08", "17:00", "Math Bldg 204"),
            (ids["Chess Club"], "Finals Week Blitz Tournament", "Quick games to de-stress before exams.", "2026-12-09", "20:00", "Student Center"),
            (ids["Environmental Action Club"], "Campus Cleanup", "Gloves and bags provided. Meet at the Ag Building.", "2026-12-12", "10:00", "Ag Building"),
        ])

    # One demo rep account per organization, e.g. chess-club@rep.demo
    existing = {r["email"] for r in conn.execute("SELECT email FROM User WHERE role = 'rep'")}
    missing = [(name, org_id) for name, org_id in ids.items()
               if f"{slugify(name)}@rep.demo" not in existing]
    if missing:
        demo_hash = generate_password_hash(DEMO_REP_PASSWORD)
        conn.executemany(
            "INSERT OR IGNORE INTO User (name, email, password_hash, role, org_id) VALUES (?, ?, ?, 'rep', ?)",
            [(f"{name} Rep", f"{slugify(name)}@rep.demo", demo_hash, org_id) for name, org_id in missing])

    conn.commit()
    conn.close()


# ---------- Fair visibility (honors extension) ----------

SMALL_CLUB_LIMIT = 20  # clubs under this many members count as "small"


def record_visibility(conn, org_ids, column):
    # Adds 1 to a club's Spotlight or Discover count.
    # Only these two column names are allowed, so nothing else can reach the SQL.
    if column not in ("spotlight_views", "discover_picks"):
        raise ValueError("unknown visibility column")
    for org_id in org_ids:
        conn.execute("INSERT OR IGNORE INTO Visibility (org_id) VALUES (?)", (org_id,))
        conn.execute(f"UPDATE Visibility SET {column} = {column} + 1 WHERE org_id = ?", (org_id,))


# ---------- Login helpers ----------

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute("SELECT * FROM User WHERE user_id = ?", (uid,)).fetchone()
    conn.close()
    return user


@app.context_processor
def inject_user():
    # Makes "user" available in every template
    return {"user": current_user(), "small_limit": SMALL_CLUB_LIMIT}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def rep_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None or user["role"] != "rep" or user["org_id"] is None:
            abort(403)  # Forbidden: only reps can see this page
        return view(*args, **kwargs)
    return wrapped


# ---------- Public pages ----------

@app.route("/")
def directory():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    sort = request.args.get("sort", "small")
    sql = """
        SELECT Organization.*,
               (SELECT COUNT(*) FROM Follow WHERE Follow.org_id = Organization.org_id) AS followers
        FROM Organization WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (name LIKE ? OR description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND category = ?"
        params.append(category)
    # Smaller clubs come first by default so they get seen
    sort_options = {
        "small": "member_count ASC, name",
        "az": "name",
        "popular": "member_count DESC, name",
    }
    if sort not in sort_options:
        sort = "small"
    sql += " ORDER BY " + sort_options[sort]

    conn = get_db()
    orgs = conn.execute(sql, params).fetchall()
    categories = [r["category"] for r in conn.execute(
        "SELECT DISTINCT category FROM Organization ORDER BY category")]
    spotlight = conn.execute(
        "SELECT * FROM Organization WHERE member_count < ? ORDER BY RANDOM() LIMIT 3",
        (SMALL_CLUB_LIMIT,)).fetchall()
    if spotlight and not q and not category:
        # Spotlight is only shown on the plain home page, so only count it there
        record_visibility(conn, [o["org_id"] for o in spotlight], "spotlight_views")
        conn.commit()
    followed = set()
    if session.get("user_id"):
        followed = {r["org_id"] for r in conn.execute(
            "SELECT org_id FROM Follow WHERE user_id = ?", (session["user_id"],))}
    conn.close()

    return render_template("directory.html", orgs=orgs, q=q,
                           category=category, categories=categories,
                           spotlight=spotlight, sort=sort, followed=followed,
                           active="orgs")


def load_events(where="", params=()):
    sql = """
        SELECT Event.*, Organization.name AS org_name, Organization.category
        FROM Event
        JOIN Organization ON Event.org_id = Organization.org_id
        WHERE Event.event_date >= date('now')
    """ + where + " ORDER BY Event.event_date, Event.start_time"
    conn = get_db()
    rows = []
    for row in conn.execute(sql, params).fetchall():
        e = dict(row)
        e["pretty_date"] = pretty_date(e["event_date"])
        e["pretty_time"] = pretty_time(e["start_time"])
        rows.append(e)
    conn.close()
    return rows


@app.route("/events")
def events():
    selected = request.args.get("org", "")
    if selected:
        event_rows = load_events(" AND Event.org_id = ?", (selected,))
    else:
        event_rows = load_events()
    conn = get_db()
    orgs = conn.execute("SELECT org_id, name FROM Organization ORDER BY name").fetchall()
    conn.close()
    return render_template("events.html", events=event_rows, orgs=orgs,
                           selected=selected, active="events")


# ---------- Accounts ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        if not name or not email or len(password) < 6:
            flash("Please fill in every field. Passwords need at least 6 characters.")
            return render_template("register.html")
        conn = get_db()
        try:
            cur = conn.execute(
                "INSERT INTO User (name, email, password_hash, role) VALUES (?, ?, ?, 'student')",
                (name, email, generate_password_hash(password)))
            conn.commit()
        except sqlite3.IntegrityError:
            # The UNIQUE rule on email blocks duplicate accounts
            conn.close()
            flash("An account with that email already exists.")
            return render_template("register.html")
        session.clear()
        session["user_id"] = cur.lastrowid
        conn.close()
        flash(f"Welcome to MarauderConnect, {name}!")
        return redirect(url_for("directory"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        conn = get_db()
        user = conn.execute("SELECT * FROM User WHERE email = ?", (email,)).fetchone()
        conn.close()
        # Same message either way, so attackers can't tell which emails exist
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.")
            return render_template("login.html")
        session.clear()
        session["user_id"] = user["user_id"]
        flash(f"Welcome back, {user['name']}!")
        if user["role"] == "rep":
            return redirect(url_for("rep_dashboard"))
        next_page = request.args.get("next", "")
        # Only follow local paths, never another website
        if next_page.startswith("/") and not next_page.startswith("//"):
            return redirect(next_page)
        return redirect(url_for("directory"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You've been logged out.")
    return redirect(url_for("directory"))


# ---------- Follows ----------

@app.route("/follow/<int:org_id>", methods=["POST"])
@login_required
def toggle_follow(org_id):
    conn = get_db()
    exists = conn.execute("SELECT 1 FROM Follow WHERE user_id = ? AND org_id = ?",
                          (session["user_id"], org_id)).fetchone()
    if exists:
        conn.execute("DELETE FROM Follow WHERE user_id = ? AND org_id = ?",
                     (session["user_id"], org_id))
    else:
        conn.execute("INSERT INTO Follow (user_id, org_id) VALUES (?, ?)",
                     (session["user_id"], org_id))
    conn.commit()
    conn.close()
    return redirect(request.referrer or url_for("directory"))


@app.route("/following")
@login_required
def following():
    conn = get_db()
    orgs = conn.execute("""
        SELECT Organization.* FROM Organization
        JOIN Follow ON Follow.org_id = Organization.org_id
        WHERE Follow.user_id = ? ORDER BY Organization.name
    """, (session["user_id"],)).fetchall()
    conn.close()
    event_rows = load_events(
        " AND Event.org_id IN (SELECT org_id FROM Follow WHERE user_id = ?)",
        (session["user_id"],))
    return render_template("following.html", orgs=orgs, events=event_rows,
                           active="following")


# ---------- Rep dashboard ----------

@app.route("/rep", methods=["GET", "POST"])
@rep_required
def rep_dashboard():
    user = current_user()
    org_id = user["org_id"]  # Reps can only ever edit their own org
    conn = get_db()

    if request.method == "POST":
        form = request.form
        if form.get("action") == "update_org":
            try:
                members = max(0, int(form.get("member_count") or 0))
            except ValueError:
                members = 0
            instagram = form.get("instagram", "").strip().lstrip("@") or None
            conn.execute("""
                UPDATE Organization
                SET description = ?, category = ?, meeting_time = ?, location = ?,
                    contact_email = ?, instagram = ?, member_count = ?
                WHERE org_id = ?""",
                (form.get("description", "").strip(), form.get("category", "Academic"),
                 form.get("meeting_time", "").strip() or None,
                 form.get("location", "").strip() or None,
                 form.get("contact_email", "").strip() or None,
                 instagram, members, org_id))
            flash("Organization profile updated.")
        elif form.get("action") == "add_event":
            title = form.get("title", "").strip()
            event_date = form.get("event_date", "")
            if not title or not event_date:
                flash("Events need a title and a date.")
            else:
                conn.execute("""
                    INSERT INTO Event (org_id, title, description, event_date, start_time, location)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (org_id, title, form.get("description", "").strip(), event_date,
                     form.get("start_time") or None, form.get("location", "").strip() or None))
                flash("Event posted.")
        elif form.get("action") == "delete_event":
            # "AND org_id = ?" stops a rep from deleting another org's events
            conn.execute("DELETE FROM Event WHERE event_id = ? AND org_id = ?",
                         (form.get("event_id"), org_id))
            flash("Event deleted.")
        conn.commit()
        conn.close()
        return redirect(url_for("rep_dashboard"))

    org = conn.execute("SELECT * FROM Organization WHERE org_id = ?", (org_id,)).fetchone()
    followers = conn.execute("SELECT COUNT(*) FROM Follow WHERE org_id = ?", (org_id,)).fetchone()[0]
    categories = ["Academic", "Arts", "Cultural", "Leadership", "Recreation", "Service"]
    conn.close()
    org_events = load_events(" AND Event.org_id = ?", (org_id,))
    return render_template("rep.html", org=org, followers=followers, events=org_events,
                           categories=categories, active="rep")


# ---------- Honors extension pages ----------

@app.route("/discover")
def discover():
    # Picks a random small club the student isn't following yet
    conn = get_db()
    params = [SMALL_CLUB_LIMIT]
    sql = "SELECT * FROM Organization WHERE member_count < ?"
    if session.get("user_id"):
        sql += " AND org_id NOT IN (SELECT org_id FROM Follow WHERE user_id = ?)"
        params.append(session["user_id"])
    org = conn.execute(sql + " ORDER BY RANDOM() LIMIT 1", params).fetchone()
    if org is None:
        # Already following every small club: pick any small club
        org = conn.execute("SELECT * FROM Organization WHERE member_count < ? ORDER BY RANDOM() LIMIT 1",
                           (SMALL_CLUB_LIMIT,)).fetchone()
    if org is None:
        conn.close()
        flash("There are no small orgs to discover right now.")
        return redirect(url_for("directory"))
    record_visibility(conn, [org["org_id"]], "discover_picks")
    conn.commit()
    conn.close()
    flash(f"Meet {org['name']}! A smaller org worth checking out.")
    return redirect(url_for("directory") + f"#org-{org['org_id']}")


@app.route("/visibility")
def visibility():
    conn = get_db()
    clubs = conn.execute("""
        SELECT Organization.org_id, name, category, member_count,
               COALESCE(spotlight_views, 0) AS spotlight_views,
               COALESCE(discover_picks, 0) AS discover_picks
        FROM Organization LEFT JOIN Visibility ON Visibility.org_id = Organization.org_id
        ORDER BY member_count, name
    """).fetchall()
    top_small_first = conn.execute(
        "SELECT name, member_count FROM Organization ORDER BY member_count ASC, name LIMIT 3").fetchall()
    top_popular = conn.execute(
        "SELECT name, member_count FROM Organization ORDER BY member_count DESC, name LIMIT 3").fetchall()
    conn.close()

    small = [c for c in clubs if c["member_count"] < SMALL_CLUB_LIMIT]
    featured_total = sum(c["spotlight_views"] + c["discover_picks"] for c in clubs)
    featured_small = sum(c["spotlight_views"] + c["discover_picks"] for c in small)
    summary = {
        "clubs": len(clubs),
        "small": len(small),
        "small_pct": round(100 * len(small) / len(clubs)) if clubs else 0,
        "featured_total": featured_total,
        "featured_small_pct": round(100 * featured_small / featured_total) if featured_total else 0,
        "top_small_first_small": sum(1 for c in top_small_first if c["member_count"] < SMALL_CLUB_LIMIT),
        "top_popular_small": sum(1 for c in top_popular if c["member_count"] < SMALL_CLUB_LIMIT),
    }
    return render_template("visibility.html", clubs=clubs, summary=summary,
                           top_small_first=top_small_first, top_popular=top_popular,
                           limit=SMALL_CLUB_LIMIT, active="visibility")


@app.errorhandler(403)
def forbidden(_):
    return render_template("message.html", title="Not allowed",
                           message="Only organization representatives can view that page."), 403


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
