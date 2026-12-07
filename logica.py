"""
logica.py - Reglas del Tic Tac Toe 3D (tablero 4x4x4).

Este módulo NO sabe nada de ventanas ni de red: solo guarda el tablero,
valida jugadas y detecta victoria/empate. Lo usan el servidor, el modo local
y el bot, así hay UNA sola implementación de las reglas.

Indexación (igual que en el código del profesor):
    i = z*16 + y*4 + x          (i va de 0 a 63)
    z = i // 16 ;  y = (i % 16) // 4 ;  x = i % 4
"""

N = 4                 # lado del cubo
CASILLAS = N ** 3     # 64 casillas
VACIA, MARCA_X, MARCA_O = 0, 1, 2
MARCAS = {0: MARCA_X, 1: MARCA_O}      # jugador 0 -> X, jugador 1 -> O
SIMBOLO = {VACIA: " ", MARCA_X: "X", MARCA_O: "O"}


def indice(x, y, z):
    return z * 16 + y * 4 + x


def coordenadas(i):
    """Devuelve (x, y, z) de la casilla i."""
    return i % 4, (i % 16) // 4, i // 16


def _generar_lineas():
    """
    Genera las 76 líneas ganadoras de 4 casillas.

    Se prueban las 13 direcciones "canónicas" del cubo (26 vecinos / 2, porque
    una línea y su inversa son la misma) desde cada casilla de partida; si la
    línea de 4 casillas cabe en el cubo, es una jugada ganadora.
        48 por ejes (horizontales, verticales y profundidad)
        24 diagonales de plano (frontales, verticales y horizontales)
         4 diagonales espaciales (cruzadas)
    """
    direcciones = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                d = (dx, dy, dz)
                if d == (0, 0, 0):
                    continue
                primero = next(c for c in d if c != 0)
                if primero > 0:          # evita contar la línea inversa
                    direcciones.append(d)
    lineas = []
    for dx, dy, dz in direcciones:
        for z in range(N):
            for y in range(N):
                for x in range(N):
                    fx, fy, fz = x + 3 * dx, y + 3 * dy, z + 3 * dz
                    if 0 <= fx < N and 0 <= fy < N and 0 <= fz < N:
                        lineas.append(tuple(
                            indice(x + k * dx, y + k * dy, z + k * dz)
                            for k in range(4)))
    return tuple(lineas)


LINEAS = _generar_lineas()
assert len(LINEAS) == 76, "Deben existir 76 líneas ganadoras"

# Para cada casilla, las líneas que pasan por ella (acelera la detección)
LINEAS_POR_CASILLA = tuple(
    tuple(n for n, linea in enumerate(LINEAS) if i in linea)
    for i in range(CASILLAS))


def casilla_valida(i):
    return isinstance(i, int) and not isinstance(i, bool) and 0 <= i < CASILLAS


def linea_ganadora(tablero, i):
    """Si la casilla i (recién jugada) completa 4 en línea, devuelve esa línea."""
    marca = tablero[i]
    if marca == VACIA:
        return None
    for n in LINEAS_POR_CASILLA[i]:
        linea = LINEAS[n]
        if all(tablero[c] == marca for c in linea):
            return linea
    return None


class Partida:
    """Estado de UNA partida entre dos jugadores (0 = X, 1 = O)."""

    def __init__(self, inicia=0):
        self.reiniciar(inicia)

    def reiniciar(self, inicia=0):
        self.tablero = [VACIA] * CASILLAS
        self.turno = inicia          # jugador al que le toca
        self.inicio = inicia         # quién abrió esta partida
        self.estado = "jugando"      # "jugando" | "ganada" | "empate"
        self.ganador = None          # 0 / 1 cuando estado == "ganada"
        self.linea = None            # casillas ganadoras
        self.jugadas = 0

    def jugar(self, jugador, i):
        """Intenta jugar. Devuelve (True, None) o (False, motivo)."""
        if self.estado != "jugando":
            return False, "La partida ya terminó"
        if jugador != self.turno:
            return False, "No es tu turno"
        if not casilla_valida(i):
            return False, "Casilla inválida"
        if self.tablero[i] != VACIA:
            return False, "Jugada Inválida: casilla ocupada"
        self.tablero[i] = MARCAS[jugador]
        self.jugadas += 1
        linea = linea_ganadora(self.tablero, i)
        if linea:
            self.estado, self.ganador, self.linea = "ganada", jugador, list(linea)
        elif self.jugadas == CASILLAS:
            self.estado = "empate"
        else:
            self.turno = 1 - self.turno
        return True, None
