# Tic Tac Toe 3D (4×4×4) — multijugador LAN y WAN

Juego de tres en raya tridimensional (tablero de 64 casillas, gana quien alinee 4) para 2 jugadores
por red local (LAN) o por Internet (WAN), con modo contra Bot para cuando no hay rival.

- **Lenguaje:** Python 3.10 o superior (probado en 3.11 y 3.13). Interfaz: `tkinter`.
- **Dependencias:** ninguna. Todo usa la biblioteca estándar (incluido el WebSocket, en `ws.py`).
  No hay nada que instalar con `pip`.
- **Costo del despliegue WAN:** $0 (Render, plan gratuito). Ver `docs/TUTORIAL_WAN.md`.

## Contenido

| Archivo | Para qué sirve |
|---|---|
| `juego.py` | El juego (ventana). Menú: Bot, 2 jugadores en el mismo PC, conectar a servidor, crear partida LAN |
| `server.py` | Servidor multijugador (LAN y WAN). Es el mismo para ambos |
| `logica.py` | Reglas: tablero 4×4×4, turnos, validación, las 76 líneas ganadoras, empate |
| `bot.py` | Oponente automático (Fácil / Medio / Difícil) |
| `red.py` | Conexión del juego con el servidor (hilo aparte, reintentos) |
| `ws.py` | WebSocket (RFC 6455) escrito con solo la biblioteca estándar |
| `render.yaml`, `requirements.txt` | Despliegue gratuito en Render |
| `crear_exe.bat`, `crear_exe_servidor.bat` | Generan `Juego.exe` / `Servidor.exe` (PyInstaller) |
| `iniciar_servidor.bat` / `.sh` | Atajo para arrancar `server.py` |
| `tests/` | Pruebas automáticas (37) |
| `docs/TUTORIAL_WAN.md` | Servicio WAN, instalación paso a paso, puertos, errores comunes |

## Ejecutar

```
python juego.py
```

(En Windows también `py juego.py`. En Linux, si falta tkinter: `sudo apt install python3-tk`.)

### 1. Jugar solo (sin red)
Menú → elige la dificultad → **Jugar contra el Bot**. También hay **2 jugadores (mismo PC)**.
Niveles: **Fácil** juega al azar pero gana si puede; **Medio** además bloquea tus 3-en-línea y elige
la casilla con más potencial sobre las 76 líneas; **Difícil** suma una búsqueda (minimax con poda
alfa-beta) que detecta dobles amenazas.

### 2. LAN (misma red / mismo Wi-Fi) — 2 computadoras
1. **PC anfitrión:** `python juego.py` → **Crear partida LAN**. Este PC hace de servidor *y* juega.
   En pantalla aparece la IP a la que debe conectarse el rival (ej. `192.168.1.20:8765`).
2. **PC rival:** `python juego.py` → en *Servidor* escribe esa IP (ej. `192.168.1.20`) → **Conectar a un servidor**.
3. Ambos deben usar la misma **Sala** (por defecto `sala1`).

Variante con servidor dedicado (3 PCs): en un PC `python server.py`; los otros dos se conectan
con **Conectar a un servidor** escribiendo la IP de ese PC. A diferencia de otras versiones,
el servidor y un jugador **sí pueden estar en el mismo PC**.

> **Firewall de Windows:** la primera vez aparece un aviso de `python.exe`; marca **Redes privadas**
> y *Permitir*. Si no apareció, ábrelo a mano (CMD como administrador):
> `netsh advfirewall firewall add rule name="TicTacToe3D" dir=in action=allow protocol=TCP localport=8765`
>
> **Tu IP:** `ipconfig` → "Dirección IPv4" (ej. `192.168.1.20`). El servidor también la muestra al arrancar.

### 3. WAN (Internet, redes distintas)
Se despliega `server.py` en Render (gratis) y ambos jugadores escriben su dirección
(`mi-juego.onrender.com`) en *Servidor*. Pasos completos en **`docs/TUTORIAL_WAN.md`**.

## Reglas implementadas
- Tablero 4×4×4 (64 casillas), 2 jugadores: **X** (azul) y **O** (roja). Índice `i = z*16 + y*4 + x`.
- Alternancia de turnos; se rechazan casillas ocupadas, fuera de rango y jugadas fuera de turno.
- **76 líneas ganadoras:** 48 por ejes + 24 diagonales de plano + 4 diagonales espaciales. Se generan
  por código (`logica.py`) y las pruebas verifican que cada una gana y que 3 en línea no gana.
- Empate con las 64 casillas llenas. La línea ganadora se resalta en amarillo sobre rojo.
- **Reinicio sin reiniciar el servidor:** al terminar, cada jugador pulsa *Jugar otra vez*; cuando
  aceptan los dos, el tablero se limpia y abre el otro jugador.
- **Desconexión:** si un jugador se va, el otro ve "Rival desconectado" y puede esperar a otro
  rival o jugar contra el Bot. Si se cae el servidor, el jugador ve el aviso (sin cuelgues).
- Capas en pantalla: Z=0 abajo a la izquierda … Z=3 arriba a la derecha (como el código del profesor).

## Arquitectura
Cliente-servidor con **servidor autoritativo**: el servidor guarda el único estado de la partida
(tablero, turno, resultado), valida cada jugada y envía el estado a ambos jugadores. Los clientes
solo dibujan lo recibido, por eso siempre ven lo mismo. Cada partida vive en una *sala*; varias
parejas pueden compartir un servidor.

Protocolo: mensajes JSON de texto sobre WebSocket.

```
cliente → servidor   {"t":"join","sala":"sala1","nombre":"Ana"}   {"t":"move","i":37}   {"t":"rematch"}   {"t":"ping"}
servidor → cliente   {"t":"welcome","you":0,"marca":"X","sala":"sala1"}
                     {"t":"estado","tablero":[64 enteros],"turno":0,"estado":"jugando|esperando|ganada|empate",
                      "ganador":null,"linea":null,"jugadores":["Ana",null],"revancha":[false,false],"aviso":null}
                     {"t":"error","msg":"..."}   {"t":"pong"}
```

¿Por qué WebSocket? Los servicios gratuitos de la nube solo exponen HTTP/HTTPS (no TCP crudo).
WebSocket arranca como una petición HTTP y luego queda como canal bidireccional, y el mismo
servidor sirve en LAN (`ws://IP:8765`) y en WAN (`wss://dominio`, cifrado).

## Seguridad y calidad
- Toda jugada se valida en el servidor (turno, rango, casilla libre); el cliente no es de fiar.
- Límites: mensajes ≤ 16 KB, anti-spam (40 mensajes / 5 s), desconexión por inactividad (75 s),
  máx. 200 salas, nombre de sala solo `A-Z a-z 0-9 _ -`, nombre de jugador saneado.
- WAN por `wss://` (TLS lo pone Render). En LAN `ws://` no va cifrado: úsalo solo en redes de confianza.
- El proyecto **no contiene contraseñas, tokens ni claves**. `render.yaml` no lleva secretos.
- Un cliente malformado no tumba el servidor (probado con tramas inválidas, mensajes gigantes, cortes bruscos).

## Pruebas automáticas
```
pip install pytest
python -m pytest tests -q          # 37 pruebas, ~25 s
```
Cubren reglas (76 líneas, empate, turnos), bot, servidor (partida completa, reinicio, desconexión,
salas, entradas maliciosas), WebSocket (RFC 6455, TLS/`wss`), interoperabilidad con un cliente
WebSocket real (Node.js, se omite si no está instalado) y la interfaz con un tkinter simulado.

## Generar el ejecutable (Windows)
```
pip install pyinstaller
crear_exe.bat              →  dist\Juego.exe
crear_exe_servidor.bat     →  dist\Servidor.exe   (opcional)
```

## Problemas frecuentes
| Síntoma | Causa / solución |
|---|---|
| "Conexión rechazada" en LAN | El servidor no está abierto, IP/puerto incorrectos o el firewall bloquea el 8765 (ver arriba) |
| "No se pudo abrir el puerto 8765" al crear partida | Ya hay un servidor abierto en ese PC (`server.py`). Ciérralo o conéctate a `localhost` |
| "Conectando… intento 2/4" en WAN | Render "despierta" el servicio (tarda hasta ~1 min tras 15 min sin uso). Espera o abre antes la URL en el navegador |
| "La sala 'X' ya tiene 2 jugadores" | Usa otro nombre de sala |
| "No se encontró esa dirección" | Error al escribir el dominio/IP; en WAN usa el dominio de Render sin `/` final |
| Dos jugadores no se ven | Deben usar el **mismo servidor y la misma sala** |

## Integridad académica
Recuerda que en la defensa debes poder **explicar, ejecutar y modificar** tu programa (rúbrica:
"Calidad, seguridad y defensa"). Lee los comentarios de cada archivo; `logica.py` (reglas) y
`server.py` (estado y turnos) son los puntos clave para explicar.
