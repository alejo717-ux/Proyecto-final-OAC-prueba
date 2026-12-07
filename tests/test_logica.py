import itertools, random
import logica as L
from logica import Partida, indice, coordenadas, LINEAS


def test_76_lineas_y_tipos():
    assert len(LINEAS) == 76 == len(set(LINEAS))
    tipos = {1: 0, 2: 0, 3: 0}
    for l in LINEAS:
        c = [coordenadas(i) for i in l]
        variables = sum(len({p[k] for p in c}) > 1 for k in range(3))
        tipos[variables] += 1
    assert tipos == {1: 48, 2: 24, 3: 4}


def test_indices_ida_y_vuelta():
    for i in range(64):
        assert indice(*coordenadas(i)) == i


def test_cada_linea_individual_gana():
    """Las 76 líneas: si X completa cualquiera, se detecta (y O también)."""
    for linea in LINEAS:
        for jugador in (0, 1):
            p = Partida(jugador)
            otros = [i for i in range(64) if i not in linea]
            for k, casilla in enumerate(linea):
                ok, _ = p.jugar(jugador, casilla)
                assert ok
                if k < 3:
                    assert p.estado == "jugando"
                    ok, _ = p.jugar(1 - jugador, otros[k])   # relleno que no forma línea
                    assert ok
            assert p.estado == "ganada" and p.ganador == jugador
            assert sorted(p.linea) == sorted(linea)


def test_no_hay_falsos_positivos_con_tres():
    for linea in LINEAS:
        t = [0] * 64
        for c in linea[:3]:
            t[c] = L.MARCA_X
        assert L.linea_ganadora(t, linea[2]) is None


def test_diagonales_del_enunciado():
    # casos 4-13 del enunciado, por coordenadas (x,y,z)
    casos = {
        "DF1": [(k, k, 2) for k in range(4)],
        "DF2": [(k, 3 - k, 1) for k in range(4)],
        "DV1": [(2, k, k) for k in range(4)],
        "DV2": [(1, k, 3 - k) for k in range(4)],
        "DH1": [(k, 0, k) for k in range(4)],
        "DH2": [(k, 3, 3 - k) for k in range(4)],
        "DC1": [(3 - k, 3 - k, k) for k in range(4)],
        "DC2": [(k, 3 - k, k) for k in range(4)],
        "DC3": [(3 - k, k, k) for k in range(4)],
        "DC4": [(k, k, k) for k in range(4)],
    }
    for nombre, pts in casos.items():
        assert tuple(sorted(indice(*p) for p in pts)) in {tuple(sorted(l)) for l in LINEAS}, nombre


def test_turnos_y_validaciones():
    p = Partida(0)
    assert p.jugar(1, 5) == (False, "No es tu turno")
    assert p.jugar(0, 64)[0] is False and p.jugar(0, -1)[0] is False
    assert p.jugar(0, "3")[0] is False and p.jugar(0, 2.0)[0] is False
    assert p.jugar(0, True)[0] is False and p.jugar(0, None)[0] is False
    assert p.jugar(0, 5) == (True, None)
    ok, motivo = p.jugar(1, 5)
    assert not ok and "ocupada" in motivo
    assert p.turno == 1                      # una jugada inválida no cambia el turno
    assert p.jugar(1, 6)[0] and p.turno == 0


def test_empate_y_fin():
    seq = [0, 1, 3, 2, 5, 4, 6, 7, 11, 8, 14, 9, 19, 10, 20, 12, 24, 13, 25, 15, 27, 16, 29, 17, 30, 18, 31, 21, 32, 22, 33, 23, 34, 26, 37, 28, 39, 35, 43, 36, 44, 38, 45, 40, 47, 41, 48, 42, 49, 46, 53, 50, 55, 51, 56, 52, 58, 54, 60, 57, 61, 59, 62, 63]
    p = Partida(0)
    for k, i in enumerate(seq):
        assert p.estado == "jugando"
        assert p.jugar(k % 2, i)[0]
    assert p.estado == "empate" and p.ganador is None
    assert p.jugar(0, 0)[0] is False         # nada más después del fin
    p.reiniciar(1)
    assert p.estado == "jugando" and p.turno == 1 and p.tablero == [0] * 64


def test_partidas_aleatorias_consistentes():
    """Contra una comprobación independiente (fuerza bruta) en 300 partidas."""
    rnd = random.Random(1)
    for _ in range(300):
        p = Partida(0)
        libres = list(range(64))
        rnd.shuffle(libres)
        while p.estado == "jugando":
            i = libres.pop()
            j = p.turno
            assert p.jugar(j, i)[0]
            ganadoras = [l for l in LINEAS if len({p.tablero[c] for c in l}) == 1 and p.tablero[l[0]] != 0]
            if p.estado == "ganada":
                assert ganadoras and p.ganador == j
            else:
                assert not ganadoras
