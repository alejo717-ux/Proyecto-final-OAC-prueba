import random, time
import pytest
import bot
from logica import Partida, LINEAS, MARCAS


def jugar_partida(nivel_x, nivel_o, semilla, max_t=None):
    """nivel None = aleatorio. Devuelve (resultado, tiempo_max_jugada)."""
    rnd = random.Random(semilla)
    p = Partida(0)
    tmax = 0
    while p.estado == "jugando":
        nivel = (nivel_x, nivel_o)[p.turno]
        t0 = time.monotonic()
        if nivel is None:
            i = rnd.choice([c for c in range(64) if p.tablero[c] == 0])
        else:
            i = bot.elegir_jugada(p.tablero, MARCAS[p.turno], nivel, rnd)
            tmax = max(tmax, time.monotonic() - t0)
        ok, motivo = p.jugar(p.turno, i)
        assert ok, (motivo, i)                    # el bot NUNCA hace una jugada ilegal
    return (p.ganador if p.estado == "ganada" else "empate"), tmax


def test_toma_victoria_y_bloquea():
    for nivel in bot.NIVELES:
        for linea in LINEAS[::7]:
            t = [0] * 64
            for c in linea[:3]:
                t[c] = 2                           # rival (O) tiene 3
            esperado = linea[3]
            # el bot es X(1): debe bloquear en la 4ª casilla (nivel medio/difícil)
            if nivel != "facil":
                assert bot.elegir_jugada(t, 1, nivel) == esperado
            # si el bot (O) tiene los 3, debe ganar siempre (todos los niveles)
            assert bot.elegir_jugada(t, 2, nivel) == esperado


def test_tablero_lleno_devuelve_none():
    assert bot.elegir_jugada([1] * 64, 2, "dificil") is None


def test_gana_a_aleatorio():
    for nivel, minimo in (("medio", 36), ("dificil", 38)):
        victorias = 0
        for s in range(20):
            r1, _ = jugar_partida(nivel, None, s)
            r2, _ = jugar_partida(None, nivel, 100 + s)
            victorias += (r1 == 0) + (r2 == 1)
        assert victorias >= minimo, (nivel, victorias)


def test_dificil_mejor_que_medio_y_tiempo():
    vic_d = vic_m = 0
    tmax = 0
    for s in range(6):
        r1, t1 = jugar_partida("dificil", "medio", s)
        r2, t2 = jugar_partida("medio", "dificil", 50 + s)
        vic_d += (r1 == 0) + (r2 == 1)
        vic_m += (r1 == 1) + (r2 == 0)
        tmax = max(tmax, t1, t2)
    assert vic_d > vic_m, (vic_d, vic_m)
    assert tmax < 3.0, tmax                       # nunca congela la ventana
