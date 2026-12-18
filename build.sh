#!/usr/bin/env bash
# build.sh — Script para crear ejecutable de Genmodi en Linux/macOS
# Uso: ./build.sh
# Genera: dist/genmodi (ejecutable standalone)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

MAIN_FILE="genmodi_3_6.pyw"
APP_NAME="genmodi"

echo "============================================================"
echo "  Creando $APP_NAME (autocontenido) para Linux/macOS"
echo "============================================================"
echo

# Verificar Python
if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v python >/dev/null 2>&1; then
    PY=python
else
    echo "❌ No se encontró Python 3. Instálalo con tu gestor de paquetes."
    echo "   Ubuntu/Debian: sudo apt install python3 python3-tk python3-venv"
    echo "   Fedora:        sudo dnf install python3 python3-tkinter"
    echo "   Arch:          sudo pacman -S python tk"
    echo "   macOS:         brew install python-tk"
    exit 1
fi

echo "✓ Python: $($PY --version)"

# Verificar tkinter
if ! $PY -c "import tkinter" 2>/dev/null; then
    echo "❌ Falta tkinter. Instálalo:"
    echo "   Ubuntu/Debian: sudo apt install python3-tk"
    echo "   Fedora:        sudo dnf install python3-tkinter"
    echo "   Arch:          sudo pacman -S tk"
    echo "   macOS:         brew install python-tk"
    exit 1
fi
echo "✓ tkinter disponible"

# Verificar archivo principal
if [[ ! -f "$MAIN_FILE" ]]; then
    echo "❌ No se encuentra $MAIN_FILE en $(pwd)"
    exit 1
fi
echo "✓ Archivo principal: $MAIN_FILE"

# Crear entorno virtual temporal para build limpio
VENV_DIR=".venv_build"
echo
echo "[1/4] Preparando entorno de build..."
$PY -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

echo "[2/4] Instalando dependencias de build..."
pip install --upgrade pip >/dev/null
pip install pyinstaller pillow >/dev/null

echo "[3/4] Empaquetando con PyInstaller..."
# --windowed: no abre consola (equivalente a .pyw / --noconsole)
# --onefile:  un solo ejecutable
# --clean:    limpia caché antes de construir
# --noconfirm: sobrescribe sin preguntar
pyinstaller --noconfirm --clean --onefile --windowed \
    --name "$APP_NAME" \
    --hidden-import PIL._tkinter_finder \
    "$MAIN_FILE"

echo "[4/4] Limpiando..."
deactivate
rm -rf "$VENV_DIR"
rm -rf build/
rm -f *.spec

echo
echo "============================================================"
echo "  ✅ Listo. Ejecutable en: dist/$APP_NAME"
echo "============================================================"
echo
echo "Para distribuir: copia dist/$APP_NAME a cualquier Linux compatible"
echo "(misma arquitectura glibc). Funciona sin Python instalado."
echo
echo "Nota: En Linux, el ejecutable usa las bibliotecas del sistema (glibc,"
echo "libX11, etc.). Para máxima portabilidad, compila en la versión más"
echo "antigua de glibc que vayas a soportar (ej. Ubuntu 20.04 / CentOS 7)."