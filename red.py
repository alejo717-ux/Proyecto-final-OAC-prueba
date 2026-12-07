"""
red.py - Conexión del juego (cliente) con el servidor, en un hilo aparte.

La ventana (tkinter) NUNCA debe quedarse esperando a la red, por eso la
comunicación corre en un hilo y se habla con la ventana mediante colas:
    ventana -> red : enviar(dict)            (cola `salida`)
    red -> ventana : eventos (origen, tipo, datos) en la cola `eventos`
        tipos: "conectando" (intento, total) | "fallo" texto | "msg" dict | "cerrado" texto
"""

import json
import queue
import socket
import ssl
import threading
import time

import ws

INTENTOS = 4              # reintentos al conectar (Render tarda ~1 min en "despertar")
TIMEOUT_INTENTO = 30      # segundos por intento
PAUSA_REINTENTO = 3
CADA_PING = 20            # segundos entre pings (mantiene viva la conexión y el servicio)


def explicar_error(e):
    """Convierte excepciones técnicas en mensajes entendibles."""
    if isinstance(e, ssl.SSLCertVerificationError):
        return "El certificado del servidor no es válido"
    if isinstance(e, ConnectionRefusedError):
        return "Conexión rechazada: ¿el servidor está encendido? ¿IP y puerto correctos?"
    if isinstance(e, socket.gaierror):
        return "No se encontró esa dirección (revisa que esté bien escrita)"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "Tiempo de espera agotado: el servidor no respondió"
    if isinstance(e, ws.ErrorWS):
        return f"El servidor no respondió como se esperaba ({e.motivo})"
    return f"No se pudo conectar ({e})"


def _reintentable(e):
    """Solo se reintenta lo que puede ser un servidor 'despertando'."""
    return isinstance(e, (ws.ErrorWS, socket.timeout, TimeoutError, ConnectionResetError,
                          ConnectionAbortedError, ssl.SSLError)) \
        and not isinstance(e, ssl.SSLCertVerificationError)


class ClienteRed(threading.Thread):
    def __init__(self, url, sala, nombre, eventos):
        super().__init__(daemon=True)
        self.url, self.sala, self.nombre = url, sala, nombre
        self.eventos = eventos
        self.salida = queue.Queue()
        self._parar = threading.Event()
        self.ws = ws.ClienteWS()

    # -- llamados desde la ventana ------------------------------------
    def enviar(self, obj):
        self.salida.put(json.dumps(obj, separators=(",", ":")))

    def detener(self):
        """Pide cerrar. No bloquea; el hilo termina solo en <0,1 s."""
        self._parar.set()
        if self.ws.sock is not None:
            self.ws.abortar()

    # -- hilo ---------------------------------------------------------
    def _emitir(self, tipo, datos=None):
        if not self._parar.is_set():
            self.eventos.put((self, tipo, datos))

    def run(self):
        if not self._conectar():
            return
        try:
            self.ws.enviar(json.dumps({"t": "join", "sala": self.sala, "nombre": self.nombre}))
            ultimo_ping = time.monotonic()
            while not self._parar.is_set():
                while True:                                  # lo que la ventana quiere enviar
                    try:
                        self.ws.enviar(self.salida.get_nowait())
                    except queue.Empty:
                        break
                if time.monotonic() - ultimo_ping > CADA_PING:
                    self.ws.enviar('{"t":"ping"}')
                    ultimo_ping = time.monotonic()
                texto = self.ws.recibir(0.05)
                if texto is None:
                    continue
                try:
                    msg = json.loads(texto)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    self._emitir("msg", msg)
        except ws.ConexionCerrada:
            self._emitir("cerrado", "Se perdió la conexión con el servidor")
        except Exception as e:                               # nunca morir en silencio
            self._emitir("cerrado", explicar_error(e))
        finally:
            self.ws.cerrar()

    def _conectar(self):
        try:
            ws.separar_url(self.url)
        except ValueError as e:
            self._emitir("fallo", str(e))
            return False
        ultimo = None
        for intento in range(1, INTENTOS + 1):
            if self._parar.is_set():
                return False
            self._emitir("conectando", (intento, INTENTOS))
            try:
                self.ws.conectar(self.url, timeout=TIMEOUT_INTENTO)
                if self._parar.is_set():
                    self.ws.cerrar()
                    return False
                return True
            except (OSError, ws.ErrorWS, ValueError) as e:
                ultimo = e
                if not _reintentable(e) or intento == INTENTOS:
                    break
                self._parar.wait(PAUSA_REINTENTO)
        self._emitir("fallo", explicar_error(ultimo))
        return False
