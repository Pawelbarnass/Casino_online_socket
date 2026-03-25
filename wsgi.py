import sys
import os

# Dodajemy ścieżkę do projektu do ścieżek Pythona
project_home = '/home/pbarnas/my_app'
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Importujemy TYLKO funkcję-fabrykę
from app import create_app

# Tworzymy aplikację, wywołując fabrykę.
# To jest obiekt, który serwer Apache/mod_wsgi będzie obsługiwał.
application = create_app()
