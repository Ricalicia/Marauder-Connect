# MarauderConnect

A web app that helps Central State University students discover campus organizations. Smaller clubs are featured first so every organization gets seen.

## Features

- **Organization directory** with profile-style cards
- **Search** by name or description
- **Category filters** (Academic, Arts, Cultural, Recreation, Service)
- **Spotlight** that highlights smaller clubs as Instagram-style stories
- **Fair ranking**: smaller clubs are listed first by default (A–Z and Most members also available)
- **Rising badge** for clubs with fewer than 20 members
- **Events board** showing upcoming events, filterable by club
- **Contact links** to each club's email and Instagram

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

## Project structure

```
marauder-connect/
├── app.py              # Routes, database setup, and sample data
├── requirements.txt
└── templates/
    ├── base.html       # Shared layout, styles, and navigation
    ├── directory.html  # Organizations page
    └── events.html     # Events feed
```

## Data

The directory includes four real Central State organizations (with links to their official Instagram pages) and several sample organizations used for demonstration.

## Author

Ricalicia Rahming, CPS 4420 Software Engineering, Fall 2026
