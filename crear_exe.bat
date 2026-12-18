@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo   Creando ArbolGenealogico.exe  (autocontenido)
echo ============================================================
echo.
set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" goto sinpython
if not exist app_arbol_31.pyw goto sinarchivo

echo [1/3] Instalando herramientas de creacion (solo en este PC)...
%PY% -m pip install --upgrade pip pyinstaller pillow
if errorlevel 1 goto errorpip

echo.
echo [2/3] Empaquetando el programa...
copy /Y app_arbol_31.pyw app_arbol_build.py >nul
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name ArbolGenealogico --hidden-import PIL._tkinter_finder app_arbol_build.py
set ERR=%errorlevel%
del app_arbol_build.py >nul 2>nul
if not "%ERR%"=="0" goto errorexe

echo.
echo [3/3] Listo.
echo.
echo   Tu programa esta en:  dist\ArbolGenealogico.exe
echo   Copialo a cualquier Windows 10/11: no necesita Python ni instalar nada.
echo.
pause
exit /b 0

:sinpython
echo No se encontro Python. Hace falta SOLO en este PC para crear el .exe.
echo Descargalo de https://www.python.org/downloads/ y durante la instalacion
echo marca "Add python.exe to PATH". Despues vuelve a ejecutar este archivo.
pause
exit /b 1

:sinarchivo
echo Falta el archivo app_arbol_31.pyw en esta carpeta. Colocalo junto a este .bat.
pause
exit /b 1

:errorpip
echo No se pudieron instalar las herramientas. Revisa tu conexion a internet.
pause
exit /b 1

:errorexe
echo Hubo un error al crear el .exe. Copia el mensaje de arriba para poder ayudarte.
pause
exit /b 1
