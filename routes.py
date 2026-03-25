from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, current_user, login_required
from models import db, User, PokerTable

routes = Blueprint('routes', __name__)

@routes.route('/')
def index():
    tables = PokerTable.query.all()
    return render_template('index.html', tables=tables)

@routes.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('routes.index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if not username or not password:
            flash('Username and password are required.')
            return redirect(url_for('routes.register'))
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash('Username already exists.')
            return redirect(url_for('routes.register'))
        new_user = User(username=username)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash('Registration successful! Please log in.')
        return redirect(url_for('routes.login'))
    return render_template('register.html')

@routes.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('routes.index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('routes.index'))
        else:
            flash('Invalid username or password.')
    return render_template('login.html')

@routes.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('routes.index'))

@routes.route('/create_table', methods=['POST'])
@login_required
def create_table():
    table_name = request.form.get('table_name')
    if table_name:
        existing_table = PokerTable.query.filter_by(name=table_name).first()
        if existing_table:
            flash('Table name already exists.')
        else:
            new_table = PokerTable(name=table_name)
            db.session.add(new_table)
            db.session.commit()
            flash(f'Table {table_name} created successfully!')
    else:
        flash('Table name cannot be empty.')
    return redirect(url_for('routes.index'))

@routes.route('/table/<table_name>')
@login_required
def poker_table(table_name):
    table = PokerTable.query.filter_by(name=table_name).first_or_404()
    return render_template('poker_room.html', table=table, username=current_user.username)
