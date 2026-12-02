import os
import sqlite3
import uuid
from flask import (Flask, render_template, request,
                   redirect, url_for, session, flash)
from werkzeug.utils import secure_filename

BASE_DIR   = os.path.abspath(os.path.dirname(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
DB_PATH    = os.path.join(BASE_DIR, "musicapp.db")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["APP_NAME"]           = "DynamcMuzik"
app.config["SECRET_KEY"]         = "change-this-to-a-random-string-later"
app.config["UPLOAD_FOLDER"]      = UPLOAD_DIR
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024

MAX_TRACKS     = 12
ALLOWED_AUDIO  = {"mp3", "wav", "m4a", "ogg", "flac", "aac"}
ALLOWED_IMAGES = {"png", "jpg", "jpeg", "webp"}

GENRES = ["Afrobeat", "Highlife", "Hip Hop", "Pop", "R&B", "Gospel",
          "Jazz", "Rock", "Reggae", "Electronic", "Instrumental", "Other"]

GENRE_COLORS = {
    "Afrobeat": "#1db954", "Highlife": "#f39c12", "Hip Hop": "#9b59b6",
    "Pop": "#e74c3c", "R&B": "#3498db", "Gospel": "#f1c40f",
    "Jazz": "#16a085", "Rock": "#c0392b", "Reggae": "#27ae60",
    "Electronic": "#2980b9", "Instrumental": "#8e44ad", "Other": "#555555",
}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as con:
        # Tracks table
        con.execute("""
            CREATE TABLE IF NOT EXISTS tracks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, artist TEXT NOT NULL, genre TEXT NOT NULL,
                price REAL NOT NULL, filename TEXT NOT NULL, original_name TEXT NOT NULL,
                color TEXT DEFAULT '#1db954', category TEXT DEFAULT 'Music',
                cover_image TEXT DEFAULT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Settings table
        con.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        
        # Insert default settings if they don't exist
        defaults = {
            "admin_password": "0000",
            "hero_image": "",
            "preview_time": "10",
            "about_text": "DynamcMuzik is your premier destination for exclusive beats and vocals.",
            "terms_text": "All tracks are property of DynamcMuzik. Unauthorized distribution is prohibited."
        }
        for k, v in defaults.items():
            con.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

init_db()

def get_settings():
    with get_db() as con:
        rows = con.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}

def update_setting(key, value):
    with get_db() as con:
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))

def get_tracks():
    with get_db() as con:
        rows = con.execute("SELECT * FROM tracks ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

def track_count():
    with get_db() as con:
        return con.execute("SELECT COUNT(*) FROM tracks").fetchone()[0]


@app.route("/")
def home():
    settings = get_settings()
    return render_template("index.html",
                           app_name=app.config["APP_NAME"],
                           tracks=get_tracks(),
                           settings=settings)

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("is_owner"):
        return redirect(url_for("admin"))
    error = None
    if request.method == "POST":
        settings = get_settings()
        if (request.form.get("password") or "").strip() == settings.get("admin_password"):
            session["is_owner"] = True
            return redirect(url_for("admin"))
        error = "Wrong password. Try again."
    return render_template("login.html", app_name=app.config["APP_NAME"], error=error)

@app.route("/logout")
def logout():
    session.pop("is_owner", None)
    return redirect(url_for("home"))

@app.route("/admin")
def admin():
    if not session.get("is_owner"):
        return redirect(url_for("login"))
    return render_template("admin.html", app_name=app.config["APP_NAME"])

@app.route("/admin/settings", methods=["GET", "POST"])
def admin_settings():
    if not session.get("is_owner"):
        return redirect(url_for("login"))
    
    success = None
    error = None

    if request.method == "POST":
        # Update Text/Number settings
        update_setting("preview_time", request.form.get("preview_time", "10"))
        update_setting("about_text", request.form.get("about_text", ""))
        update_setting("terms_text", request.form.get("terms_text", ""))
        
        # Update Password (if provided)
        new_pass = request.form.get("new_password", "").strip()
        if new_pass:
            update_setting("admin_password", new_pass)

        # Update Hero Image (if provided)
        hero_file = request.files.get("hero_image")
        if hero_file and hero_file.filename != "":
            ext = hero_file.filename.rsplit(".", 1)[-1].lower()
            if ext in ALLOWED_IMAGES:
                stored_hero = f"hero_{uuid.uuid4().hex}.{ext}"
                hero_file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored_hero))
                update_setting("hero_image", stored_hero)
            else:
                error = "Invalid hero image format. Use PNG, JPG, or WEBP."
        
        if not error:
            success = "Settings updated successfully!"

    settings = get_settings()
    return render_template("settings.html", app_name=app.config["APP_NAME"], settings=settings, success=success, error=error)

@app.route("/admin/upload", methods=["GET", "POST"])
def upload():
    if not session.get("is_owner"):
        return redirect(url_for("login"))

    error = None
    success = None
    limit_hit = track_count() >= MAX_TRACKS

    if request.method == "POST":
        if limit_hit:
            error = "Storage is full. Delete a track before uploading."
        else:
            file = request.files.get("audio")
            cover_file = request.files.get("cover")
            
            if not file or file.filename == "":
                error = "Please choose an audio file."
            else:
                name = file.filename
                ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                original_noext = name.rsplit(".", 1)[0] if "." in name else name

                if ext not in ALLOWED_AUDIO:
                    error = "Unsupported audio format."
                else:
                    category = (request.form.get("category") or "").strip()
                    title    = (request.form.get("title") or "").strip() or original_noext
                    artist   = (request.form.get("artist") or "").strip() or "Unknown Artist"
                    genre    = (request.form.get("genre") or "").strip() or "Other"
                    
                    try:
                        price = float(request.form.get("price") or 0)
                        if price < 0: price = 0.0
                    except ValueError:
                        price = 0.0

                    if category not in ["Music", "Instrumental"]:
                        error = "Please select a valid Category."
                    else:
                        stored_audio = f"{uuid.uuid4().hex}.{ext}"
                        file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored_audio))

                        stored_cover = None
                        if cover_file and cover_file.filename != "":
                            c_ext = cover_file.filename.rsplit(".", 1)[-1].lower()
                            if c_ext in ALLOWED_IMAGES:
                                stored_cover = f"{uuid.uuid4().hex}.{c_ext}"
                                cover_file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored_cover))

                        color = GENRE_COLORS.get(genre, "#555555")
                        safe_orig = secure_filename(name) or f"track.{ext}"
                        
                        with get_db() as con:
                            con.execute(
                                "INSERT INTO tracks (title, artist, genre, category, price, filename, original_name, color, cover_image) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (title, artist, genre, category, price, stored_audio, safe_orig, color, stored_cover),
                            )
                        success = f"\u201c{title}\u201d uploaded successfully!"
                        limit_hit = track_count() >= MAX_TRACKS

    return render_template("upload.html",
                           app_name=app.config["APP_NAME"], tracks=get_tracks(),
                           count=track_count(), max_tracks=MAX_TRACKS, genres=GENRES,
                           limit_hit=limit_hit, error=error, success=success)

@app.route("/admin/delete/<int:track_id>", methods=["POST"])
def delete_track(track_id):
    if not session.get("is_owner"):
        return redirect(url_for("login"))
    with get_db() as con:
        row = con.execute("SELECT filename, cover_image FROM tracks WHERE id=?", (track_id,)).fetchone()
        if row:
            path = os.path.join(app.config["UPLOAD_FOLDER"], row["filename"])
            if os.path.exists(path):
                try: os.remove(path)
                except OSError: pass
            if row["cover_image"]:
                cpath = os.path.join(app.config["UPLOAD_FOLDER"], row["cover_image"])
                if os.path.exists(cpath):
                    try: os.remove(cpath)
                    except OSError: pass
            con.execute("DELETE FROM tracks WHERE id=?", (track_id,))
    return redirect(url_for("upload"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
