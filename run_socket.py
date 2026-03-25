import os
import eventlet
eventlet.monkey_patch()

from app import create_app
from sockets import socketio
from models import db

if __name__ == '__main__':
    app = create_app()

    with app.app_context():
        print(">>> Sprawdzanie i tworzenie bazy danych (jeśli konieczne)...")
        try:
            os.makedirs(app.instance_path)
        except OSError:
            pass
        db.create_all()
        print(">>> Baza danych gotowa.")

    print(">>> Uruchamianie serwera WebSocket na porcie 62345...")
    socketio.run(app, host='127.0.0.1', port=62345)
