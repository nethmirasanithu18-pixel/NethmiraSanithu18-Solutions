from flask import Flask, render_template, request, redirect, url_for, jsonify
import sqlite3
import os
from datetime import datetime, date

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret")

DATABASE = "nethmira.db"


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

    count = conn.execute(
        "SELECT COUNT(*) FROM businesses"
    ).fetchone()[0]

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


@app.route("/")
def dashboard():
    conn = get_db()

    businesses = conn.execute(
        "SELECT * FROM businesses ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template("index.html", businesses=businesses)


@app.route("/add-business", methods=["POST"])
def add_business():
    name = request.form.get("name", "").strip()
    website = request.form.get("website", "").strip()
    category = request.form.get("category", "").strip()

    if name:
        conn = get_db()
        conn.execute("""
            INSERT INTO businesses (name, website, category)
            VALUES (?, ?, ?)
        """, (name, website, category))
        conn.commit()
        conn.close()

    return redirect(url_for("dashboard"))


@app.route("/analytics")
def analytics():
    conn = get_db()

    business = conn.execute("""
        SELECT * FROM businesses
        WHERE name = 'SIPDULA Education'
        LIMIT 1
    """).fetchone()

    if not business:
        conn.close()
        return "SIPDULA business not found", 404

    bid = business["id"]

    total = conn.execute(
        "SELECT COUNT(*) FROM analytics WHERE business_id=?",
        (bid,)
    ).fetchone()[0]

    today = conn.execute(
        "SELECT COUNT(DISTINCT visitor_id) FROM analytics WHERE business_id=? AND visit_date=?",
        (bid, str(date.today()))
    ).fetchone()[0]

    pageviews = conn.execute(
        "SELECT COUNT(*) FROM analytics WHERE business_id=?",
        (bid,)
    ).fetchone()[0]

    popular = conn.execute("""
        SELECT page, COUNT(*) AS views
        FROM analytics
        WHERE business_id=?
        GROUP BY page
        ORDER BY views DESC
        LIMIT 10
    """, (bid,)).fetchall()

    daily = conn.execute("""
        SELECT visit_date, COUNT(*) AS views
        FROM analytics
        WHERE business_id=?
        GROUP BY visit_date
        ORDER BY visit_date DESC
        LIMIT 7
    """, (bid,)).fetchall()

    conn.close()

    return render_template(
        "analytics.html",
        total=total,
        today=today,
        pageviews=pageviews,
        popular=popular,
        daily=daily
    )


@app.route("/track", methods=["POST"])
def track():
    data = request.get_json(silent=True) or {}

    visitor_id = str(data.get("visitor_id", ""))[:100]
    page = str(data.get("page", "/"))[:500]
    referrer = str(data.get("referrer", ""))[:500]

    if not visitor_id:
        return jsonify({"error": "Visitor ID required"}), 400

    conn = get_db()

    business = conn.execute("""
        SELECT id FROM businesses
        WHERE name = 'SIPDULA Education'
        LIMIT 1
    """).fetchone()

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
        business["id"],
        visitor_id,
        page,
        referrer,
        device,
        browser,
        str(now.date()),
        now.strftime("%H:%M:%S")
    ))

    conn.commit()
    conn.close()

    return jsonify({"success": True})


if __name__ == "__main__":
    init_db()
    app.run(debug=True)