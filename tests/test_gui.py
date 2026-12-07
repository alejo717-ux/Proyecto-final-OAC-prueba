"""Pruebas de la ventana (juego.py) con tkinter simulado + servidor y red REALES."""
import sys, time
import faketk
faketk.instalar()
import pytest
import juego, server, bot
from logica import LINEAS, coordenadas


@pytest.fixture(autouse=True)
def aislado(tmp_path, monkeypatch):
    monkeypatch.setattr(juego, "ARCHIVO_CONFIG", str(tmp_path / "cfg.json"))
    server.SALAS.clear()
    yield
    server.SALAS.clear()


def botones_menu(j):
    """Busca botones del menú por su texto."""
    out = {}
    def rec(w):
        for h in w.children:
            if hasattr(h, "opts") and h.opts.get("text") and h.opts.get("command"):
                out[h.opts["text"]] = h
            rec(h)
    rec(j.f_menu)
    return out


def tablero_texto(j):
    return "".join((b.opts.get("text") or ".").strip() or "." for b in j.botones)


def hasta(cond, t=4):
    return faketk.pump(t, cond)


def test_menu_inicial_y_pantallas():
    j = juego.Juego()
    assert j.f_menu.mapped and not j.f_juego.mapped
    assert j.root.titulo == "Tic Tac Toe 3D"
    for esperado in ("Jugar contra el Bot", "2 jugadores (mismo PC)", "Conectar a un servidor",
                     "Crear partida LAN", "Salir", "Fácil", "Medio", "Difícil"):
        assert esperado in botones_menu(j), esperado
    # disposición del profesor: Z=0 abajo-izquierda, Z=3 arriba-derecha
    pos = lambda i: j.botones[i].pos[1]
    assert (pos(0)["row"], pos(0)["column"]) == (12, 0)       # x=0,y=0,z=0
    assert (pos(63)["row"], pos(63)["column"]) == (3, 15)     # x=3,y=3,z=3
    assert (pos(16)["row"], pos(16)["column"]) == (8, 4)      # z=1
    assert len({(b.pos[1]["row"], b.pos[1]["column"]) for b in j.botones}) == 64
    j.cerrar()


def test_dos_jugadores_local_victoria_y_reinicio():
    j = juego.Juego()
    botones_menu(j)["2 jugadores (mismo PC)"].invoke()
    assert j.f_juego.mapped and not j.f_menu.mapped
    for i in (0, 16, 1, 17, 2, 18):
        j.click(i)
    assert j.lbl_turno.opts["text"] == "Jugador 1 (X)"
    j.click(3)
    assert j.lbl_estado.opts["text"] == "Jugador 1 GANÓ"
    assert [j.botones[i].opts["bg"] for i in range(4)] == ["red"] * 4
    assert j.botones[0].opts["fg"] == "yellow" and j.botones[16].opts["fg"] == "red"
    assert j.btn_otra.mapped
    j.click(40)                                               # no hace nada tras terminar
    assert j.botones[40].opts["text"] in ("", " ")
    j.btn_otra.invoke()
    assert tablero_texto(j) == "." * 64 and j.lbl_turno.opts["text"] == "Jugador 2 (O)"  # alterna inicio
    j.click(5)
    j.click(5)                                                # casilla ocupada
    assert j.lbl_estado.opts["text"] == "Jugada Inválida"
    assert (j.lbl_x.opts["text"], j.lbl_y.opts["text"], j.lbl_z.opts["text"]) == ("X=1", "Y=1", "Z=0")
    j.cerrar()


def test_bot_juega_partida_completa_y_alterna_inicio():
    for nivel in ("Fácil", "Medio", "Difícil"):
        j = juego.Juego()
        botones_menu(j)[nivel].invoke()
        botones_menu(j)["Jugar contra el Bot"].invoke()
        assert j.modo == "bot"
        for ronda in range(2):
            movs = 0
            while j.partida.estado == "jugando":
                if j.partida.turno == 0:
                    libre = next(i for i in range(64) if j.partida.tablero[i] == 0)
                    j.click(libre)
                    movs += 1
                else:
                    antes = sum(1 for m in j.partida.tablero if m)
                    assert hasta(lambda: sum(1 for m in j.partida.tablero if m) > antes or j.partida.estado != "jugando", 6), "el bot no jugó"
                assert movs < 40
            assert j.btn_otra.mapped
            assert j.lbl_estado.opts["text"] in ("¡Ganaste!", "Perdiste", "¡Empate!")
            j.btn_otra.invoke()
            if ronda == 0:                                    # ahora abre el bot: debe jugar solo
                assert j.partida.turno == 1
                assert hasta(lambda: sum(1 for m in j.partida.tablero if m) == 1, 6)
        j.cerrar()


def test_bot_ignora_clic_en_su_turno_y_resultado_viejo():
    j = juego.Juego()
    botones_menu(j)["Jugar contra el Bot"].invoke()
    j.click(0)
    assert j.bot_pensando
    j.click(5)                                                # mientras piensa
    assert j.partida.tablero[5] == 0 and j.lbl_estado.opts["text"] == "Espera tu turno"
    j.volver_menu()                                           # abandona antes de que termine
    faketk.pump(0.8)
    assert j.f_menu.mapped and j.modo is None
    j.cerrar()


def _esperar_estado(j, estado, t=4):
    assert hasta(lambda: j.estado and j.estado["estado"] == estado, t), (estado, j.estado)


def test_red_lan_dos_ventanas_partida_reinicio_y_desconexion():
    a = juego.Juego()
    a.var_nombre.set("Ana"); a.var_sala.set("lan1")
    botones_menu(a)["Crear partida LAN"].invoke()
    assert a.servidor is not None
    assert hasta(lambda: a.f_juego.mapped), a.lbl_menu.opts
    _esperar_estado(a, "esperando")
    assert a.lbl_estado.opts["text"] == "Esperando a otro jugador..."
    assert a.btn_bot_espera.mapped and a.lbl_host.opts["text"].startswith("Rival: conéctate a")
    assert a.lbl_info.opts["text"].startswith("Sala: lan1")

    b = juego.Juego()
    b.var_nombre.set("Beto"); b.var_sala.set("lan1"); b.var_servidor.set("127.0.0.1:8765")
    botones_menu(b)["Conectar a un servidor"].invoke()
    assert hasta(lambda: b.f_juego.mapped and b.estado and a.estado["estado"] == "jugando"), b.lbl_menu.opts
    _esperar_estado(b, "jugando")
    assert not a.btn_bot_espera.mapped
    assert "Tu turno (X)" == a.lbl_turno.opts["text"] and "Turno de Ana (X)" == b.lbl_turno.opts["text"]
    assert "Rival: Beto" in a.lbl_info.opts["text"]

    # B intenta jugar fuera de turno: se bloquea en el cliente
    b.click(10)
    assert b.lbl_estado.opts["text"] == "No es tu turno" and tablero_texto(b) == "." * 64
    # Partida: Ana gana en fila z=0,y=0
    jugadas = [(a, 0), (b, 16), (a, 1), (b, 17), (a, 2), (b, 18), (a, 3)]
    for k, (quien, i) in enumerate(jugadas):
        quien.click(i)
        assert hasta(lambda: tablero_texto(a) == tablero_texto(b) and tablero_texto(a).count(".") == 64 - (k + 1)), k
    _esperar_estado(a, "ganada"); _esperar_estado(b, "ganada")
    assert a.lbl_estado.opts["text"] == "¡Ganaste!" and b.lbl_estado.opts["text"] == "Ganó Ana"
    assert a.botones[2].opts["bg"] == "red" and b.botones[2].opts["bg"] == "red"
    assert a.btn_otra.mapped and b.btn_otra.mapped
    # Reinicio sincronizado
    a.btn_otra.invoke()
    assert hasta(lambda: b.estado["revancha"][0] and "El rival quiere otra" == b.btn_otra.opts["text"])
    assert a.btn_otra.opts["text"] == "Esperando al rival..." and a.btn_otra.opts["state"] == "disabled"
    b.btn_otra.invoke()
    assert hasta(lambda: a.estado["estado"] == "jugando" and b.estado["estado"] == "jugando"
                 and tablero_texto(a) == "." * 64)
    assert tablero_texto(b) == "." * 64 and not a.btn_otra.mapped
    assert a.estado["turno"] == 1 and b.lbl_turno.opts["text"] == "Tu turno (O)"   # abre el otro
    b.click(30)
    assert hasta(lambda: tablero_texto(a)[30] == "O")
    # Beto se desconecta: Ana lo ve y puede jugar contra el bot
    b.volver_menu()
    assert hasta(lambda: a.estado["estado"] == "esperando")
    assert "desconect" in a.lbl_estado.opts["text"] and a.btn_bot_espera.mapped
    a.btn_bot_espera.invoke()
    assert a.modo == "bot" and a.servidor is None and tablero_texto(a) == "." * 64
    a.cerrar(); b.cerrar()


def test_error_de_conexion_y_validaciones_en_menu():
    j = juego.Juego()
    j.var_servidor.set("")
    botones_menu(j)["Conectar a un servidor"].invoke()
    assert "Escribe la dirección" in j.lbl_menu.opts["text"]
    j.var_servidor.set("127.0.0.1:1")                         # puerto cerrado
    botones_menu(j)["Conectar a un servidor"].invoke()
    assert hasta(lambda: "rechazada" in j.lbl_menu.opts["text"], 5), j.lbl_menu.opts
    assert j.f_menu.mapped and j.modo is None
    assert j.btn_conectar.opts["text"] == "Conectar a un servidor"
    j.var_servidor.set("no-existe.invalid")
    botones_menu(j)["Conectar a un servidor"].invoke()
    assert hasta(lambda: "dirección" in j.lbl_menu.opts["text"] or "conectar" in j.lbl_menu.opts["text"].lower(), 8), j.lbl_menu.opts
    j.cerrar()


def test_cancelar_conexion_y_sala_llena():
    j = juego.Juego()
    # servidor que no responde el handshake: se cancela sin colgar
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(5)
    j.var_servidor.set(f"127.0.0.1:{s.getsockname()[1]}")
    botones_menu(j)["Conectar a un servidor"].invoke()
    faketk.pump(0.3)
    assert j.btn_conectar.opts["text"] == "Cancelar" and "Conectando" in j.lbl_menu.opts["text"]
    j.btn_conectar.invoke()
    assert j.lbl_menu.opts["text"] == "Conexión cancelada" and j.modo is None
    s.close()
    # sala llena: el tercero vuelve al menú con el motivo
    a = juego.Juego(); a.var_sala.set("llena"); botones_menu(a)["Crear partida LAN"].invoke()
    b = juego.Juego(); b.var_sala.set("llena"); b.var_servidor.set("localhost:8765")
    botones_menu(b)["Conectar a un servidor"].invoke()
    assert hasta(lambda: b.estado and b.estado["estado"] == "jugando")
    c = juego.Juego(); c.var_sala.set("llena"); c.var_servidor.set("localhost:8765")
    botones_menu(c)["Conectar a un servidor"].invoke()
    assert hasta(lambda: "2 jugadores" in c.lbl_menu.opts["text"], 5), c.lbl_menu.opts
    assert c.f_menu.mapped and c.btn_conectar.opts["text"] == "Conectar a un servidor"
    # puerto ocupado al crear otra partida LAN
    d = juego.Juego(); botones_menu(d)["Crear partida LAN"].invoke()
    assert "puerto" in d.lbl_menu.opts["text"] and d.servidor is None
    for w in (a, b, c, d):
        w.cerrar()


def test_servidor_cae_en_plena_partida():
    a = juego.Juego(); a.var_sala.set("caida"); botones_menu(a)["Crear partida LAN"].invoke()
    b = juego.Juego(); b.var_sala.set("caida"); b.var_servidor.set("localhost:8765")
    botones_menu(b)["Conectar a un servidor"].invoke()
    assert hasta(lambda: b.estado and b.estado["estado"] == "jugando")
    a.servidor.detener()                                      # el anfitrión "se apaga"
    assert hasta(lambda: not b.conectado, 5)
    assert "conexión" in b.lbl_estado.opts["text"].lower() and not b.btn_otra.mapped
    b.click(3)                                                # no explota ni envía
    a.cerrar(); b.cerrar()


def test_config_se_guarda(tmp_path):
    j = juego.Juego()
    j.var_nombre.set("Zoe"); j.var_servidor.set("1.2.3.4"); j.elegir_nivel("dificil")
    j.cerrar()
    k = juego.Juego()
    assert (k.var_nombre.get(), k.var_servidor.get(), k.nivel) == ("Zoe", "1.2.3.4", "dificil")
    k.cerrar()
