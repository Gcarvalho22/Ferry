import sys
import os

# Adicionar a pasta do projeto ao path
path = os.path.dirname(os.path.abspath(__file__))
if path not in sys.path:
    sys.path.insert(0, path)

from app import app as application

if __name__ == '__main__':
    application.run()