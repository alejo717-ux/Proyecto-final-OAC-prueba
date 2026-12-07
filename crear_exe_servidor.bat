@echo off
REM (Opcional) Crea Servidor.exe para quien no tenga Python en el PC anfitrion.
cd /d "%~dp0"
pyinstaller --onefile --name Servidor --icon cubo.ico server.py
echo.
echo Listo: dist\Servidor.exe
pause
