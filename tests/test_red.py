import json, socket, struct, time
import pytest
import server, ws
from ws import ClienteWS, ConexionCerrada

EMPATE = [0, 1, 3, 2, 5, 4, 6, 7, 11, 8, 14, 9, 19, 10, 20, 12, 24, 13, 25, 15, 27, 16, 29, 17, 30, 18, 31, 21, 32, 22, 33, 23, 34, 26, 37, 28, 39, 35, 43, 36, 44, 38, 45, 40, 47, 41, 48, 42, 49, 46, 53, 50, 55, 51, 56, 52, 58, 54, 60, 57, 61, 59, 62, 63]


class Cli:
    def __init__(self, url, sala="s1", nombre="N", unir=True):
        self.ws = ClienteWS()
        self.ws.conectar(url, timeout=5)
        if unir:
            self.enviar({"t": "join", "sala": sala, "nombre": nombre})

    def enviar(self, obj):
        self.ws.enviar(json.dumps(obj))

    def leer(self, timeout=3):
        t = self.ws.recibir(timeout)
        assert t is not None, "timeout esperando mensaje"
        return json.loads(t)

    def leer_tipo(self, tipo, timeout=3):
        fin = time.time() + timeout
        while time.time() < fin:
            m = self.leer(timeout)
            if m["t"] == tipo:
                return m
        raise AssertionError("no llegó " + tipo)

    def sin_mensajes(self, t=0.3):
        return self.ws.recibir(t) is None

    def cerrar(self):
        self.ws.cerrar()


def dos(srv, sala="s1"):
    a = Cli(srv.url, sala, "Ana")
    assert a.leer()["t"] == "welcome"
    ea = a.leer()
    assert ea["estado"] == "esperando"
    b = Cli(srv.url, sala, "Beto")
    wb = b.leer()
    assert wb["t"] == "welcome" and wb["you"] == 1 and wb["marca"] == "O"
    sb, sa = b.leer(), a.leer()
    assert sa == sb and sa["estado"] == "jugando" and sa["jugadores"] == ["Ana", "Beto"]
    return a, b


def jugar(a, b, a_mueve, i):
    quien = a if a_mueve else b
    quien.enviar({"t": "move", "i": i})
    ea, eb = a.leer_tipo("estado"), b.leer_tipo("estado")
    assert ea == eb
    return ea


def test_salud_http(srv):
    s = socket.create_connection(("127.0.0.1", srv.puerto))
    s.sendall(b"GET /salud HTTP/1.1\r\nHost: x\r\n\r\n")
    r = s.recv(1000)
    assert r.startswith(b"HTTP/1.1 200") and b"activo" in r
    s.close()
    s = socket.create_connection(("127.0.0.1", srv.puerto))
    s.sendall(b"HEAD / HTTP/1.1\r\nHost: x\r\n\r\n")
    assert s.recv(1000).startswith(b"HTTP/1.1 200")
    s.close()


def test_partida_completa_victoria_y_reinicio(srv):
    a, b = dos(srv)
    # X (Ana) gana con la fila 0..3 de z=0,y=0; O (Beto) juega en 16,17,18
    est = None
    for k, (mueve_a, i) in enumerate([(1, 0), (0, 16), (1, 1), (0, 17), (1, 2), (0, 18), (1, 3)]):
        est = jugar(a, b, mueve_a, i)
    assert est["estado"] == "ganada" and est["ganador"] == 0 and est["linea"] == [0, 1, 2, 3]
    # no se puede seguir jugando
    a.enviar({"t": "move", "i": 40})
    assert "terminó" in a.leer_tipo("error")["msg"]
    # reinicio: solo cuando AMBOS aceptan
    a.enviar({"t": "rematch"})
    ea, eb = a.leer_tipo("estado"), b.leer_tipo("estado")
    assert ea["estado"] == "ganada" and ea["revancha"] == [True, False]
    b.enviar({"t": "rematch"})
    ea, eb = a.leer_tipo("estado"), b.leer_tipo("estado")
    assert ea == eb and ea["estado"] == "jugando" and ea["tablero"] == [0] * 64
    assert ea["turno"] == 1                      # la segunda partida abre O (alterna)
    a.cerrar(); b.cerrar()


def test_turno_casilla_ocupada_e_invalidas(srv):
    a, b = dos(srv)
    b.enviar({"t": "move", "i": 5})
    assert b.leer_tipo("error")["msg"] == "No es tu turno"
    jugar(a, b, True, 5)
    b.enviar({"t": "move", "i": 5})
    assert "ocupada" in b.leer_tipo("error")["msg"]
    for malo in (64, -1, "7", None, 3.5, True, [1]):
        b.enviar({"t": "move", "i": malo})
        assert b.leer_tipo("error")["msg"] == "Casilla inválida"
    b.enviar({"t": "rematch"})
    assert "aún" in b.leer_tipo("error")["msg"]
    b.enviar({"t": "inventado"})
    assert b.leer_tipo("error")["msg"] == "Mensaje desconocido"
    jugar(a, b, False, 6)                        # el juego sigue sano
    a.cerrar(); b.cerrar()


def test_empate_por_red(srv):
    a, b = dos(srv)
    est = None
    for k, i in enumerate(EMPATE):
        est = jugar(a, b, k % 2 == 0, i)
    assert est["estado"] == "empate" and est["ganador"] is None
    a.enviar({"t": "rematch"})
    assert a.leer_tipo("estado")["revancha"] == [True, False]
    b.leer_tipo("estado")
    b.enviar({"t": "rematch"})
    ea, eb = a.leer_tipo("estado"), b.leer_tipo("estado")
    assert ea == eb and ea["estado"] == "jugando" and ea["tablero"] == [0] * 64
    a.cerrar(); b.cerrar()


def test_desconexion_y_nuevo_rival(srv):
    a, b = dos(srv)
    jugar(a, b, True, 5)
    b.cerrar()
    e = a.leer_tipo("estado")
    assert e["estado"] == "esperando" and "desconect" in e["aviso"]
    assert e["tablero"] == [0] * 64 and e["jugadores"] == ["Ana", None]
    c = Cli(srv.url, "s1", "Carla")
    w = c.leer_tipo("welcome")
    assert w["you"] == 1
    assert c.leer_tipo("estado")["estado"] == "jugando"
    assert a.leer_tipo("estado")["estado"] == "jugando"
    jugar(a, c, True, 9)
    # sale el primero: el que queda pasa a esperar y el slot 0 se libera
    a.cerrar()
    e = c.leer_tipo("estado")
    assert e["estado"] == "esperando"
    d = Cli(srv.url, "s1", "Dani")
    assert d.leer_tipo("welcome")["you"] == 0
    c.cerrar(); d.cerrar()


def test_sala_llena_y_salas_independientes(srv):
    a, b = dos(srv, "s1")
    x = Cli(srv.url, "s1", "Extra")
    assert "2 jugadores" in x.leer_tipo("error")["msg"]
    with pytest.raises(ConexionCerrada):
        for _ in range(10):
            x.ws.recibir(1)
    c = Cli(srv.url, "s2", "Cami")
    assert c.leer_tipo("welcome")["you"] == 0 and c.leer_tipo("estado")["estado"] == "esperando"
    jugar(a, b, True, 0)
    assert c.sin_mensajes()                      # lo de otra sala no se filtra
    for k in (a, b, c):
        k.cerrar()


def test_entradas_malas_no_tumban_el_servidor(srv):
    c = Cli(srv.url, unir=False)
    c.ws.enviar("esto no es json")
    assert c.leer_tipo("error")["msg"] == "Mensaje inválido"
    c.ws.enviar("[1,2,3]")
    assert c.leer_tipo("error")["msg"] == "Mensaje inválido"
    c.enviar({"t": "move", "i": 1})
    assert "join" in c.leer_tipo("error")["msg"]
    c.enviar({"t": "ping"})
    assert c.leer()["t"] == "pong"
    for sala in ("", "a b", "../x", "x" * 21, 5, "ñandú"):
        c.enviar({"t": "join", "sala": sala if sala != "" else "!"})
        assert "sala" in c.leer_tipo("error")["msg"].lower()
        c = Cli(srv.url, unir=False)             # tras error de join el servidor cierra
    c.enviar({"t": "join", "sala": "ok", "nombre": "\x00\x07" + "n" * 50})
    c.leer_tipo("welcome")
    e = c.leer_tipo("estado")
    assert e["jugadores"][0] == "n" * 16
    c.enviar({"t": "join"})                      # segundo join ya dentro: ignorado/desconocido
    assert c.leer_tipo("error")["msg"] == "Mensaje desconocido"
    c.cerrar()
    # y sigue vivo
    d = Cli(srv.url, "viva")
    assert d.leer_tipo("welcome")["t"] == "welcome"
    d.cerrar()


def _crudo(srv):
    """Cliente a mano para mandar tramas raras."""
    s = socket.create_connection(("127.0.0.1", srv.puerto))
    s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
              b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n")
    r = b""
    while b"\r\n\r\n" not in r:
        r += s.recv(1024)
    assert b"101" in r.split(b"\r\n")[0]
    assert b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo=" in r      # ejemplo oficial del RFC 6455
    return s


def test_handshake_rfc_y_tramas_fragmentadas(srv):
    s = _crudo(srv)
    msg = json.dumps({"t": "ping"}).encode()
    # mensaje fragmentado en 3 partes + un ping en medio (permitido por el RFC)
    s.sendall(ws.armar_trama(1, msg[:4], True)[:1].replace(b"\x81", b"\x01") +
              ws.armar_trama(1, msg[:4], True)[1:])
    s.sendall(ws.armar_trama(ws.OP_PING, b"hola", True))
    cont = ws.armar_trama(0, msg[4:8], True)
    s.sendall(bytes([cont[0] & 0x7F]) + cont[1:])          # continuación sin FIN
    s.sendall(ws.armar_trama(0, msg[8:], True))            # última (FIN)
    dec, eventos = ws.Decodificador(False), []
    ens = ws.Ensamblador()
    s.settimeout(2)
    fin = time.time() + 2
    while time.time() < fin and sum(1 for e in eventos if e[0] == "texto") < 1:
        eventos += ens.procesar(dec.alimentar(s.recv(1024)))
    assert ("pong", b"hola") in eventos
    assert ("texto", '{"t":"pong"}') in eventos
    s.close()


def test_tramas_invalidas_cierran(srv):
    # sin máscara
    s = _crudo(srv); s.sendall(b"\x81\x02hi")
    s.settimeout(2); assert s.recv(100)[0] == 0x88          # trama de cierre
    s.close()
    # demasiado grande
    s = _crudo(srv); s.sendall(ws.armar_trama(1, b"a" * (ws.MAX_MENSAJE + 1), True))
    s.settimeout(2); r = s.recv(100)
    assert r[0] == 0x88 and struct.unpack("!H", r[2:4])[0] == 1009
    s.close()
    # binario
    s = _crudo(srv); s.sendall(ws.armar_trama(2, b"xx", True))
    s.settimeout(2); r = s.recv(100)
    assert r[0] == 0x88 and struct.unpack("!H", r[2:4])[0] == 1003
    s.close()
    # UTF-8 roto
    s = _crudo(srv); s.sendall(ws.armar_trama(1, b"\xff\xfe", True))
    s.settimeout(2); r = s.recv(100)
    assert r[0] == 0x88 and struct.unpack("!H", r[2:4])[0] == 1007
    s.close()
    # sigue vivo
    c = Cli(srv.url, "ok"); assert c.leer_tipo("welcome"); c.cerrar()


def test_handshake_incorrecto(srv):
    s = socket.create_connection(("127.0.0.1", srv.puerto))
    s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
              b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 8\r\n\r\n")
    assert s.recv(100).startswith(b"HTTP/1.1 400")
    s.close()
    s = socket.create_connection(("127.0.0.1", srv.puerto))
    s.sendall(b"basura\r\n\r\n")                          # petición sin sentido
    assert s.recv(100).startswith(b"HTTP/1.1 200") or s.recv(100) == b""
    s.close()
    s = socket.create_connection(("127.0.0.1", srv.puerto))
    s.sendall(b"A" * 20000)                               # cabecera gigante
    s.settimeout(2)
    assert s.recv(100) == b""
    s.close()


def test_antispam(srv):
    c = Cli(srv.url, "spam")
    c.leer_tipo("welcome")
    for _ in range(60):
        try:
            c.enviar({"t": "ping"})
        except ConexionCerrada:
            break
    with pytest.raises(ConexionCerrada):
        for _ in range(200):
            c.ws.recibir(1)


def test_inactividad(srv, monkeypatch):
    monkeypatch.setattr(server, "TIMEOUT_INACTIVIDAD", 0.5)
    c = Cli(srv.url, "idle")
    c.leer_tipo("welcome")
    with pytest.raises(ConexionCerrada):
        for _ in range(20):
            c.ws.recibir(0.5)


def test_servidor_sobrevive_cortes_bruscos(srv):
    a, b = dos(srv)
    b.ws.sock.close()                                     # corte sin cierre ordenado
    e = a.leer_tipo("estado")
    assert e["estado"] == "esperando"
    a.cerrar()
    time.sleep(0.2)
    assert server.SALAS == {}


def test_url_parser():
    f = ws.separar_url
    assert f("192.168.1.20") == (False, "192.168.1.20", 8765, "/")
    assert f("192.168.1.20:9000") == (False, "192.168.1.20", 9000, "/")
    assert f("mi-juego.onrender.com") == (True, "mi-juego.onrender.com", 443, "/")
    assert f("https://mi-juego.onrender.com/") == (True, "mi-juego.onrender.com", 443, "/")
    assert f("wss://abc.trycloudflare.com") == (True, "abc.trycloudflare.com", 443, "/")
    assert f("ws://host:1234/r") == (False, "host", 1234, "/r")
    assert f("localhost:8765") == (False, "localhost", 8765, "/")
    assert f("  100.64.1.2  ") == (False, "100.64.1.2", 8765, "/")
    for malo in ("", "   ", "ftp://x", "host:abc", "ws://"):
        with pytest.raises(ValueError):
            f(malo)


def test_wss_con_tls(tmp_path, monkeypatch):
    """Prueba el camino que usa Render/Cloudflare: wss:// (TLS) con certificado."""
    import ssl, subprocess, conftest
    cert, key = tmp_path / "c.pem", tmp_path / "k.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key),
                    "-out", str(cert), "-days", "2", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
    srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    srv_ctx.load_cert_chain(str(cert), str(key))
    server.SALAS.clear()
    s = conftest.ServidorDePrueba(ssl_ctx=srv_ctx)
    try:
        cli_ctx = ssl.create_default_context(cafile=str(cert))
        monkeypatch.setattr(ssl, "create_default_context", lambda *a, **k: cli_ctx)
        a = Cli(f"wss://localhost:{s.puerto}", "t1", "Ana")
        assert a.leer_tipo("welcome")["you"] == 0
        b = Cli(f"wss://localhost:{s.puerto}", "t1", "Beto")
        b.leer_tipo("welcome")
        a.leer_tipo("estado"); a.leer_tipo("estado"); b.leer_tipo("estado")
        for k, i in enumerate([0, 16, 1, 17, 2, 18, 3]):
            est = jugar(a, b, k % 2 == 0, i)
        assert est["estado"] == "ganada"
        # sin confiar en el certificado debe FALLAR (verificación activa)
        monkeypatch.undo()
        with pytest.raises(Exception):
            Cli(f"wss://localhost:{s.puerto}", "t2", "X")
        a.cerrar(); b.cerrar()
    finally:
        s.parar()


def test_interoperabilidad_con_cliente_websocket_de_node(srv):
    """Cliente WebSocket nativo de Node.js (implementación independiente) contra nuestro servidor."""
    import os, shutil, subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node no está instalado")
    r = subprocess.run([node, os.path.join(os.path.dirname(__file__), "interop_node.js"), str(srv.puerto)],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "INTEROP NODE: OK" in r.stdout
