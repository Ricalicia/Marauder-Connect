# MarauderConnect

A web app that helps Central State University students discover campus organizations. Smaller clubs are featured first so every organization gets seen.

## Features

- **Organization directory** with profile-style cards
- **Search** by name or description
- **Category filters** (Academic, Arts, Cultural, Recreation, Service)
- **Spotlight** that highlights smaller clubs as Instagram-style stories
- **Events board** showing upcoming events, filterable by club
- **Contact links** to each club's email and Instagram
- **Student accounts**: sign up, log in, and log out (passwords are stored hashed)
- **Follow clubs** and see a personal "Following" page with upcoming events from those clubs
- **Follower counts** shown on every club card
- **Rep dashboard**: organization representatives log in to edit their club's profile, post events, and delete events

### Honors extension: fair visibility

- **Smaller-first ranking**: smaller clubs are listed first by default (A–Z and Most members also available)
- **Rising badge** on clubs with fewer than 20 members
- **Discover a new club**: a button that opens a random small club the student isn't following yet
- **Visibility page** (`/visibility`): tracks how often each club appears in Spotlight or Discover, and compares the top of the list under smaller-first and popularity ranking

## Built with

- Python 3 and Flask
- SQLite
- Jinja2 templates, HTML, and CSS

## How to run

1. Clone the repository and open the folder:
   ```
   git clone <repo-url>
   cd marauder-connect
   ```
2. Create and activate a virtual environment:
   ```
   python -m venv .venv
   .venv\Scripts\activate        # Windows
   source .venv/bin/activate     # Mac/Linux
   ```
3. Install the requirements:
   ```
   pip install -r requirements.txt
   ```
4. Start the app:
   ```
   python app.py
   ```
5. Open http://127.0.0.1:5000 in your browser.

The database (`marauder.db`) and sample data are created automatically the first time the app runs. To reset the data, delete `marauder.db` and run the app again.

## Running the tests

```
python test_app.py
```

The 17 automated tests use a temporary database, so your real data is never touched.

## Demo accounts

- **Students:** create an account with **Sign up**.
- **Organization reps:** every club has a demo rep account. The email is the club name in lowercase with dashes, followed by `@rep.demo`, and the password is `marauder123`. For example:
  - `chess-club@rep.demo`
  - `csu-acm-student-chapter@rep.demo`
  - `praise-in-motion@rep.demo`

## Security notes

- Passwords are hashed with Werkzeug (`generate_password_hash`), never stored as plain text.
- All SQL uses `?` placeholders to prevent SQL injection.
- Reps can only edit and delete content for their own organization.
- Set the `MARAUDER_SECRET` environment variable to a long random value before deploying anywhere public.

## Project structure

```
marauder-connect/
├── app.py              # Routes, database, accounts, and sample data
├── requirements.txt
├── test_app.py         # Automated tests
└── templates/
    ├── base.html         # Shared layout, styles, and navigation
    ├── directory.html    # Organizations page
    ├── events.html       # Events feed
    ├── _event_post.html  # One event post (reused on several pages)
    ├── following.html    # A student's followed clubs and their events
    ├── login.html
    ├── register.html
    ├── rep.html          # Rep dashboard
    ├── visibility.html   # Fair visibility stats (honors extension)
    └── message.html      # Simple message page (e.g. access denied)
```

## Data

The directory includes four real Central State organizations (with links to their official Instagram pages) and several sample organizations used for demonstration.

## Author

Ricalicia Rahming, CPS 4420 Software Engineering, Fall 2026
