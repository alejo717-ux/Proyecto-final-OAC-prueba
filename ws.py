"""
ws.py - WebSocket mínimo (RFC 6455) usando SOLO la biblioteca estándar.

¿Por qué WebSocket? Los servicios gratuitos en la nube (Render, túneles de
Cloudflare, etc.) solo exponen HTTP/HTTPS. WebSocket empieza como una petición
HTTP normal ("Upgrade") y después queda como un canal bidireccional abierto,
justo lo que necesita un juego por turnos. Así el MISMO servidor funciona en
LAN (ws://192.168.x.x:8765) y en WAN (wss://mi-juego.onrender.com).

Se implementa a mano para no depender de pip (nada que instalar en el
ejecutable ni en el servidor). Contiene:
    - Decodificador / Ensamblador : leen tramas (frames) y arman mensajes.
    - aceptar() + ConexionServidor : lado servidor (asyncio).
    - ClienteWS                    : lado cliente (sockets bloqueantes).
"""

import asyncio
import base64
import collections
import hashlib
import os
import socket
import ssl
import struct
import time
from urllib.parse import urlsplit

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"   # constante fija del RFC 6455
OP_CONT, OP_TEXTO, OP_BIN, OP_CIERRE, OP_PING, OP_PONG = 0, 1, 2, 8, 9, 10
MAX_MENSAJE = 16 * 1024          # el juego envía mensajes de < 1 KB
PUERTO_POR_DEFECTO = 8765


class ErrorWS(Exception):
    """Violación del protocolo. Lleva el código de cierre WebSocket."""

    def __init__(self, codigo, motivo):
        super().__init__(motivo)
        self.codigo = codigo
        self.motivo = motivo


class ConexionCerrada(Exception):
    """La conexión terminó (el otro lado cerró o se cayó la red)."""


# --------------------------------------------------------------------------
# Tramas (frames)
# --------------------------------------------------------------------------
def _xor(datos, clave):
    """Aplica la máscara de 4 bytes (se usa para enmascarar y desenmascarar)."""
    n = len(datos)
    if n == 0:
        return b""
    k = (clave * (n // 4 + 1))[:n]
    return (int.from_bytes(datos, "big") ^ int.from_bytes(k, "big")).to_bytes(n, "big")


def armar_trama(opcode, carga, enmascarar):
    """Construye una trama completa. El cliente SIEMPRE debe enmascarar."""
    n = len(carga)
    m = 0x80 if enmascarar else 0
    if n < 126:
        cab = bytes([0x80 | opcode, m | n])
    elif n < 65536:
        cab = bytes([0x80 | opcode, m | 126]) + struct.pack("!H", n)
    else:
        cab = bytes([0x80 | opcode, m | 127]) + struct.pack("!Q", n)
    if enmascarar:
        clave = os.urandom(4)
        return cab + clave + _xor(carga, clave)
    return cab + carga


class Decodificador:
    """Convierte bytes sueltos del socket en tramas completas."""

    def __init__(self, esperar_mascara):
        self.esperar_mascara = esperar_mascara   # servidor: True, cliente: False
        self.buf = bytearray()

    def alimentar(self, datos):
        self.buf += datos
        tramas = []
        while True:
            t = self._una()
            if t is None:
                return tramas
            tramas.append(t)

    def _una(self):
        b = self.buf
        if len(b) < 2:
            return None
        fin, op = bool(b[0] & 0x80), b[0] & 0x0F
        if b[0] & 0x70:
            raise ErrorWS(1002, "bits RSV no soportados")
        enmascarada, n, pos = bool(b[1] & 0x80), b[1] & 0x7F, 2
        if n == 126:
            if len(b) < 4:
                return None
            n, pos = struct.unpack("!H", bytes(b[2:4]))[0], 4
        elif n == 127:
            if len(b) < 10:
                return None
            n, pos = struct.unpack("!Q", bytes(b[2:10]))[0], 10
        if op >= 8 and (n > 125 or not fin):
            raise ErrorWS(1002, "trama de control inválida")
        if n > MAX_MENSAJE:
            raise ErrorWS(1009, "mensaje demasiado grande")
        if enmascarada != self.esperar_mascara:
            raise ErrorWS(1002, "enmascarado incorrecto")
        clave = b""
        if enmascarada:
            if len(b) < pos + 4:
                return None
            clave, pos = bytes(b[pos:pos + 4]), pos + 4
        if len(b) < pos + n:
            return None
        carga = bytes(b[pos:pos + n])
        del b[:pos + n]
        return fin, op, (_xor(carga, clave) if enmascarada else carga)


class Ensamblador:
    """Junta tramas (incluida la fragmentación) en eventos de alto nivel."""

    def __init__(self):
        self.op = None
        self.partes = bytearray()

    def procesar(self, tramas):
        """Devuelve lista de ('texto', str) | ('ping', b) | ('pong', b) | ('cierre', codigo)."""
        eventos = []
        for fin, op, carga in tramas:
            if op == OP_PING:
                eventos.append(("ping", carga))
            elif op == OP_PONG:
                eventos.append(("pong", carga))
            elif op == OP_CIERRE:
                codigo = struct.unpack("!H", carga[:2])[0] if len(carga) >= 2 else 1005
                eventos.append(("cierre", codigo))
            elif op in (OP_TEXTO, OP_BIN, OP_CONT):
                if op == OP_CONT:
                    if self.op is None:
                        raise ErrorWS(1002, "continuación sin mensaje previo")
                else:
                    if self.op is not None:
                        raise ErrorWS(1002, "mensaje nuevo con otro sin terminar")
                    self.op = op
                self.partes += carga
                if len(self.partes) > MAX_MENSAJE:
                    raise ErrorWS(1009, "mensaje demasiado grande")
                if fin:
                    tipo, datos = self.op, bytes(self.partes)
                    self.op, self.partes = None, bytearray()
                    if tipo != OP_TEXTO:
                        raise ErrorWS(1003, "solo se aceptan mensajes de texto")
                    try:
                        eventos.append(("texto", datos.decode("utf-8")))
                    except UnicodeDecodeError:
                        raise ErrorWS(1007, "UTF-8 inválido")
            else:
                raise ErrorWS(1002, "opcode desconocido")
        return eventos


def _cuerpo_cierre(codigo, motivo=""):
    return struct.pack("!H", codigo) + motivo.encode("utf-8")[:100]


# --------------------------------------------------------------------------
# Lado SERVIDOR (asyncio)
# --------------------------------------------------------------------------
def _respuesta_http(estado, cuerpo):
    datos = cuerpo.encode("utf-8")
    return (f"HTTP/1.1 {estado}\r\nContent-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(datos)}\r\nConnection: close\r\n\r\n").encode() + datos


async def aceptar(reader, writer, timeout=10):
    """
    Lee la petición HTTP inicial.
      - Si pide WebSocket correctamente -> responde 101 y devuelve la conexión.
      - Si es una petición HTTP normal (p. ej. el "health check" de Render
        o abrir la URL en el navegador) -> responde 200 "OK" y devuelve None.
    """
    try:
        cab = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout)
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError,
            asyncio.TimeoutError, ConnectionError, OSError):
        writer.close()
        return None
    lineas = cab.decode("latin-1").split("\r\n")
    partes = lineas[0].split(" ")
    cabeceras = {}
    for ln in lineas[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            cabeceras[k.strip().lower()] = v.strip()
    clave = cabeceras.get("sec-websocket-key", "")
    es_ws = (len(partes) >= 2 and partes[0] == "GET"
             and "websocket" in cabeceras.get("upgrade", "").lower()
             and "upgrade" in cabeceras.get("connection", "").lower())
    try:
        if es_ws:
            if cabeceras.get("sec-websocket-version") != "13" or len(clave) < 16:
                writer.write(_respuesta_http("400 Bad Request", "WebSocket version 13 requerida\n"))
                await writer.drain()
                writer.close()
                return None
            acepta = base64.b64encode(hashlib.sha1(clave.encode() + GUID).digest()).decode()
            writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                          "Connection: Upgrade\r\nSec-WebSocket-Accept: " + acepta + "\r\n\r\n").encode())
            await writer.drain()
            return ConexionServidor(reader, writer)
        cuerpo = "" if partes[0] == "HEAD" else "Servidor TicTacToe 3D activo\n"
        writer.write(_respuesta_http("200 OK", cuerpo))
        await writer.drain()
    except (ConnectionError, OSError):
        pass
    writer.close()
    return None


class ConexionServidor:
    """Un cliente WebSocket conectado al servidor."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.dec, self.ens = Decodificador(True), Ensamblador()
        self.cola = collections.deque()
        self.cerrada = False
        self._cierre_enviado = False
        self._lock = asyncio.Lock()

    async def recibir(self):
        """Siguiente mensaje de texto, o None si la conexión terminó."""
        while True:
            if self.cola:
                return self.cola.popleft()
            if self.cerrada:
                return None
            try:
                datos = await self.reader.read(4096)
            except (ConnectionError, OSError):
                datos = b""
            if not datos:
                self.cerrada = True
                return None
            try:
                eventos = self.ens.procesar(self.dec.alimentar(datos))
            except ErrorWS as e:
                await self.cerrar(e.codigo, e.motivo)
                continue
            for ev, val in eventos:
                if ev == "texto":
                    self.cola.append(val)
                elif ev == "ping":
                    await self._enviar_trama(OP_PONG, val)
                elif ev == "cierre":
                    await self.cerrar(1000)

    async def _enviar_trama(self, opcode, carga):
        if self.cerrada and opcode != OP_CIERRE:
            return False
        try:
            async with self._lock:
                self.writer.write(armar_trama(opcode, carga, False))
                await asyncio.wait_for(self.writer.drain(), 5)
            return True
        except Exception:        # conexión rota o transporte ya cerrado: damos la conexión por perdida
            self.cerrada = True
            return False

    async def enviar(self, texto):
        """Envía un mensaje de texto. Devuelve False si no se pudo."""
        return await self._enviar_trama(OP_TEXTO, texto.encode("utf-8"))

    async def cerrar(self, codigo=1000, motivo=""):
        if not self._cierre_enviado:
            self._cierre_enviado = True
            await self._enviar_trama(OP_CIERRE, _cuerpo_cierre(codigo, motivo))
        self.cerrada = True
        try:
            self.writer.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Lado CLIENTE (sockets bloqueantes; se usa desde un hilo)
# --------------------------------------------------------------------------
HOSTS_HTTPS = ("onrender.com", "trycloudflare.com", "ngrok-free.app", "ngrok.app",
               "ngrok.io", "fly.dev", "koyeb.app", "railway.app", "up.railway.app")


def separar_url(texto):
    """
    Acepta lo que escriba el usuario y devuelve (tls, host, puerto, ruta):
        '192.168.1.20'                 -> ws   192.168.1.20:8765   (LAN)
        '192.168.1.20:9000'            -> ws   192.168.1.20:9000
        'mi-juego.onrender.com'        -> wss  mi-juego.onrender.com:443
        'wss://x.trycloudflare.com'    -> wss  :443
        'https://mi-juego.onrender.com'-> wss  :443
        'ws://host:1234/ruta'          -> ws   host:1234
    """
    t = (texto or "").strip()
    if not t:
        raise ValueError("Escribe la dirección del servidor")
    if "://" not in t:
        host_probable = t.split("/")[0].split(":")[0].lower()
        https = any(host_probable == h or host_probable.endswith("." + h) for h in HOSTS_HTTPS)
        t = ("wss://" if https else "ws://") + t
        sin_esquema = True
    else:
        sin_esquema = False
    u = urlsplit(t)
    esquema = {"ws": "ws", "wss": "wss", "http": "ws", "https": "wss"}.get(u.scheme)
    if esquema is None:
        raise ValueError("Usa ws://, wss://, http:// o https://")
    try:
        puerto = u.port
    except ValueError:
        raise ValueError("Puerto inválido")
    if not u.hostname:
        raise ValueError("Dirección inválida")
    tls = esquema == "wss"
    if puerto is None:
        puerto = 443 if tls else (PUERTO_POR_DEFECTO if sin_esquema else 80)
    return tls, u.hostname, puerto, (u.path or "/") + (("?" + u.query) if u.query else "")


class ClienteWS:
    """
    Cliente WebSocket. IMPORTANTE: un solo hilo debe usar enviar()/recibir()
    (así no hay problemas de concurrencia con SSL). Desde otro hilo solo se
    puede llamar a abortar().
    """

    def __init__(self):
        self.sock = None
        self.dec, self.ens = Decodificador(False), Ensamblador()
        self.cola = collections.deque()
        self.cerrada = False
        self._cierre_enviado = False

    def conectar(self, url, timeout=30):
        tls, host, puerto, ruta = separar_url(url)
        sock = socket.create_connection((host, puerto), timeout=timeout)
        try:
            if tls:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            sock.settimeout(timeout)
            clave = base64.b64encode(os.urandom(16)).decode()
            predet = 443 if tls else 80
            host_hdr = host if puerto == predet else f"{host}:{puerto}"
            sock.sendall((f"GET {ruta} HTTP/1.1\r\nHost: {host_hdr}\r\n"
                          "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Key: {clave}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            resp = bytearray()
            while b"\r\n\r\n" not in resp:
                trozo = sock.recv(4096)
                if not trozo:
                    raise ErrorWS(1006, "El servidor cerró la conexión")
                resp += trozo
                if len(resp) > 16384:
                    raise ErrorWS(1002, "Respuesta del servidor demasiado larga")
            cab, _, resto = bytes(resp).partition(b"\r\n\r\n")
            lineas = cab.decode("latin-1").split("\r\n")
            if len(lineas[0].split(" ")) < 2 or lineas[0].split(" ")[1] != "101":
                raise ErrorWS(1002, "El servidor no aceptó WebSocket: " + lineas[0][:80])
            cabeceras = {}
            for ln in lineas[1:]:
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    cabeceras[k.strip().lower()] = v.strip()
            esperado = base64.b64encode(hashlib.sha1(clave.encode() + GUID).digest()).decode()
            if cabeceras.get("sec-websocket-accept") != esperado:
                raise ErrorWS(1002, "Respuesta de handshake inválida")
        except BaseException:
            try:
                sock.close()
            except Exception:
                pass
            raise
        self.sock = sock
        if resto:
            self._procesar(resto)

    def _procesar(self, datos):
        for ev, val in self.ens.procesar(self.dec.alimentar(datos)):
            if ev == "texto":
                self.cola.append(val)
            elif ev == "ping":
                self._enviar_trama(OP_PONG, val)
            elif ev == "cierre":
                self._enviar_trama(OP_CIERRE, _cuerpo_cierre(1000))
                self.cerrada = True

    def _enviar_trama(self, opcode, carga):
        try:
            self.sock.sendall(armar_trama(opcode, carga, True))
        except (OSError, ssl.SSLError):
            self.cerrada = True
            raise ConexionCerrada("No se pudo enviar")

    def enviar(self, texto):
        if self.cerrada:
            raise ConexionCerrada("Conexión cerrada")
        self._enviar_trama(OP_TEXTO, texto.encode("utf-8"))

    def recibir(self, timeout=None):
        """
        Devuelve el siguiente mensaje de texto, None si venció el timeout sin
        recibir nada, o lanza ConexionCerrada.
        """
        limite = None if timeout is None else time.monotonic() + timeout
        while True:
            if self.cola:
                return self.cola.popleft()
            if self.cerrada:
                raise ConexionCerrada("El servidor cerró la conexión")
            restante = None if limite is None else max(0.001, limite - time.monotonic())
            try:
                self.sock.settimeout(restante)
                datos = self.sock.recv(4096)
            except (socket.timeout, ssl.SSLWantReadError):
                return None
            except (OSError, ssl.SSLError):
                self.cerrada = True
                raise ConexionCerrada("Se perdió la conexión")
            if not datos:
                self.cerrada = True
                raise ConexionCerrada("El servidor cerró la conexión")
            try:
                self._procesar(datos)
            except ErrorWS:
                self.cerrada = True
                raise ConexionCerrada("Protocolo inválido")

    def cerrar(self):
        """Cierre ordenado (llamar desde el hilo que usa el socket)."""
        if self.sock is None:
            return
        try:
            if not self._cierre_enviado and not self.cerrada:
                self._cierre_enviado = True
                self.sock.sendall(armar_trama(OP_CIERRE, _cuerpo_cierre(1000), True))
        except Exception:
            pass
        self.cerrada = True
        try:
            self.sock.close()
        except Exception:
            pass

    def abortar(self):
        """Corta el socket YA (seguro desde cualquier hilo): desbloquea recv()."""
        self.cerrada = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
