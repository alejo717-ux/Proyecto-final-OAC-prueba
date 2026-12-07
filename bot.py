"""
bot.py - Oponente automático para jugar solo (sin red).

Tres niveles:
  "facil"   : juega al azar, pero si puede ganar en esta jugada, gana.
  "medio"   : gana si puede, bloquea al rival si va a ganar, y si no, elige
              la casilla con más potencial según las 76 líneas.
  "dificil" : lo anterior + búsqueda (minimax con poda alfa-beta, 4 jugadas
              de profundidad) que detecta dobles amenazas ("forks").

Idea clave: para cada una de las 76 líneas se cuenta cuántas marcas tiene
cada jugador. Una línea con marcas de ambos está "muerta". Una línea con 3
marcas propias y una vacía es una amenaza de victoria inmediata.
"""

import random
import time

from logica import LINEAS, LINEAS_POR_CASILLA, CASILLAS, VACIA

NIVELES = ("facil", "medio", "dificil")
PESO_LINEA = (0, 1, 10, 120)          # valor de una línea viva con 0,1,2,3 marcas propias
GANAR = 1_000_000


class _Estado:
    """Tablero con contadores por línea, para jugar/deshacer en O(líneas de la casilla)."""

    def __init__(self, tablero, yo):
        self.yo = yo                              # marca (1 o 2) del bot
        self.rival = 3 - yo
        self.t = list(tablero)
        self.cnt = {1: [0] * 76, 2: [0] * 76}
        for i, m in enumerate(self.t):
            if m != VACIA:
                for n in LINEAS_POR_CASILLA[i]:
                    self.cnt[m][n] += 1

    def poner(self, i, m):
        self.t[i] = m
        c = self.cnt[m]
        gano = False
        for n in LINEAS_POR_CASILLA[i]:
            c[n] += 1
            if c[n] == 4:
                gano = True
        return gano

    def quitar(self, i, m):
        self.t[i] = VACIA
        c = self.cnt[m]
        for n in LINEAS_POR_CASILLA[i]:
            c[n] -= 1

    def libres(self):
        return [i for i in range(CASILLAS) if self.t[i] == VACIA]

    def gana_en(self, i, m):
        """¿Jugar m en la casilla libre i completa una línea?"""
        c = self.cnt[m]
        return any(c[n] == 3 for n in LINEAS_POR_CASILLA[i])

    def evaluar(self, m):
        """Puntuación del tablero desde el punto de vista de la marca m."""
        o = 3 - m
        cm, co = self.cnt[m], self.cnt[o]
        s = 0
        for n in range(76):
            if co[n] == 0 and cm[n]:
                s += PESO_LINEA[cm[n]]
            elif cm[n] == 0 and co[n]:
                s -= PESO_LINEA[co[n]]
        return s

    def potencial(self, i, m):
        """Valor rápido de jugar m en i: líneas propias que avanza + líneas rivales que corta."""
        o = 3 - m
        cm, co = self.cnt[m], self.cnt[o]
        s = 0
        for n in LINEAS_POR_CASILLA[i]:
            if co[n] == 0:
                s += PESO_LINEA[cm[n] + 1 if cm[n] < 3 else 3] + 1
            if cm[n] == 0 and co[n]:
                s += PESO_LINEA[co[n]]
        return s


def _candidatas(est, m, k):
    """Las k mejores casillas por potencial; si hay jugada ganadora o forzada, solo esas."""
    libres = est.libres()
    ganadoras = [i for i in libres if est.gana_en(i, m)]
    if ganadoras:
        return ganadoras[:1], True
    amenazas = [i for i in libres if est.gana_en(i, 3 - m)]
    if amenazas:
        return amenazas, True                   # hay que bloquear (si son 2, ya está perdido)
    libres.sort(key=lambda i: est.potencial(i, m), reverse=True)
    return libres[:k], False


def _negamax(est, m, profundidad, alfa, beta, ancho, limite):
    """Valor de la posición para el jugador m que mueve. Poda alfa-beta."""
    if time.monotonic() > limite:
        return est.evaluar(m)
    cand, _ = _candidatas(est, m, ancho)
    if not cand:
        return 0                                 # tablero lleno: empate
    mejor = -GANAR * 2
    for i in cand:
        if est.poner(i, m):
            valor = GANAR + profundidad          # ganar antes vale más
        elif profundidad <= 1:
            valor = -est.evaluar(3 - m)
        else:
            valor = -_negamax(est, 3 - m, profundidad - 1, -beta, -alfa, ancho, limite)
        est.quitar(i, m)
        if valor > mejor:
            mejor = valor
        if mejor > alfa:
            alfa = mejor
        if alfa >= beta:
            break
    return mejor


def elegir_jugada(tablero, marca, nivel="medio", rnd=random, tiempo_max=2.0):
    """
    Devuelve el índice (0-63) de la casilla donde juega el bot, o None si no hay libres.
    `marca` es la marca del bot (1 = X, 2 = O).
    """
    est = _Estado(tablero, marca)
    libres = est.libres()
    if not libres:
        return None
    if nivel == "facil":
        gana = [i for i in libres if est.gana_en(i, marca)]
        return gana[0] if gana else rnd.choice(libres)

    cand, forzada = _candidatas(est, marca, 64)
    if forzada:
        return cand[0] if cand[0] in libres else rnd.choice(cand)

    if nivel == "medio":
        puntos = {i: est.potencial(i, marca) + rnd.random() for i in cand}
        return max(puntos, key=puntos.get)

    # difícil: alfa-beta sobre las mejores candidatas
    limite = time.monotonic() + tiempo_max
    cand.sort(key=lambda i: est.potencial(i, marca), reverse=True)
    mejor_i, mejor_v = cand[0], -GANAR * 3
    for i in cand[:12]:
        est.poner(i, marca)
        v = -_negamax(est, 3 - marca, 3, -GANAR * 3, GANAR * 3, 8, limite)
        est.quitar(i, marca)
        v += rnd.random()                        # desempata al azar entre jugadas iguales
        if v > mejor_v:
            mejor_i, mejor_v = i, v
        if time.monotonic() > limite:
            break
    return mejor_i
