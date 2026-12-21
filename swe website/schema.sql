-- Travel Agency - database schema (SQLite syntax)
-- Covers 4 functions: accounts + roles, browse/search trips, book a trip, manage bookings
PRAGMA foreign_keys = ON;

-- Function 1: Accounts - sign up, log in/out, view and edit profile (TA-8 .. TA-12)
CREATE TABLE users (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name      TEXT    NOT NULL,
    email          TEXT    NOT NULL UNIQUE,
    phone          TEXT,
    city           TEXT,
    password_hash  TEXT    NOT NULL,
    role           TEXT    NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'agent')),
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Function 2: Browse and search trips (TA-13, TA-14)
CREATE TABLE destinations (
    destination_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city           TEXT    NOT NULL,
    country        TEXT    NOT NULL,
    UNIQUE (city, country)
);

CREATE TABLE trip_categories (
    category_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT    NOT NULL UNIQUE
);

CREATE TABLE trips (
    trip_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT    NOT NULL,
    description      TEXT    NOT NULL,
    destination_id   INTEGER NOT NULL REFERENCES destinations(destination_id),
    category_id      INTEGER NOT NULL REFERENCES trip_categories(category_id),
    start_date       TEXT    NOT NULL,
    end_date         TEXT    NOT NULL,
    price_per_person REAL    NOT NULL CHECK (price_per_person > 0),
    capacity         INTEGER NOT NULL CHECK (capacity > 0),
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_by       INTEGER REFERENCES users(user_id),
    created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK (end_date >= start_date)
);

-- Function 3: Book a trip
CREATE TABLE room_types (
    room_type_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL UNIQUE,
    surcharge_pct    INTEGER NOT NULL DEFAULT 0 CHECK (surcharge_pct >= 0)
);

CREATE TABLE bookings (
    booking_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_ref      TEXT    NOT NULL UNIQUE,
    user_id          INTEGER NOT NULL REFERENCES users(user_id),
    trip_id          INTEGER NOT NULL REFERENCES trips(trip_id),
    room_type_id     INTEGER NOT NULL REFERENCES room_types(room_type_id),
    num_travellers   INTEGER NOT NULL CHECK (num_travellers BETWEEN 1 AND 10),
    total_price      REAL    NOT NULL CHECK (total_price > 0),
    special_requests TEXT,
    status           TEXT    NOT NULL DEFAULT 'Pending'
                     CHECK (status IN ('Pending', 'Confirmed', 'Cancelled')),
    booked_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE booking_travellers (
    traveller_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id       INTEGER NOT NULL REFERENCES bookings(booking_id) ON DELETE CASCADE,
    full_name        TEXT    NOT NULL,
    is_lead          INTEGER NOT NULL DEFAULT 0 CHECK (is_lead IN (0, 1))
);

-- Function 4: Manage bookings - view, confirm (agent), cancel, with full history
CREATE TABLE booking_status_history (
    history_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id       INTEGER NOT NULL REFERENCES bookings(booking_id) ON DELETE CASCADE,
    old_status       TEXT,
    new_status       TEXT    NOT NULL CHECK (new_status IN ('Pending', 'Confirmed', 'Cancelled')),
    changed_by       INTEGER NOT NULL REFERENCES users(user_id),
    note             TEXT,
    changed_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_trips_dest        ON trips(destination_id);
CREATE INDEX idx_trips_start       ON trips(start_date);
CREATE INDEX idx_bookings_user     ON bookings(user_id);
CREATE INDEX idx_bookings_trip     ON bookings(trip_id);
CREATE INDEX idx_bookings_status   ON bookings(status);
CREATE INDEX idx_travellers_book   ON booking_travellers(booking_id);
CREATE INDEX idx_history_booking   ON booking_status_history(booking_id);

-- Seats left on a trip = capacity minus travellers on bookings that are not cancelled
CREATE VIEW trip_availability AS
SELECT t.trip_id,
       t.capacity,
       t.capacity - COALESCE(SUM(CASE WHEN b.status <> 'Cancelled' THEN b.num_travellers END), 0) AS seats_left
FROM trips t LEFT JOIN bookings b ON b.trip_id = t.trip_id
GROUP BY t.trip_id;

-- Starting data for the dropdowns
INSERT INTO trip_categories (name) VALUES ('Beach'), ('Cultural'), ('Adventure'), ('City Break');
INSERT INTO room_types (name, surcharge_pct) VALUES ('Shared', 0), ('Double', 15), ('Single', 30);
INSERT INTO destinations (city, country) VALUES
    ('Luxor', 'Egypt'), ('Dahab', 'Egypt'), ('Siwa', 'Egypt'), ('Sharm El Sheikh', 'Egypt'),
    ('Cairo', 'Egypt'), ('Istanbul', 'Turkey'), ('Paris', 'France'), ('Dubai', 'UAE');
