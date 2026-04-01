import sys
import os

# Garante que o diretório do projeto está no path
sys.path.insert(0, os.path.dirname(__file__))

from app import app

if __name__ == "__main__":
    app.run()
