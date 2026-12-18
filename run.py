#!/usr/bin/env python3
"""
Punto de entrada simple para Genmodi.
Uso: python run.py
"""
import sys
import os

# Añadir el directorio del script al path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Importar y ejecutar la aplicación principal
import genmodi_3_6

if __name__ == "__main__":
    genmodi_3_6.main()