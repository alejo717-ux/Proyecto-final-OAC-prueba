@echo off
REM Inicia el servidor del juego (LAN). Deja esta ventana abierta mientras se juega.
cd /d "%~dp0"
python server.py
pause
