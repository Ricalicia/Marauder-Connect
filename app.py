import sqlite3
from datetime import datetime
from flask import Flask, render_template, request

app = Flask(__name__)
DB = "marauder.db"


@app.template_filter("initials")
def initials(name):
    # First letter of each word, up to 3: "Praise in Motion" -> "PIM"
    return "".join(w[0] for w in name.split()[:3]).upper()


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

    if conn.execute("SELECT COUNT(*) FROM Organization").fetchone()[0] == 0:
        conn.executemany("""
            INSERT INTO Organization
            (name, category, description, meeting_time, location, contact_email, member_count, instagram)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", [
            # Real CSU organizations (verify details with each org)
            ("Illmatic Expression", "Arts", "A creative space to express yourself through poetry, stories, songs, and more.", None, None, None, 15, "illmaticexpression"),
            ("CSU ACM Student Chapter", "Academic", "Central State's chapter of the Association for Computing Machinery, exploring a wide range of computer science topics.", None, None, None, 25, "csu_acm_1887"),
            ("HCASC Trivia Team", "Academic", "Central State's trivia team competing in the Honda Campus All-Star Challenge.", None, None, None, 10, "the_hcasc"),
            ("Praise in Motion", "Arts", "A Christian praise dance organization that also hosts Bible study and events to help you grow in your relationship with God.", None, None, None, 20, "praise.inmotion"),
            # Sample organizations (placeholder data for demo)
            ("Math Society", "Academic", "Problem-solving nights and tutoring.", "Wed 5 PM", "Math Bldg 204", "math@centralstate.edu", 12, None),
            ("Caribbean Student Association", "Cultural", "Celebrating Caribbean culture on campus.", "Fri 6 PM", "Student Center", "csa@centralstate.edu", 18, None),
            ("Environmental Action Club", "Service", "Campus cleanups and sustainability projects.", "Sat 10 AM", "Ag Building", "green@centralstate.edu", 14, None),
            ("Chess Club", "Recreation", "Casual games and tournaments, all levels.", "Tue 8 PM", "Student Center", "chess@centralstate.edu", 8, None),
        ])

    if conn.execute("SELECT COUNT(*) FROM Event").fetchone()[0] == 0:
        # Look up org IDs by name so events always link to the right org
        ids = {r["name"]: r["org_id"] for r in conn.execute("SELECT org_id, name FROM Organization")}
        conn.executemany("""
            INSERT INTO Event (org_id, title, description, event_date, start_time, location)
            VALUES (?, ?, ?, ?, ?, ?)""", [
            (ids["Math Society"], "Finals Study Jam", "Group study and free tutoring before exams. Snacks provided.", "2026-12-08", "5:00 PM", "Math Bldg 204"),
            (ids["Chess Club"], "Finals Week Blitz Tournament", "Quick games to de-stress before exams.", "2026-12-09", "8:00 PM", "Student Center"),
            (ids["Caribbean Student Association"], "Caribbean Food Fest", "Taste dishes from across the islands.", "2026-12-11", "5:00 PM", "Student Center"),
            (ids["Environmental Action Club"], "Campus Cleanup", "Gloves and bags provided. Meet at the Ag Building.", "2026-12-12", "10:00 AM", "Ag Building"),
        ])

    conn.commit()
    conn.close()


@app.route("/")
def directory():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    sort = request.args.get("sort", "small")
    sql = "SELECT * FROM Organization WHERE 1=1"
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
        "SELECT * FROM Organization WHERE member_count < 20 ORDER BY RANDOM() LIMIT 3"
    ).fetchall()
    conn.close()

    return render_template("directory.html", orgs=orgs, q=q,
                           category=category, categories=categories,
                           spotlight=spotlight, sort=sort, active="orgs")


@app.route("/events")
def events():
    selected = request.args.get("org", "")
    sql = """
        SELECT Event.*, Organization.name AS org_name, Organization.category
        FROM Event
        JOIN Organization ON Event.org_id = Organization.org_id
        WHERE Event.event_date >= date('now')
    """
    params = []
    if selected:
        sql += " AND Event.org_id = ?"
        params.append(selected)
    sql += " ORDER BY Event.event_date, Event.start_time"

    conn = get_db()
    event_rows = []
    for row in conn.execute(sql, params).fetchall():
        e = dict(row)
        # Turn "2026-12-08" into "Tue, Dec 8" for display
        d = datetime.strptime(e["event_date"], "%Y-%m-%d")
        e["pretty_date"] = f"{d:%a, %b} {d.day}"
        event_rows.append(e)
    orgs = conn.execute("SELECT org_id, name FROM Organization ORDER BY name").fetchall()
    conn.close()

    return render_template("events.html", events=event_rows, orgs=orgs,
                           selected=selected, active="events")


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
