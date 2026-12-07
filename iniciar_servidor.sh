#!/bin/sh
# Inicia el servidor del juego (LAN). Deja esta terminal abierta mientras se juega.
cd "$(dirname "$0")" && python3 server.py
