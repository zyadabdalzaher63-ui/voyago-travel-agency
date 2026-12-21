# Voyago Travel Agency (Flask + SQLite)

## Run it
1. Install Python 3.9 or newer.
2. In this folder run:
       pip install -r requirements.txt
       python app.py
   (on Windows you can double-click start.bat instead)
3. Open http://127.0.0.1:5000

The first run creates `travel_agency.db` from `schema.sql`, adds two demo accounts and 8 sample trips.
To start over, stop the app and delete `travel_agency.db`.

## Demo accounts (change or replace them before showing anyone else)
| Role     | Email                | Password    |
|----------|----------------------|-------------|
| Agent    | agent@example.com    | agent123    |
| Customer | customer@example.com | customer123 |

## The four functions
1. Accounts (TA-8 to TA-12): sign up, log in, log out, view and edit your profile, change password.
   Customers sign up themselves; agents work for the agency.
2. Browse and search trips (TA-13, TA-14): filter by destination, trip type, departure date and
   maximum price; sort by date or price. Seats left are worked out from the bookings.
3. Book a trip: choose travellers (1-10) and room type, enter every traveller's name and see the
   total before booking. The server checks seats and works out the price itself.
4. Manage bookings: customers see only their own bookings and can cancel before departure;
   agents see all bookings, confirm pending ones and can cancel. Every change is saved in the
   booking's status history. Agents can also add trips and hide or show them.

## Database (schema.sql)
users, destinations, trip_categories, trips, room_types, bookings, booking_travellers,
booking_status_history, plus the view trip_availability (seats left per trip).

## Security built in
Passwords are hashed, all SQL uses parameters, pages escape user text, every form has a CSRF
token, and each page checks the user's role on the server.

## Files
app.py (routes), schema.sql (database), templates/ (pages), static/style.css (design)
