# Nowa, poprawna zawartość pliku app.py

import os
from flask import Flask
from models import db
from routes import routes
from flask_login import LoginManager
from dotenv import load_dotenv
#from sockets import socketio # Socketio jest tutaj tylko dla spójności, inicjujemy go w fabryce

# 1. Tworzymy obiekty rozszerzeń na zewnątrz, "puste", bez powiązania z aplikacją.
login_manager = LoginManager()
login_manager.login_view = 'routes.login'


# 2. Definiujemy "Fabrykę Aplikacji"
def create_app():
    """Tworzy i konfiguruje instancję aplikacji Flask."""

    # Ładowanie .env przenosimy do środka, aby działo się przy tworzeniu aplikacji
    basedir = os.path.abspath(os.path.dirname(__file__))
    dotenv_path = os.path.join(basedir, '.env')
    load_dotenv(dotenv_path=dotenv_path)

    # Tworzymy instancję aplikacji Flask
    app = Flask(__name__)
    # Konfigurujemy ją
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
    #DB_PATH = 'sqlite:////tmp/casino_database.db'
    #app.config['SQLALCHEMY_DATABASE_URI'] = DB_PATH
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', f'sqlite:///{os.path.join(basedir, "instance", "casino.db")}')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    print(f"!!!!!!!! APLIKACJA UŻYWA BAZY DANYCH: {app.config['SQLALCHEMY_DATABASE_URI']}")

    # 3. Inicjujemy rozszerzenia, wiążąc je z naszą nowo stworzoną aplikacją
    db.init_app(app)
    login_manager.init_app(app)
    from sockets import socketio
    socketio.init_app(app) # Inicjalizujemy SocketIO z aplikacją

    # Rejestrujemy funkcję do ładowania użytkownika
    @login_manager.user_loader
    def load_user(user_id):
        from models import User
        # Używamy kontekstu, aby mieć pewność, że dostęp do bazy jest poprawny
        with app.app_context():
            return User.query.get(int(user_id))

    # Rejestrujemy nasze trasy (routes)
    app.register_blueprint(routes)

    # 4. Zwracamy gotową, w pełni skonfigurowaną aplikację
    return app
