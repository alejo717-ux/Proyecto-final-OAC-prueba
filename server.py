"""
server.py - Servidor del Tic Tac Toe 3D multijugador (LAN y WAN).

Arquitectura: cliente-servidor con servidor AUTORITATIVO.
  * El servidor guarda el único estado real de cada partida (tablero, turno,
    resultado). Valida cada jugada; los clientes solo "dibujan" lo que el
    servidor les envía. Así ambos jugadores siempre ven lo mismo.
  * Cada partida vive en una "sala" (nombre corto). Dos jugadores por sala.
    Con salas distintas, varias parejas pueden usar el mismo servidor.
  * Reinicio sin reiniciar el servidor: al terminar una partida, cuando los
    DOS jugadores aceptan "jugar otra vez", el servidor limpia el tablero.
  * Si un jugador se desconecta, el otro es avisado y queda esperando rival.

Protocolo (mensajes JSON de texto sobre WebSocket):
  cliente -> servidor
      {"t":"join","sala":"sala1","nombre":"Ana"}   entrar a una sala
      {"t":"move","i":37}                          jugar en la casilla 37
      {"t":"rematch"}                              pedir otra partida
      {"t":"ping"}                                 mantener viva la conexión
  servidor -> cliente
      {"t":"welcome","you":0|1,"marca":"X"|"O","sala":"sala1"}
      {"t":"estado", ...}   tablero, turno, estado, ganador, línea, ...
      {"t":"error","msg":"..."}
      {"t":"pong"}

Uso:
      python server.py                 (puerto 8765, o el de la variable PORT)
      python server.py --puerto 9000
"""

import argparse
import asyncio
import json
import os
import re
import socket
import sys
import threading
import time

import ws
from logica import Partida, CASILLAS, MARCAS, SIMBOLO

MAX_SALAS = 200               # límite de partidas simultáneas
TIMEOUT_INACTIVIDAD = 75      # s sin recibir nada -> se cierra (el cliente envía ping c/20 s)
MAX_MENSAJES_POR_VENTANA = 40  # anti-spam: mensajes permitidos...
VENTANA_SEGUNDOS = 5           # ...cada esta cantidad de segundos
RE_SALA = re.compile(r"^[A-Za-z0-9_-]{1,20}$")

SALAS = {}


def log(*args):
    print(time.strftime("[%H:%M:%S]"), *args, flush=True)


class Jugador:
    def __init__(self, conn, slot, nombre, sala):
        self.conn, self.slot, self.nombre, self.sala = conn, slot, nombre, sala


class Sala:
    def __init__(self, nombre):
        self.nombre = nombre
        self.jugadores = [None, None]      # posición 0 = X, posición 1 = O
        self.partida = Partida(0)
        self.revancha = [False, False]
        self.siguiente_inicio = 1          # quién abrirá la PRÓXIMA partida
        self.aviso = None

    def cantidad(self):
        return sum(j is not None for j in self.jugadores)

    def estado_sala(self):
        return "esperando" if self.cantidad() < 2 else self.partida.estado

    def mensaje_estado(self):
        p = self.partida
        return json.dumps({
            "t": "estado",
            "tablero": p.tablero,
            "turno": p.turno,
            "estado": self.estado_sala(),
            "ganador": p.ganador,
            "linea": p.linea,
            "jugadores": [j.nombre if j else None for j in self.jugadores],
            "revancha": self.revancha,
            "aviso": self.aviso,
        }, separators=(",", ":"))

    async def difundir(self):
        """Envía el estado actual a los dos jugadores (si están)."""
        texto = self.mensaje_estado()
        await asyncio.gather(*(j.conn.enviar(texto) for j in self.jugadores if j))


async def enviar_json(conn, obj):
    await conn.enviar(json.dumps(obj, separators=(",", ":")))


async def enviar_error(conn, msg):
    await enviar_json(conn, {"t": "error", "msg": msg})


def limpiar_nombre(valor):
    if not isinstance(valor, str):
        return "Jugador"
    nombre = "".join(c for c in valor if c.isprintable()).strip()[:16]
    return nombre or "Jugador"


async def unir(conn, msg):
    """Procesa el mensaje 'join'. Devuelve el Jugador o None si no pudo entrar."""
    sala_nombre = msg.get("sala") or "sala1"
    if not isinstance(sala_nombre, str) or not RE_SALA.match(sala_nombre):
        await enviar_error(conn, "Nombre de sala inválido (letras, números, - y _; máx. 20)")
        return None
    sala = SALAS.get(sala_nombre)
    if sala is None:
        if len(SALAS) >= MAX_SALAS:
            await enviar_error(conn, "El servidor está lleno, intenta más tarde")
            return None
        sala = SALAS[sala_nombre] = Sala(sala_nombre)
    if sala.cantidad() >= 2:
        await enviar_error(conn, f"La sala '{sala_nombre}' ya tiene 2 jugadores")
        return None
    slot = 0 if sala.jugadores[0] is None else 1
    jugador = Jugador(conn, slot, limpiar_nombre(msg.get("nombre")), sala)
    sala.jugadores[slot] = jugador
    if sala.cantidad() == 2:
        # Empieza una partida nueva y limpia
        sala.partida.reiniciar(0)
        sala.revancha = [False, False]
        sala.siguiente_inicio = 1
        sala.aviso = None
    else:
        sala.aviso = None
    log(f"{jugador.nombre} entró a '{sala_nombre}' como {SIMBOLO[MARCAS[slot]]}")
    await enviar_json(conn, {"t": "welcome", "you": slot,
                             "marca": SIMBOLO[MARCAS[slot]], "sala": sala_nombre})
    await sala.difundir()
    return jugador


async def salir(jugador):
    sala = jugador.sala
    if sala.jugadores[jugador.slot] is not jugador:
        return
    sala.jugadores[jugador.slot] = None
    log(f"{jugador.nombre} salió de '{sala.nombre}'")
    sala.partida.reiniciar(0)
    sala.revancha = [False, False]
    sala.siguiente_inicio = 1
    if sala.cantidad() == 0:
        SALAS.pop(sala.nombre, None)
        return
    sala.aviso = "Rival desconectado. Esperando otro rival..."
    await sala.difundir()


async def procesar(jugador, msg):
    sala, tipo = jugador.sala, msg.get("t")
    if tipo == "ping":
        await enviar_json(jugador.conn, {"t": "pong"})
    elif tipo == "move":
        if sala.estado_sala() == "esperando":
            await enviar_error(jugador.conn, "Esperando a otro jugador")
            return
        ok, motivo = sala.partida.jugar(jugador.slot, msg.get("i"))
        if not ok:
            await enviar_error(jugador.conn, motivo)
            return
        sala.aviso = None
        p = sala.partida
        if p.estado != "jugando":
            log(f"sala '{sala.nombre}': {'ganó ' + jugador.nombre if p.estado == 'ganada' else 'empate'}")
        await sala.difundir()
    elif tipo == "rematch":
        if sala.estado_sala() not in ("ganada", "empate"):
            await enviar_error(jugador.conn, "La partida aún no termina")
            return
        sala.revancha[jugador.slot] = True
        if all(sala.revancha):
            sala.partida.reiniciar(sala.siguiente_inicio)
            sala.siguiente_inicio = 1 - sala.siguiente_inicio
            sala.revancha = [False, False]
            sala.aviso = None
            log(f"sala '{sala.nombre}': nueva partida")
        await sala.difundir()
    else:
        await enviar_error(jugador.conn, "Mensaje desconocido")


async def atender(reader, writer):
    """Una corrutina por cada conexión entrante."""
    conn = await ws.aceptar(reader, writer)
    if conn is None:
        return
    jugador = None
    recientes = []
    try:
        while True:
            try:
                texto = await asyncio.wait_for(conn.recibir(), TIMEOUT_INACTIVIDAD)
            except asyncio.TimeoutError:
                await conn.cerrar(1001, "inactividad")
                break
            if texto is None:
                break
            ahora = time.monotonic()                      # anti-spam
            recientes = [t for t in recientes if ahora - t < VENTANA_SEGUNDOS]
            recientes.append(ahora)
            if len(recientes) > MAX_MENSAJES_POR_VENTANA:
                await conn.cerrar(1008, "demasiados mensajes")
                break
            try:
                msg = json.loads(texto)
            except ValueError:
                msg = None
            if not isinstance(msg, dict):
                await enviar_error(conn, "Mensaje inválido")
                continue
            if jugador is None:
                if msg.get("t") == "join":
                    jugador = await unir(conn, msg)
                    if jugador is None:
                        await conn.cerrar(1008, "no se pudo entrar")
                        break
                elif msg.get("t") == "ping":
                    await enviar_json(conn, {"t": "pong"})
                else:
                    await enviar_error(conn, "Primero envía 'join'")
            else:
                await procesar(jugador, msg)
    except Exception as e:                                # un cliente nunca tumba el servidor
        log("error atendiendo cliente:", repr(e))
    finally:
        if jugador:
            await salir(jugador)
        await conn.cerrar()


def ips_locales():
    """Direcciones IP de esta máquina (para decirle al otro jugador a dónde conectarse)."""
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))     # no envía nada; solo elige la interfaz
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


class ServidorEnHilo:
    """
    El mismo servidor, pero dentro del programa del juego (botón "Crear partida
    LAN"). Así un jugador puede ser anfitrión sin abrir una terminal: su PC
    es el servidor y a la vez juega.
    """

    def __init__(self, puerto=ws.PUERTO_POR_DEFECTO):
        self.puerto = puerto
        self.loop = None
        self.error = None
        self.listo = threading.Event()
        self.hilo = threading.Thread(target=self._correr, daemon=True)

    def iniciar(self, timeout=5):
        """Arranca. Lanza OSError si el puerto está ocupado."""
        self.hilo.start()
        self.listo.wait(timeout)
        if self.error:
            raise self.error

    def _correr(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._servir())
        except asyncio.CancelledError:
            pass
        finally:
            pendientes = asyncio.all_tasks(self.loop)       # deja terminar limpio a los clientes
            for t in pendientes:
                t.cancel()
            if pendientes:
                self.loop.run_until_complete(asyncio.gather(*pendientes, return_exceptions=True))
            self.loop.close()

    async def _servir(self):
        try:
            servidor = await asyncio.start_server(atender, "0.0.0.0", self.puerto, limit=8192)
        except OSError as e:
            self.error = e
            self.listo.set()
            return
        self.listo.set()
        async with servidor:
            await servidor.serve_forever()

    def detener(self):
        loop = self.loop
        if loop and not loop.is_closed():
            def parar():
                for t in asyncio.all_tasks(loop):
                    t.cancel()
            try:
                loop.call_soon_threadsafe(parar)
            except RuntimeError:
                pass


async def main(host, puerto):
    servidor = await asyncio.start_server(atender, host, puerto, limit=8192)
    log(f"Servidor TicTacToe 3D escuchando en {host}:{puerto}")
    if host in ("0.0.0.0", ""):
        for ip in ips_locales():
            log(f"  LAN: los jugadores se conectan a  {ip}:{puerto}")
    log("  Para detenerlo: Ctrl+C")
    async with servidor:
        await servidor.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Servidor TicTacToe 3D")
    ap.add_argument("--host", default="0.0.0.0", help="interfaz (por defecto todas)")
    ap.add_argument("--puerto", type=int,
                    default=int(os.environ.get("PORT", ws.PUERTO_POR_DEFECTO)),
                    help="puerto (por defecto la variable PORT o 8765)")
    args = ap.parse_args()
    try:
        asyncio.run(main(args.host, args.puerto))
    except KeyboardInterrupt:
        log("Servidor detenido")
    except OSError as e:
        print(f"No se pudo abrir el puerto {args.puerto}: {e}\n"
              "¿Ya hay otro servidor abierto? Prueba con --puerto 9000", file=sys.stderr)
        sys.exit(1)
