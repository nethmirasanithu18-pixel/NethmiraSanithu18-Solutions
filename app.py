from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash
from functools import wraps
from werkzeug.security import check_password_hash
import sqlite3
import os
import hmac
from datetime import datetime, date

app = Flask(__name__)

# Set both values in Render -> Environment.
SECRET_KEY = os.environ.get("SECRET_KEY")
ADMIN_PASSWORD_HASH = os.environ.get("ADMIN_PASSWORD_HASH")

if not SECRET_KEY or not ADMIN_PASSWORD_HASH:
    raise RuntimeError("Set SECRET_KEY and ADMIN_PASSWORD_HASH in Render Environment before starting.")

app.secret_key = SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=3600
)

DATABASE = os.environ.get("DATABASE_PATH", "nethmira.db")


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS businesses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            website TEXT,
            category TEXT,
            status TEXT DEFAULT 'Active'
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS analytics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            visitor_id TEXT NOT NULL,
            page TEXT,
            referrer TEXT,
            device TEXT,
            browser TEXT,
            visit_date TEXT,
            visit_time TEXT
        )
    """)
    count = conn.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
    if count == 0:
        conn.execute("""
            INSERT INTO businesses (name, website, category)
            VALUES (?, ?, ?)
        """, (
            "SIPDULA Education",
            "https://nethmirasanithu18-pixel.github.io/Sipdula/",
            "Education"
        ))
    conn.commit()
    conn.close()


def owner_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("owner_logged_in"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if check_password_hash(ADMIN_PASSWORD_HASH, password):
            session.clear()
            session["owner_logged_in"] = True
            session.permanent = True
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("dashboard"))
        flash("Password is incorrect.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.before_request
def protect_owner_pages():
    public_endpoints = {"login", "track", "static"}
    if request.endpoint not in public_endpoints and not session.get("owner_logged_in"):
        return redirect(url_for("login", next=request.path))


@app.route("/")
def dashboard():
    conn = get_db()
    businesses = conn.execute("SELECT * FROM businesses ORDER BY id DESC").fetchall()
    conn.close()
    return render_template("index.html", businesses=businesses)


@app.route("/add-business", methods=["POST"])
def add_business():
    name = request.form.get("name", "").strip()
    website = request.form.get("website", "").strip()
    category = request.form.get("category", "").strip()
    if name:
        conn = get_db()
        conn.execute(
            "INSERT INTO businesses (name, website, category) VALUES (?, ?, ?)",
            (name, website, category)
        )
        conn.commit()
        conn.close()
    return redirect(url_for("dashboard"))


@app.route("/analytics")
def analytics():
    conn = get_db()
    business = conn.execute(
        "SELECT * FROM businesses WHERE name = 'SIPDULA Education' LIMIT 1"
    ).fetchone()
    if not business:
        conn.close()
        return "SIPDULA business not found", 404

    bid = business["id"]
    total = conn.execute(
        "SELECT COUNT(*) FROM analytics WHERE business_id=?", (bid,)
    ).fetchone()[0]
    today = conn.execute(
        """SELECT COUNT(DISTINCT visitor_id) FROM analytics
           WHERE business_id=? AND visit_date=?""",
        (bid, str(date.today()))
    ).fetchone()[0]
    pageviews = total
    popular = conn.execute("""
        SELECT page, COUNT(*) AS views FROM analytics
        WHERE business_id=? GROUP BY page ORDER BY views DESC LIMIT 10
    """, (bid,)).fetchall()
    daily = conn.execute("""
        SELECT visit_date, COUNT(*) AS views FROM analytics
        WHERE business_id=? GROUP BY visit_date ORDER BY visit_date DESC LIMIT 7
    """, (bid,)).fetchall()
    conn.close()
    return render_template(
        "analytics.html", total=total, today=today,
        pageviews=pageviews, popular=popular, daily=daily
    )


@app.route("/track", methods=["POST"])
def track():
    # Public endpoint used by the SIPDULA website; it does not expose owner pages.
    data = request.get_json(silent=True) or {}
    visitor_id = str(data.get("visitor_id", ""))[:100]
    page = str(data.get("page", "/"))[:500]
    referrer = str(data.get("referrer", ""))[:500]
    if not visitor_id:
        return jsonify({"error": "Visitor ID required"}), 400

    conn = get_db()
    business = conn.execute(
        "SELECT id FROM businesses WHERE name='SIPDULA Education' LIMIT 1"
    ).fetchone()
    if not business:
        conn.close()
        return jsonify({"error": "Business not found"}), 404

    ua = request.headers.get("User-Agent", "").lower()
    device = "Mobile" if any(x in ua for x in ["mobile", "android", "iphone"]) else "Desktop"
    if "edg" in ua:
        browser = "Edge"
    elif "chrome" in ua:
        browser = "Chrome"
    elif "firefox" in ua:
        browser = "Firefox"
    elif "safari" in ua:
        browser = "Safari"
    else:
        browser = "Other"

    now = datetime.now()
    conn.execute("""
        INSERT INTO analytics
        (business_id, visitor_id, page, referrer, device, browser, visit_date, visit_time)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        business["id"], visitor_id, page, referrer, device, browser,
        str(now.date()), now.strftime("%H:%M:%S")
    ))
    conn.commit()
    conn.close()
    return jsonify({"success": True})


# Render/Gunicorn imports this module, so initialize the database on startup.
init_db()
