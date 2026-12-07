@echo off
REM Crea Juego.exe (ejecutable de Windows) con PyInstaller. Requiere:  pip install pyinstaller
cd /d "%~dp0"
pyinstaller --onefile --noconsole --name Juego --icon cubo.ico --add-data "cubo.ico;." juego.py
echo.
echo Listo: el ejecutable esta en la carpeta dist\Juego.exe
pause
