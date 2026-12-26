from datetime import datetime

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

import sandbox
from config import Config
from models import Database, ParkingLot, ParkingSpot, Reservation, User

app = Flask(__name__)
app.config.from_object(Config)

MAX_BAYS = 200
DEMO_USERS = {'driver': 2, 'admin': 1}


def admin_hash():
    password = app.config['ADMIN_PASSWORD']
    return generate_password_hash(password) if password else '!'


db = Database(app.config['DATABASE_PATH'], admin_hash, connect=sandbox.connect if app.config['SANDBOX'] else None)
if app.config['SANDBOX']:
    sandbox.init_sandbox(app, db.create)
user_model = User(db)
parking_lot_model = ParkingLot(db)
parking_spot_model = ParkingSpot(db)
reservation_model = Reservation(db)


@app.before_request
def drop_stale_login():
    """The demo's data resets, so a signed-in account may no longer exist."""
    if request.endpoint == 'static' or 'user_id' not in session:
        return
    user = user_model.get_user_by_id(session['user_id'])
    if not user or user['username'] != session.get('username'):
        for key in ('user_id', 'username', 'role'):
            session.pop(key, None)
        flash('The demo data was reset, so please sign in again.', 'info')
        return redirect(url_for('index'))


def sign_in(user):
    session['user_id'] = user['id']
    session['username'] = user['username']
    session['role'] = user['role']
    return redirect(url_for('admin_dashboard' if user['role'] == 'admin' else 'user_dashboard'))


def parse_time(value):
    return datetime.fromisoformat(value.replace('Z', '')) if value else None


@app.template_filter('inr')
def inr(value):
    return f'₹{value or 0:,.0f}'


@app.template_filter('duration')
def duration(visit):
    end = parse_time(visit['leaving_timestamp']) or datetime.utcnow()
    minutes = max(0, int((end - parse_time(visit['parking_timestamp'])).total_seconds() // 60))
    return f'{minutes // 60}h {minutes % 60:02d}m' if minutes >= 60 else f'{minutes}m'


@app.template_filter('iso')
def iso(value):
    return value.replace(' ', 'T') + 'Z' if value else ''


def lot_form():
    """Read the create/edit form. Returns None when the numbers make no sense."""
    try:
        price, bays = float(request.form['price_per_hour']), int(request.form['max_spots'])
    except (KeyError, ValueError):
        return None
    text = [request.form.get(k, '').strip() for k in ('name', 'address', 'pin_code')]
    if not all(text) or not 0 <= price <= 10000 or not 1 <= bays <= MAX_BAYS:
        return None
    return (*text, price, bays)


@app.post('/demo/<role>')
def demo_login(role):
    if role not in DEMO_USERS:
        abort(404)
    user = user_model.get_user_by_id(DEMO_USERS[role])
    if not user:
        abort(404)
    return sign_in(user)


@app.post('/demo/reset')
def demo_reset():
    if app.config['SANDBOX']:
        sandbox.reset()
        flash('Sample data is back to how it started.', 'info')
    return redirect(url_for('index'))


@app.route('/')
def index():
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('admin_dashboard'))
        else:
            return redirect(url_for('user_dashboard'))
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = user_model.get_user_by_username(username)
        
        if user and user_model.verify_password(user, password):
            return sign_in(user)
        flash('That username and password don\'t match.', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        user_id = user_model.create_user(username, email, password)
        
        if user_id:
            flash('Account made. You can sign in now.', 'success')
            return redirect(url_for('login'))
        else:
            flash('That username or email is already in use.', 'danger')
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    for key in ('user_id', 'username', 'role'):
        session.pop(key, None)
    return redirect(url_for('index'))

@app.route('/admin/dashboard')
def admin_dashboard():
    if session.get('role') != 'admin':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    lots = parking_lot_model.get_all_lots()
    users = user_model.get_all_users()
    reservations = reservation_model.get_all_reservations()
    
    # Statistics
    total_lots = len(lots)
    total_spots = sum(lot['total_spots'] or 0 for lot in lots)
    occupied_spots = sum(lot['occupied_spots'] or 0 for lot in lots)
    total_users = len([u for u in users if u['role'] == 'user'])
    
    stats = {
        'total_lots': total_lots,
        'total_spots': total_spots,
        'occupied_spots': occupied_spots,
        'available_spots': total_spots - occupied_spots,
        'total_users': total_users,
        'active_reservations': len([r for r in reservations if r['status'] == 'active'])
    }
    
    return render_template('admin/dashboard.html', 
                         lots=lots, 
                         users=users, 
                         reservations=reservations,
                         stats=stats,
                         takings=reservation_model.daily_takings())

@app.route('/admin/lot/create', methods=['GET', 'POST'])
def admin_create_lot():
    if session.get('role') != 'admin':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        values = lot_form()
        if not values:
            flash(f'Check the numbers. A car park can have 1 to {MAX_BAYS} bays.', 'danger')
            return redirect(request.url)
        
        lot_id = parking_lot_model.create_lot(*values)
        
        if lot_id:
            flash('Car park added.', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Error creating parking lot!', 'danger')
    
    return render_template('admin/lot_form.html', lot=None)

@app.route('/admin/lot/<int:lot_id>/edit', methods=['GET', 'POST'])
def admin_edit_lot(lot_id):
    if session.get('role') != 'admin':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    lot = parking_lot_model.get_lot_by_id(lot_id)
    if not lot:
        flash('Parking lot not found!', 'danger')
        return redirect(url_for('admin_dashboard'))
    
    if request.method == 'POST':
        values = lot_form()
        if not values:
            flash(f'Check the numbers. A car park can have 1 to {MAX_BAYS} bays.', 'danger')
            return redirect(request.url)
        
        if parking_lot_model.update_lot(lot_id, *values):
            flash('Changes saved.', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Cars are parked in the bays you want to remove, so nothing was changed.', 'danger')
    
    return render_template('admin/lot_form.html', lot=lot)

@app.post('/admin/lot/<int:lot_id>/delete')
def admin_delete_lot(lot_id):
    if session.get('role') != 'admin':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    if parking_lot_model.delete_lot(lot_id):
        flash('Car park removed.', 'success')
    else:
        flash("Cars are still parked there, so it can't be removed yet.", 'danger')
    
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/lot/<int:lot_id>/spots')
def admin_view_spots(lot_id):
    if session.get('role') != 'admin':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    lot = parking_lot_model.get_lot_by_id(lot_id)
    if not lot:
        abort(404)
    spots = parking_spot_model.get_spots_by_lot(lot_id)
    
    return render_template('admin/view_spots.html', lot=lot, spots=spots)

@app.route('/user/dashboard')
def user_dashboard():
    if session.get('role') != 'user':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    user_id = session.get('user_id')
    lots = parking_lot_model.get_all_lots()
    reservations = reservation_model.get_user_reservations(user_id)
    active_reservation = reservation_model.get_active_reservation(user_id)
    
    return render_template('user/dashboard.html', 
                         lots=lots, 
                         reservations=reservations,
                         active_reservation=active_reservation)

@app.post('/user/book/<int:lot_id>')
def user_book_spot(lot_id):
    if session.get('role') != 'user':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    user_id = session.get('user_id')
    
    # Check if user already has an active reservation
    active_reservation = reservation_model.get_active_reservation(user_id)
    if active_reservation:
        flash("You're already parked somewhere. Leave that bay first.", 'warning')
        return redirect(url_for('user_dashboard'))
    
    # Use the bay the driver picked, or the first free one if they didn't pick
    chosen = request.form.get('spot_id', type=int)
    if chosen:
        available_spot = next((s for s in parking_spot_model.get_spots_by_lot(lot_id)
                               if s['id'] == chosen and s['status'] == 'A'), None)
    else:
        available_spot = parking_spot_model.get_available_spot(lot_id)
    
    if available_spot:
        if parking_spot_model.book_spot(available_spot['id'], user_id):
            flash(f"You're parked in bay {available_spot['spot_number']}.", 'success')
        else:
            flash('Error booking parking spot!', 'danger')
    else:
        flash('That bay has just been taken. Pick another one.', 'warning')
    
    return redirect(url_for('user_dashboard'))

@app.post('/user/release/<int:spot_id>')
def user_release_spot(spot_id):
    if session.get('role') != 'user':
        flash('Sign in with the right account to see that page.', 'warning')
        return redirect(url_for('index'))
    
    user_id = session.get('user_id')
    cost = parking_spot_model.release_spot(spot_id, user_id)
    
    if cost is not None:
        flash(f'Paid {inr(cost)}. Drive safely.', 'success')
    else:
        flash('Error releasing parking spot!', 'danger')
    
    return redirect(url_for('user_dashboard'))

@app.route('/api/lots/<int:lot_id>/spots')
def api_spots(lot_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Sign in first'}), 403
    is_admin = session.get('role') == 'admin'
    return jsonify([{
        'id': s['id'],
        'number': s['spot_number'],
        'taken': s['status'] == 'O',
        'mine': s['user_id'] == session['user_id'],
        'driver': s['username'] if is_admin else None,
        'since': iso(s['parking_timestamp']) if is_admin else None,
    } for s in parking_spot_model.get_spots_by_lot(lot_id)])


# API endpoints for charts data
@app.route('/api/admin/stats')
def api_admin_stats():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Access denied'}), 403
    
    lots = parking_lot_model.get_all_lots()
    
    # Prepare data for charts
    lot_names = [lot['prime_location_name'] for lot in lots]
    lot_occupancy = [lot['occupied_spots'] or 0 for lot in lots]
    lot_capacity = [lot['total_spots'] or 0 for lot in lots]
    
    return jsonify({
        'lot_names': lot_names,
        'lot_occupancy': lot_occupancy,
        'lot_capacity': lot_capacity
    })

@app.route('/api/user/stats')
def api_user_stats():
    if session.get('role') != 'user':
        return jsonify({'error': 'Access denied'}), 403
    
    user_id = session.get('user_id')
    reservations = reservation_model.get_user_reservations(user_id)
    
    # Calculate statistics
    total_reservations = len(reservations)
    total_cost = sum(r['parking_cost'] or 0 for r in reservations)
    active_count = len([r for r in reservations if r['status'] == 'active'])
    
    return jsonify({
        'total_reservations': total_reservations,
        'total_cost': total_cost,
        'active_reservations': active_count
    })

if __name__ == '__main__':
    app.run(debug=True)
