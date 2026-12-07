"""
tkinter SIMULADO para probar juego.py sin pantalla (este entorno no trae Tk).
Es estricto: rechaza opciones que el tkinter real no acepta, para cazar errores
de escritura. No dibuja nada; solo registra el estado de los widgets.
"""
import sys, time, types

class TclError(Exception):
    pass

_VALIDAS = {
    "Button": {"text", "width", "height", "font", "command", "bg", "fg", "state", "relief"},
    "Label": {"text", "font", "fg", "bg", "wraplength", "justify", "width", "anchor"},
    "Frame": {"width", "height", "bg"},
    "Entry": {"textvariable", "width", "font"},
}
_PACK = {"side", "padx", "pady", "fill", "expand"}
_PLACE = {"x", "y"}
_GRID = {"row", "column", "padx", "pady", "sticky", "columnspan"}

_agenda = []          # (momento, n, función, raíz)
_n = 0


def pump(segundos, hasta=None):
    """Ejecuta los after() vencidos durante `segundos` (o hasta que hasta() sea True)."""
    fin = time.time() + segundos
    while time.time() < fin:
        ahora = time.time()
        vencidos = sorted([a for a in _agenda if a[0] <= ahora], key=lambda a: (a[0], a[1]))
        for a in vencidos:
            if a in _agenda:
                _agenda.remove(a)
                a[2]()
        if hasta and hasta():
            return True
        time.sleep(0.004)
    return bool(hasta and hasta())


class StringVar:
    def __init__(self, value=""):
        self.v = value
    def get(self):
        return self.v
    def set(self, v):
        self.v = v


class _Widget:
    def __init__(self, master=None, **kw):
        self.master = master
        self.children = []
        self.opts = {}
        self.mapped = False
        self.pos = None
        if master is not None:
            master.children.append(self)
        self._chk(kw)
        self.opts.update(kw)

    def _chk(self, kw):
        for k in kw:
            if k not in _VALIDAS[type(self).__name__]:
                raise TclError(f'unknown option "-{k}" for {type(self).__name__}')

    def config(self, **kw):
        self._chk(kw)
        self.opts.update(kw)
    configure = config

    def cget(self, k):
        return self.opts.get(k)

    def _opciones(self, kw, validas, nombre):
        for k in kw:
            if k not in validas:
                raise TclError(f'bad option "-{k}" for {nombre}')

    def pack(self, **kw):
        self._opciones(kw, _PACK, "pack"); self.mapped = True; self.pos = ("pack", kw)
    def pack_forget(self):
        self.mapped = False
    def place(self, **kw):
        self._opciones(kw, _PLACE, "place"); self.mapped = True; self.pos = ("place", kw)
    def place_forget(self):
        self.mapped = False
    def grid(self, **kw):
        self._opciones(kw, _GRID, "grid"); self.mapped = True; self.pos = ("grid", kw)
    def grid_propagate(self, flag):
        pass
    def destroy(self):
        self.mapped = False


class Frame(_Widget):
    pass

class Label(_Widget):
    pass

class Entry(_Widget):
    pass

class Button(_Widget):
    def invoke(self):
        if self.opts.get("state") == "disabled":
            return
        cmd = self.opts.get("command")
        if cmd:
            cmd()


class Tk:
    def __init__(self):
        self.titulo = None
        self.vivo = True
        self.children = []
        self.proto = {}

    def title(self, t): self.titulo = t
    def geometry(self, g): self.geom = g
    def resizable(self, a, b): pass
    def iconbitmap(self, p): pass
    def protocol(self, nombre, fn): self.proto[nombre] = fn
    def mainloop(self): pump(0.01)

    def after(self, ms, fn):
        global _n
        _n += 1
        item = (time.time() + ms / 1000.0, _n, fn, self)
        _agenda.append(item)
        return item

    def after_cancel(self, item):
        if item in _agenda:
            _agenda.remove(item)

    def destroy(self):
        self.vivo = False
        for a in [a for a in _agenda if a[3] is self]:
            _agenda.remove(a)


def instalar():
    m = types.ModuleType("tkinter")
    for nombre in ("Tk", "Frame", "Label", "Button", "Entry", "StringVar", "TclError"):
        setattr(m, nombre, globals()[nombre])
    sys.modules["tkinter"] = m
    return m
