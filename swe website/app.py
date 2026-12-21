import os, re, sqlite3, secrets
from datetime import date
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("TRAVEL_DB", os.path.join(BASE, "travel_agency.db"))
STATUSES = ["Pending", "Confirmed", "Cancelled"]
PHONE_RE = re.compile(r"^01[0125]\d{8}$")          # Egyptian mobile number

app = Flask(__name__)
key_file = os.path.join(BASE, ".secret_key")
if not os.path.exists(key_file):
    with open(key_file, "w") as f: f.write(secrets.token_hex(32))
app.secret_key = open(key_file).read().strip()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

SEED_TRIPS = [
    # title, description, (city, country), category, start, end, price, capacity
    ("Luxor & Aswan Nile Cruise", "Five days sailing the Nile between Luxor and Aswan: Karnak, the Valley of the Kings, Edfu and Philae, with a licensed Egyptologist guide and full board on the boat.",
     ("Luxor", "Egypt"), "Cultural", "2027-01-15", "2027-01-19", 12500, 20),
    ("Dahab Dive & Chill", "Snorkel the Blue Hole and the Lighthouse reef, sunrise hike up Mount Sinai, and slow evenings on the lagoon. Beginner dive session included.",
     ("Dahab", "Egypt"), "Beach", "2027-01-22", "2027-01-25", 6800, 8),
    ("Siwa Oasis Escape", "Salt lakes, hot springs, the Shali fortress and a night under the stars in the Great Sand Sea. Eco-lodge stay.",
     ("Siwa", "Egypt"), "Adventure", "2027-02-18", "2027-02-21", 7400, 10),
    ("Sharm El Sheikh Family Week", "All-inclusive resort week with a Ras Mohammed boat trip, glass-bottom boat and kids' club.",
     ("Sharm El Sheikh", "Egypt"), "Beach", "2027-04-01", "2027-04-07", 15900, 30),
    ("Cairo Heritage Weekend", "The Pyramids of Giza, the Grand Egyptian Museum, Khan El Khalili and a felucca ride at sunset.",
     ("Cairo", "Egypt"), "Cultural", "2027-01-09", "2027-01-10", 3200, 25),
    ("Istanbul Old & New", "Hagia Sophia, the Grand Bazaar, a Bosphorus cruise and a day across the water on the Asian side.",
     ("Istanbul", "Turkey"), "City Break", "2027-03-12", "2027-03-16", 32000, 15),
    ("Paris City Lights", "Six days with the Louvre, Montmartre, a Seine dinner cruise and a day trip to Versailles. Visa support included.",
     ("Paris", "France"), "City Break", "2027-03-05", "2027-03-10", 48000, 12),
    ("Dubai Skyline Getaway", "Burj Khalifa at sunset, a desert safari with dinner, the Dubai Frame and a dhow cruise on the creek.",
     ("Dubai", "UAE"), "City Break", "2027-02-25", "2027-02-28", 39500, 16),
]

def init_db():
    if os.path.exists(DB): return
    c = sqlite3.connect(DB)
    c.execute("PRAGMA foreign_keys = ON")
    c.executescript(open(os.path.join(BASE, "schema.sql"), encoding="utf-8").read())
    for n, e, p, r in [("Demo Agent", "agent@example.com", "agent123", "agent"),
                       ("Demo Customer", "customer@example.com", "customer123", "customer")]:
        c.execute("INSERT INTO users(full_name,email,password_hash,role) VALUES (?,?,?,?)", (n, e, generate_password_hash(p), r))
    agent = c.execute("SELECT user_id FROM users WHERE role='agent'").fetchone()[0]
    for t, d, (city, country), cat, s, e, price, cap in SEED_TRIPS:
        dest = c.execute("SELECT destination_id FROM destinations WHERE city=? AND country=?", (city, country)).fetchone()[0]
        cid = c.execute("SELECT category_id FROM trip_categories WHERE name=?", (cat,)).fetchone()[0]
        c.execute("""INSERT INTO trips(title,description,destination_id,category_id,start_date,end_date,price_per_person,capacity,created_by)
                     VALUES (?,?,?,?,?,?,?,?,?)""", (t, d, dest, cid, s, e, price, cap, agent))
    c.commit(); c.close()


@app.before_request
def load_user():
    g.user = None
    if session.get("uid"):
        g.user = db().execute("SELECT * FROM users WHERE user_id=? AND is_active=1", (session["uid"],)).fetchone()
    if request.method == "POST":   # CSRF check on every form
        tok = session.get("csrf", "")
        if not tok or not secrets.compare_digest(tok, request.form.get("csrf", "")): abort(400)

@app.context_processor
def inject():
    if "csrf" not in session: session["csrf"] = secrets.token_hex(16)
    return dict(csrf=session["csrf"], user=g.user, STATUSES=STATUSES)

@app.template_filter("money")
def money(v): return f"{v:,.0f}"

@app.template_filter("nice_date")
def nice_date(v):
    try: return date.fromisoformat(v[:10]).strftime("%d %b %Y")
    except (TypeError, ValueError): return v

def need(roles=None):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            if not g.user:
                flash("Please log in first.")
                return redirect(url_for("login", next=request.path))
            if roles and g.user["role"] not in roles: abort(403)
            return f(*a, **k)
        return w
    return deco

def safe_next(n):
    return n if n and n.startswith("/") and not n.startswith("//") else None


# ---- Function 1: accounts - sign up, log in/out, profile -----------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user: return redirect(url_for("home"))
    if request.method == "POST":
        f = request.form
        name, email, phone = f.get("full_name", "").strip(), f.get("email", "").strip().lower(), f.get("phone", "").strip()
        pw, pw2 = f.get("password", ""), f.get("password2", "")
        if not name or "@" not in email or len(pw) < 8:
            flash("Fill in your name and email. The password needs at least 8 characters.")
        elif pw != pw2:
            flash("The two passwords don't match.")
        elif phone and not PHONE_RE.match(phone):
            flash("Enter an Egyptian mobile number with 11 digits, e.g. 01012345678.")
        elif db().execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            flash("That email already has an account. Log in instead.")
        else:
            uid = db().execute("INSERT INTO users(full_name,email,phone,password_hash) VALUES (?,?,?,?)",
                               (name, email, phone or None, generate_password_hash(pw))).lastrowid
            db().commit(); session.clear(); session["uid"] = uid
            flash(f"Welcome aboard, {name.split()[0]}! Your account is ready.")
            return redirect(safe_next(request.args.get("next")) or url_for("trips"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user: return redirect(url_for("home"))
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=? AND is_active=1",
                         (request.form.get("email", "").strip().lower(),)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
            session.clear(); session["uid"] = u["user_id"]
            flash(f"Welcome back, {u['full_name'].split()[0]}.")
            return redirect(safe_next(request.args.get("next")) or url_for("home"))
        flash("Wrong email or password.")
    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear(); flash("You've been logged out.")
    return redirect(url_for("home"))

@app.route("/profile", methods=["GET", "POST"])
@need()
def profile():
    d = db(); me = g.user
    if request.method == "POST":
        f = request.form
        name, phone, city = f.get("full_name", "").strip(), f.get("phone", "").strip(), f.get("city", "").strip()
        new_pw = f.get("new_password", "")
        if not name:
            flash("Your name can't be empty.")
        elif phone and not PHONE_RE.match(phone):
            flash("Enter an Egyptian mobile number with 11 digits, e.g. 01012345678.")
        elif new_pw and len(new_pw) < 8:
            flash("The new password needs at least 8 characters.")
        elif new_pw and not check_password_hash(me["password_hash"], f.get("current_password", "")):
            flash("Your current password is wrong, so the password wasn't changed.")
        else:
            d.execute("UPDATE users SET full_name=?, phone=?, city=? WHERE user_id=?", (name, phone or None, city or None, me["user_id"]))
            if new_pw:
                d.execute("UPDATE users SET password_hash=? WHERE user_id=?", (generate_password_hash(new_pw), me["user_id"]))
            d.commit(); flash("Profile saved.")
            return redirect(url_for("profile"))
    stats = d.execute("""SELECT COUNT(*) n, COALESCE(SUM(total_price),0) spent FROM bookings
                         WHERE user_id=? AND status<>'Cancelled'""", (me["user_id"],)).fetchone()
    return render_template("profile.html", stats=stats)


# ---- Function 2: browse and search trips ---------------------------------------------
TRIP_SQL = """SELECT t.*, d.city, d.country, c.name AS category, a.seats_left
              FROM trips t JOIN destinations d ON d.destination_id=t.destination_id
              JOIN trip_categories c ON c.category_id=t.category_id
              JOIN trip_availability a ON a.trip_id=t.trip_id"""

@app.route("/")
def home():
    featured = db().execute(TRIP_SQL + " WHERE t.is_active=1 AND t.start_date>=date('now') ORDER BY a.seats_left ASC, t.start_date LIMIT 3").fetchall()
    return render_template("home.html", featured=featured,
                           categories=db().execute("SELECT * FROM trip_categories ORDER BY name").fetchall())

@app.route("/trips")
def trips():
    a = request.args
    q, cat, after, max_price, sort = a.get("q", "").strip(), a.get("category", ""), a.get("after", ""), a.get("max_price", ""), a.get("sort", "date")
    sql, args = TRIP_SQL + " WHERE t.is_active=1 AND t.start_date>=date('now')", []
    if q:
        sql += " AND (t.title LIKE ? OR d.city LIKE ? OR d.country LIKE ?)"; args += [f"%{q}%"] * 3
    if cat.isdigit():
        sql += " AND t.category_id=?"; args.append(int(cat))
    try: after_d = date.fromisoformat(after) if after else None
    except ValueError: after_d = None
    if after_d:
        sql += " AND t.start_date>=?"; args.append(after_d.isoformat())
    if max_price.isdigit():
        sql += " AND t.price_per_person<=?"; args.append(int(max_price))
    sql += {"low": " ORDER BY t.price_per_person ASC", "high": " ORDER BY t.price_per_person DESC"}.get(sort, " ORDER BY t.start_date ASC")
    return render_template("trips.html", rows=db().execute(sql, args).fetchall(),
                           categories=db().execute("SELECT * FROM trip_categories ORDER BY name").fetchall(), f=a)

@app.route("/trips/<int:tid>")
def trip(tid):
    t = db().execute(TRIP_SQL + " WHERE t.trip_id=?", (tid,)).fetchone()
    if not t or (not t["is_active"] and not (g.user and g.user["role"] == "agent")): abort(404)
    nights = (date.fromisoformat(t["end_date"]) - date.fromisoformat(t["start_date"])).days
    return render_template("trip.html", t=t, days=nights + 1,
                           rooms=db().execute("SELECT * FROM room_types ORDER BY surcharge_pct").fetchall(),
                           bookable=t["is_active"] and t["seats_left"] > 0 and t["start_date"] >= date.today().isoformat())


# ---- Function 3: book a trip ---------------------------------------------------------
def add_history(bid, old, new, note=None):
    db().execute("INSERT INTO booking_status_history(booking_id,old_status,new_status,changed_by,note) VALUES (?,?,?,?,?)",
                 (bid, old, new, g.user["user_id"], note))

@app.route("/trips/<int:tid>/book", methods=["POST"])
@need(["customer"])
def book(tid):
    d = db(); f = request.form
    t = d.execute(TRIP_SQL + " WHERE t.trip_id=? AND t.is_active=1", (tid,)).fetchone()
    if not t: abort(404)
    room = d.execute("SELECT * FROM room_types WHERE room_type_id=?", (f.get("room_type_id", ""),)).fetchone()
    n = int(f["num_travellers"]) if f.get("num_travellers", "").isdigit() else 0
    names = [x.strip() for x in f.getlist("traveller") if x.strip()][:n]
    if t["start_date"] < date.today().isoformat():
        flash("This trip has already started, so it can't be booked.")
    elif not room or not 1 <= n <= 10:
        flash("Choose a room type and between 1 and 10 travellers.")
    elif n > t["seats_left"]:
        flash(f"Only {t['seats_left']} seat(s) are left on this trip.")
    elif len(names) != n:
        flash("Enter a full name for every traveller.")
    else:
        total = round(t["price_per_person"] * n * (100 + room["surcharge_pct"]) / 100)
        ref = "TA-" + secrets.token_hex(3).upper()
        bid = d.execute("""INSERT INTO bookings(booking_ref,user_id,trip_id,room_type_id,num_travellers,total_price,special_requests)
                           VALUES (?,?,?,?,?,?,?)""",
                        (ref, g.user["user_id"], tid, room["room_type_id"], n, total, f.get("special_requests", "").strip() or None)).lastrowid
        for i, name in enumerate(names):
            d.execute("INSERT INTO booking_travellers(booking_id,full_name,is_lead) VALUES (?,?,?)", (bid, name, 1 if i == 0 else 0))
        add_history(bid, None, "Pending", "Booking requested")
        d.commit()
        flash(f"Booking {ref} received. An agent will confirm it soon.")
        return redirect(url_for("booking", bid=bid))
    return redirect(url_for("trip", tid=tid))


# ---- Function 4: manage bookings -----------------------------------------------------
BOOK_SQL = """SELECT b.*, t.title, t.start_date, t.end_date, d.city, d.country, r.name AS room, r.surcharge_pct,
                     u.full_name AS customer, u.email AS customer_email, u.phone AS customer_phone
              FROM bookings b JOIN trips t ON t.trip_id=b.trip_id
              JOIN destinations d ON d.destination_id=t.destination_id
              JOIN room_types r ON r.room_type_id=b.room_type_id
              JOIN users u ON u.user_id=b.user_id"""

@app.route("/bookings")
@need()
def bookings():
    status = request.args.get("status", ""); sql, args = BOOK_SQL + " WHERE 1=1", []
    count_sql, count_args = "SELECT status, COUNT(*) n FROM bookings WHERE 1=1", []
    if g.user["role"] == "customer":          # customers only ever see their own bookings
        sql += " AND b.user_id=?"; args.append(g.user["user_id"])
        count_sql += " AND user_id=?"; count_args.append(g.user["user_id"])
    if status in STATUSES:
        sql += " AND b.status=?"; args.append(status)
    rows = db().execute(sql + " ORDER BY b.booked_at DESC, b.booking_id DESC", args).fetchall()
    counts = {r["status"]: r["n"] for r in db().execute(count_sql + " GROUP BY status", count_args)}
    return render_template("bookings.html", rows=rows, status=status, counts=counts)

def load_booking(bid):
    b = db().execute(BOOK_SQL + " WHERE b.booking_id=?", (bid,)).fetchone()
    if not b: abort(404)
    if g.user["role"] == "customer" and b["user_id"] != g.user["user_id"]: abort(404)
    return b

@app.route("/bookings/<int:bid>")
@need()
def booking(bid):
    b = load_booking(bid); d = db(); started = b["start_date"] <= date.today().isoformat()
    return render_template("booking.html", b=b, started=started,
        travellers=d.execute("SELECT * FROM booking_travellers WHERE booking_id=? ORDER BY is_lead DESC, traveller_id", (bid,)).fetchall(),
        history=d.execute("""SELECT h.*, u.full_name AS who, u.role AS who_role FROM booking_status_history h
                             JOIN users u ON u.user_id=h.changed_by WHERE booking_id=? ORDER BY history_id DESC""", (bid,)).fetchall(),
        can_confirm=g.user["role"] == "agent" and b["status"] == "Pending" and not started,
        can_cancel=b["status"] != "Cancelled" and not started)

@app.route("/bookings/<int:bid>/status", methods=["POST"])
@need()
def set_status(bid):
    b = load_booking(bid); new = request.form.get("status", ""); me = g.user
    note = request.form.get("note", "").strip() or None
    if b["start_date"] <= date.today().isoformat():
        flash("This trip has already started, so the booking can't be changed.")
    elif new == "Confirmed" and (me["role"] != "agent" or b["status"] != "Pending"):
        flash("Only an agent can confirm a pending booking.")
    elif new == "Cancelled" and b["status"] == "Cancelled":
        flash("This booking is already cancelled.")
    elif new not in ("Confirmed", "Cancelled"):
        flash("Unknown status.")
    else:
        db().execute("UPDATE bookings SET status=?, updated_at=datetime('now') WHERE booking_id=?", (new, bid))
        add_history(bid, b["status"], new, note)
        db().commit()
        flash(f"Booking {b['booking_ref']} is now {new.lower()}." + (" The seats were released." if new == "Cancelled" else ""))
    return redirect(url_for("booking", bid=bid))


# ---- Agent: add trips so customers have something to book ---------------------------
@app.route("/manage/trips", methods=["GET", "POST"])
@need(["agent"])
def manage_trips():
    d = db()
    if request.method == "POST":
        f = request.form
        if f.get("action") == "toggle":
            d.execute("UPDATE trips SET is_active=1-is_active WHERE trip_id=?", (f.get("trip_id", ""),))
            d.commit(); flash("Trip visibility changed.")
            return redirect(url_for("manage_trips"))
        title, desc = f.get("title", "").strip(), f.get("description", "").strip()
        city, country = f.get("city", "").strip(), f.get("country", "").strip()
        try:
            s, e = date.fromisoformat(f.get("start_date", "")), date.fromisoformat(f.get("end_date", ""))
            price, cap = float(f.get("price", "")), int(f.get("capacity", ""))
        except ValueError:
            s = None
        cat = d.execute("SELECT category_id FROM trip_categories WHERE category_id=?", (f.get("category_id", ""),)).fetchone()
        if not (title and desc and city and country and cat and s):
            flash("Fill in every field with valid values.")
        elif e < s or s < date.today() or price <= 0 or cap <= 0:
            flash("Dates must be in the future with the end on or after the start; price and seats must be above zero.")
        else:
            d.execute("INSERT OR IGNORE INTO destinations(city,country) VALUES (?,?)", (city, country))
            dest = d.execute("SELECT destination_id FROM destinations WHERE city=? AND country=?", (city, country)).fetchone()[0]
            d.execute("""INSERT INTO trips(title,description,destination_id,category_id,start_date,end_date,price_per_person,capacity,created_by)
                         VALUES (?,?,?,?,?,?,?,?,?)""", (title, desc, dest, cat[0], s.isoformat(), e.isoformat(), price, cap, g.user["user_id"]))
            d.commit(); flash(f"Trip “{title}” added.")
            return redirect(url_for("manage_trips"))
    return render_template("manage_trips.html",
        rows=d.execute(TRIP_SQL + " ORDER BY t.start_date").fetchall(),
        categories=d.execute("SELECT * FROM trip_categories ORDER BY name").fetchall(),
        destinations=d.execute("SELECT * FROM destinations ORDER BY country, city").fetchall())


@app.errorhandler(403)
@app.errorhandler(404)
def err(e):
    return render_template("error.html", code=e.code), e.code


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
