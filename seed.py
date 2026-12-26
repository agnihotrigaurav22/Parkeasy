"""Made-up sample data, dated relative to now so the app always looks in use."""
import random
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

LOTS = [
    ('Station Road', 'Opposite platform 1', '302006', 40, 24),
    ('Sector 17 Plaza', 'Basement level', '160017', 60, 36),
    ('Lake View', 'North gate, Lake Drive', '160001', 30, 20),
    ('Old Market', 'Behind the clock tower', '302002', 25, 16),
]
DRIVERS = ['driver', 'asha', 'vikram', 'meera', 'kabir', 'nisha', 'rohan', 'tara', 'dev', 'leela',
           'imran', 'sana', 'arjun', 'pooja', 'farah', 'neel', 'ritu', 'om', 'zoya', 'manav',
           'kiran', 'jaya', 'samir', 'diya', 'varun', 'anu', 'harsh', 'mira', 'yash', 'ila',
           'raghav', 'simran', 'tariq', 'veda', 'karan', 'noor', 'aditi', 'joel', 'ekta', 'parth',
           'reema', 'sahil', 'uma', 'gopal', 'lata', 'bina', 'chirag', 'hema', 'jatin', 'kavya']
FULLNESS = [.6, .5, .35, .62]


def stamp(moment):
    return moment.strftime('%Y-%m-%d %H:%M:%S')


def seed(conn, admin_hash, when=None):
    """You can sign in as admin and driver. '!' is not a valid hash, so the other accounts can't be used."""
    rng, now = random.Random(17), when or datetime.utcnow()
    conn.execute("INSERT INTO users (username, email, password_hash, role, created_at) VALUES ('admin', 'admin@example.com', ?, 'admin', ?)",
                 (admin_hash, stamp(now - timedelta(days=90))))
    for i, name in enumerate(DRIVERS):
        conn.execute("INSERT INTO users (username, email, password_hash, role, created_at) VALUES (?, ?, ?, 'user', ?)",
                     (name, f'{name}@example.com', generate_password_hash('driver123') if name == 'driver' else '!', stamp(now - timedelta(days=60 - i, hours=i))))
    drivers = list(range(3, len(DRIVERS) + 2))
    rng.shuffle(drivers)

    spots = {}
    for lot_id, (name, address, pin, price, size) in enumerate(LOTS, 1):
        conn.execute('INSERT INTO parking_lots (prime_location_name, address, pin_code, price_per_hour, maximum_number_of_spots, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                     (name, address, pin, price, size, stamp(now - timedelta(days=80 - lot_id))))
        for number in range(1, size + 1):
            cur = conn.execute("INSERT INTO parking_spots (lot_id, spot_number, status, created_at) VALUES (?, ?, 'A', ?)", (lot_id, number, stamp(now)))
            spots.setdefault(lot_id, []).append(cur.lastrowid)

    # Finished visits over the last fortnight. User 2 is the demo driver.
    for day in range(14, 0, -1):
        for _ in range(rng.randint(7, 15)):
            lot_id = rng.choices([1, 2, 3, 4], [4, 5, 2, 3])[0]
            start = now - timedelta(days=day, hours=rng.uniform(-6, 6))
            add_visit(conn, rng.choice(spots[lot_id]), rng.choice(drivers), start, rng.uniform(.5, 6), LOTS[lot_id - 1][3])
    for _ in range(9):  # and a few that ended today
        lot_id, hours = rng.randint(1, 4), rng.uniform(.5, 3)
        add_visit(conn, rng.choice(spots[lot_id]), rng.choice(drivers), now - timedelta(hours=hours, minutes=rng.randint(2, 90)), hours, LOTS[lot_id - 1][3])
    for day, lot_id, hours in [(12, 1, 2.2), (9, 2, 3.5), (6, 2, 1.1), (4, 4, .7), (2, 3, 4.1)]:
        add_visit(conn, rng.choice(spots[lot_id]), 2, now - timedelta(days=day, hours=5), hours, LOTS[lot_id - 1][3])

    # Cars parked right now.
    for lot_id, share in enumerate(FULLNESS, 1):
        for spot_id in rng.sample(spots[lot_id], round(len(spots[lot_id]) * share)):
            if not drivers:
                break
            conn.execute("INSERT INTO reservations (spot_id, user_id, parking_timestamp, status) VALUES (?, ?, ?, 'active')",
                         (spot_id, drivers.pop(), stamp(now - timedelta(minutes=rng.randint(4, 320)))))
            conn.execute("UPDATE parking_spots SET status = 'O' WHERE id = ?", (spot_id,))
    conn.commit()


def add_visit(conn, spot_id, user_id, start, hours, price):
    conn.execute("INSERT INTO reservations (spot_id, user_id, parking_timestamp, leaving_timestamp, parking_cost, status) VALUES (?, ?, ?, ?, ?, 'completed')",
                 (spot_id, user_id, stamp(start), stamp(start + timedelta(hours=hours)), round(max(1, hours) * price, 2)))
