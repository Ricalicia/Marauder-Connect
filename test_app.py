"""Automated tests for MarauderConnect.

Run with:  python test_app.py
Each test uses a fresh temporary database, so your real marauder.db is never touched.
"""
import os
import sqlite3
import tempfile
import unittest

import app


class MarauderConnectTests(unittest.TestCase):

    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(self.db_path)
        app.DB = self.db_path          # point the app at a temporary database
        app.app.config["TESTING"] = True
        app.init_db()
        self.client = app.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    # ---- helpers ----
    def query_one(self, sql, args=()):
        db = sqlite3.connect(self.db_path)
        try:
            return db.execute(sql, args).fetchone()[0]
        finally:
            db.close()

    def org_id(self, name):
        return self.query_one("SELECT org_id FROM Organization WHERE name = ?", (name,))

    def sign_up(self, email="student@test.com", password="secret1"):
        return self.client.post("/register", data={"name": "Test Student", "email": email,
                                                   "password": password}, follow_redirects=True)

    def log_in(self, email, password):
        return self.client.post("/login", data={"email": email, "password": password},
                                follow_redirects=True)

    # ---- setup ----
    def test_restart_adds_new_clubs_without_losing_data(self):
        self.sign_up()
        self.client.post(f"/follow/{self.org_id('Chess Club')}")
        db = sqlite3.connect(self.db_path)
        try:
            db.execute("DELETE FROM Organization WHERE name = 'Marauder Activity Board (MAB)'")   # pretend MAB is new
            db.commit()
        finally:
            db.close()
        app.init_db()                                                  # app restarts
        self.assertEqual(self.query_one("SELECT COUNT(*) FROM Organization"), len(app.SEED_ORGS))
        self.assertEqual(self.query_one("SELECT COUNT(*) FROM Follow"), 1)
        self.assertEqual(self.query_one("SELECT COUNT(*) FROM User WHERE email = 'marauder-activity-board-mab@rep.demo'"), 1)
        self.assertEqual(self.query_one("SELECT COUNT(*) FROM Organization WHERE name = ?",
                                        (app.RETIRED_ORGS[0],)), 0)   # retired orgs stay gone
        app.init_db()                                                  # restarting again adds no duplicates
        self.assertEqual(self.query_one("SELECT COUNT(*) FROM Organization"), len(app.SEED_ORGS))

    # ---- public pages ----
    def test_pages_load(self):
        for url in ["/", "/events", "/login", "/register", "/?sort=az", "/?sort=popular"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_search_finds_club(self):
        page = self.client.get("/?q=chess").data
        self.assertIn(b"Chess Club", page)
        self.assertNotIn(b"Math Society", page)

    def test_category_filter(self):
        page = self.client.get("/?category=Arts").data
        self.assertIn(b"Praise in Motion", page)
        self.assertNotIn(b"Chess Club", page)

    def test_smaller_clubs_listed_first(self):
        page = self.client.get("/").data
        self.assertLess(page.index(b"Chess Club"), page.index(b"CSU ACM Student Chapter"))

    def test_events_feed_shows_upcoming_events(self):
        self.assertIn(b'class="post"', self.client.get("/events").data)

    # ---- accounts ----
    def test_sign_up_and_password_is_hashed(self):
        self.assertIn(b"Welcome to MarauderConnect", self.sign_up().data)
        stored = self.query_one("SELECT password_hash FROM User WHERE email = 'student@test.com'")
        self.assertNotEqual(stored, "secret1")

    def test_duplicate_email_blocked(self):
        self.sign_up()
        self.client.get("/logout")
        self.assertIn(b"already exists", self.sign_up().data)

    def test_wrong_password_rejected(self):
        self.sign_up()
        self.client.get("/logout")
        self.assertIn(b"Incorrect email or password", self.log_in("student@test.com", "wrong").data)

    # ---- follows ----
    def test_follow_requires_login(self):
        response = self.client.post(f"/follow/{self.org_id('Chess Club')}")
        self.assertIn("/login", response.headers["Location"])

    def test_follow_and_unfollow(self):
        self.sign_up()
        chess = self.org_id("Chess Club")
        self.client.post(f"/follow/{chess}")
        self.assertIn(b"Chess Club", self.client.get("/following").data)
        self.client.post(f"/follow/{chess}")
        self.assertIn(b"not following any", self.client.get("/following").data)

    # ---- representative dashboard ----
    def test_student_cannot_open_rep_dashboard(self):
        self.sign_up()
        self.assertEqual(self.client.get("/rep").status_code, 403)

    def test_rep_updates_profile_and_posts_event(self):
        self.log_in("chess-club@rep.demo", app.DEMO_REP_PASSWORD)
        self.client.post("/rep", data={"action": "update_org", "description": "New description",
                                       "category": "Recreation", "member_count": "9"})
        self.assertIn(b"New description", self.client.get("/").data)
        self.client.post("/rep", data={"action": "add_event", "title": "Test Night",
                                       "event_date": "2099-01-01", "start_time": "18:00"})
        self.assertIn(b"Test Night", self.client.get("/events").data)

    def test_rep_cannot_delete_another_clubs_event(self):
        self.log_in("chess-club@rep.demo", app.DEMO_REP_PASSWORD)
        other = self.query_one("SELECT event_id FROM Event WHERE org_id != ?", (self.org_id("Chess Club"),))
        self.client.post("/rep", data={"action": "delete_event", "event_id": other})
        still_there = self.query_one("SELECT COUNT(*) FROM Event WHERE event_id = ?", (other,))
        self.assertEqual(still_there, 1)


    # ---- honors extension: fair visibility ----
    def test_spotlight_views_are_counted(self):
        self.client.get("/")
        total = self.query_one("SELECT COALESCE(SUM(spotlight_views), 0) FROM Visibility")
        self.assertEqual(total, 3)
        self.client.get("/?q=chess")   # Spotlight is hidden during a search
        self.assertEqual(self.query_one("SELECT SUM(spotlight_views) FROM Visibility"), 3)

    def test_spotlight_only_features_small_clubs(self):
        for _ in range(10):
            self.client.get("/")
        big = self.query_one("""SELECT COALESCE(SUM(spotlight_views), 0) FROM Visibility
                                JOIN Organization USING (org_id) WHERE member_count >= ?""",
                             (app.SMALL_CLUB_LIMIT,))
        self.assertEqual(big, 0)

    def test_discover_picks_a_small_club_not_followed(self):
        self.sign_up()
        small_ids = []
        db = sqlite3.connect(self.db_path)
        try:
            small_ids = [r[0] for r in db.execute("SELECT org_id FROM Organization WHERE member_count < ?",
                                                  (app.SMALL_CLUB_LIMIT,))]
        finally:
            db.close()
        keep = small_ids[0]
        for org_id in small_ids[1:]:          # follow every small club but one
            self.client.post(f"/follow/{org_id}")
        response = self.client.get("/discover")
        self.assertTrue(response.headers["Location"].endswith(f"#org-{keep}"))
        self.assertEqual(self.query_one("SELECT discover_picks FROM Visibility WHERE org_id = ?", (keep,)), 1)

    def test_visibility_page_compares_rankings(self):
        page = self.client.get("/visibility").data
        self.assertIn(b"Fair visibility", page)
        self.assertIn(b"Most members", page)
        # Smaller-first fills the top 3 with small clubs; popularity puts the biggest club first
        self.assertIn(b"3 vs", page)
        compare = page[page.index(b"Who students see first"):]
        self.assertLess(compare.index(b"Chess Club"), compare.index(b"CSU ACM Student Chapter"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
