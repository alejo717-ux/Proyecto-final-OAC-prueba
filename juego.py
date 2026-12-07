"""
juego.py - Tic Tac Toe 3D (4x4x4) con interfaz tkinter.

Modos de juego:
  * Contra el Bot (sin red)           - fácil / medio / difícil
  * 2 jugadores en el mismo PC
  * Multijugador por red (LAN o WAN)  - se conecta a un servidor (server.py)
  * Crear partida LAN                 - este PC hace de servidor Y juega

El tablero mantiene el diseño del código del profesor: 4 capas (Z=0 abajo a
la izquierda ... Z=3 arriba a la derecha), 64 botones, X azul, O roja y la
línea ganadora en amarillo sobre rojo.

Ejecutar:   python juego.py
"""

import json
import os
import queue
import random
import threading
import time
import traceback
import tkinter as tk

import bot
import red
import server
import ws
from logica import Partida, MARCAS, SIMBOLO, coordenadas

TITULO = "Tic Tac Toe 3D"
ARCHIVO_CONFIG = os.path.join(os.path.expanduser("~"), ".tictactoe3d.json")
NOMBRES_NIVEL = {"facil": "Fácil", "medio": "Medio", "dificil": "Difícil"}
FUENTE_BOTON = ("Helvetica", 15)


def cargar_config():
    try:
        with open(ARCHIVO_CONFIG, encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_config(datos):
    try:
        with open(ARCHIVO_CONFIG, "w", encoding="utf-8") as f:
            json.dump(datos, f)
    except OSError:
        pass


class Juego:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(TITULO)
        self.root.geometry("1040x720+100+5")
        self.root.resizable(0, 0)
        try:
            ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cubo.ico")
            if os.path.exists(ruta):
                self.root.iconbitmap(ruta)
        except Exception:
            pass                                     # el icono es opcional

        self.cola = queue.Queue()                    # eventos de red y de bot hacia la ventana
        self.modo = None                             # None | "bot" | "local" | "red"
        self.partida = None                          # Partida local (bot / local)
        self.estado = None                           # estado a dibujar (dict)
        self.nivel = "medio"
        self.red = None                              # ClienteRed
        self.servidor = None                         # ServidorEnHilo si somos anfitrión
        self.yo = None                               # 0 / 1 en modo red
        self.sala = ""
        self.conectado = False
        self.esperando_respuesta = False
        self.token = 0                               # invalida resultados viejos del bot
        self.bot_pensando = False
        self.mensaje = ""                            # mensaje transitorio (arriba)
        self.cache = [None] * 64
        self.mostrar_ip = None
        self.cfg = cargar_config()

        self._construir_menu()
        self._construir_tablero()
        self.mostrar_menu()
        self.root.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.root.after(50, self._sondear)

    # ------------------------------------------------------------------
    # Construcción de pantallas
    # ------------------------------------------------------------------
    def _construir_menu(self):
        m = self.f_menu = tk.Frame(self.root, width=1040, height=720)
        tk.Label(m, text="TIC TAC TOE 3D", font=("Helvetica", 36, "bold"), fg="navy").pack(pady=(25, 0))
        tk.Label(m, text="Tablero 4 x 4 x 4  -  gana quien alinee 4", font=("Helvetica", 14),
                 fg="gray30").pack(pady=(0, 12))

        # --- Bot / local
        tk.Label(m, text="Jugar sin red", font=("Helvetica", 16, "bold")).pack()
        fila = tk.Frame(m)
        fila.pack(pady=4)
        tk.Label(fila, text="Dificultad del Bot:", font=("Helvetica", 13)).pack(side="left", padx=6)
        self.btn_nivel = {}
        for n in bot.NIVELES:
            b = tk.Button(fila, text=NOMBRES_NIVEL[n], width=8, font=("Helvetica", 12),
                          command=lambda n=n: self.elegir_nivel(n))
            b.pack(side="left", padx=3)
            self.btn_nivel[n] = b
        self.elegir_nivel(self.cfg.get("nivel", "medio"))
        fila = tk.Frame(m)
        fila.pack(pady=4)
        tk.Button(fila, text="Jugar contra el Bot", width=22, font=FUENTE_BOTON,
                  command=self.iniciar_bot).pack(side="left", padx=6)
        tk.Button(fila, text="2 jugadores (mismo PC)", width=22, font=FUENTE_BOTON,
                  command=self.iniciar_local).pack(side="left", padx=6)

        # --- Red
        tk.Label(m, text="Multijugador por red (LAN / WAN)", font=("Helvetica", 16, "bold")).pack(pady=(22, 0))
        self.var_nombre = tk.StringVar(value=self.cfg.get("nombre", "Jugador"))
        self.var_servidor = tk.StringVar(value=self.cfg.get("servidor", "localhost"))
        self.var_sala = tk.StringVar(value=self.cfg.get("sala", "sala1"))
        for etiqueta, var, ancho in (("Tu nombre:", self.var_nombre, 18),
                                     ("Servidor (IP o dirección):", self.var_servidor, 34),
                                     ("Sala:", self.var_sala, 18)):
            fila = tk.Frame(m)
            fila.pack(pady=3)
            tk.Label(fila, text=etiqueta, font=("Helvetica", 13), width=24, anchor="e").pack(side="left")
            tk.Entry(fila, textvariable=var, width=ancho, font=("Helvetica", 13)).pack(side="left", padx=6)
        fila = tk.Frame(m)
        fila.pack(pady=8)
        self.btn_conectar = tk.Button(fila, text="Conectar a un servidor", width=22, font=FUENTE_BOTON,
                                      command=self.conectar)
        self.btn_conectar.pack(side="left", padx=6)
        self.btn_crear = tk.Button(fila, text="Crear partida LAN", width=22, font=FUENTE_BOTON,
                                   command=self.crear_partida_lan)
        self.btn_crear.pack(side="left", padx=6)
        self.lbl_menu = tk.Label(m, text="", font=("Helvetica", 13), fg="red", wraplength=900, justify="center")
        self.lbl_menu.pack(pady=8)
        tk.Label(m, text="Ejemplos de servidor:  192.168.1.20 (LAN)   |   mi-juego.onrender.com (WAN)",
                 font=("Helvetica", 11), fg="gray40").pack()
        tk.Button(m, text="Salir", width=8, font=("Helvetica", 12), command=self.cerrar).pack(pady=14)

    def _construir_tablero(self):
        f = self.f_juego = tk.Frame(self.root, width=1040, height=720)
        f.grid_propagate(False)
        self.botones = []
        for b in range(64):
            self.botones.append(tk.Button(f, text=" ", width=5, height=1, font=FUENTE_BOTON,
                                          command=lambda i=b: self.click(i)))
        # Misma disposición del código del profesor
        contador = 0
        for z in range(3, -1, -1):
            for y in range(4):
                for x in range(4):
                    self.botones[contador].grid(row=y + z * 4, column=x + (3 - z) * 4)
                    contador += 1
        self.lbl_estado = tk.Label(f, text="", font="arial, 20", fg="green")
        self.lbl_estado.place(x=20, y=5)
        self.lbl_x = tk.Label(f, text="X=", font="arial, 20", fg="green")
        self.lbl_x.place(x=20, y=50)
        self.lbl_y = tk.Label(f, text="Y=", font="arial, 20", fg="green")
        self.lbl_y.place(x=20, y=100)
        self.lbl_z = tk.Label(f, text="Z=", font="arial, 20", fg="green")
        self.lbl_z.place(x=20, y=150)
        self.lbl_turno = tk.Label(f, text="", font="arial, 20", fg="green")
        self.lbl_turno.place(x=500, y=620)
        self.lbl_info = tk.Label(f, text="", font=("arial", 13), fg="black")
        self.lbl_info.place(x=300, y=560)
        self.lbl_host = tk.Label(f, text="", font=("arial", 13), fg="dark green")
        self.lbl_host.place(x=300, y=590)
        self.lbl_ayuda = tk.Label(f, text="Capas: Z=0 (abajo izq.) ... Z=3 (arriba der.)",
                                  font=("arial", 11), fg="gray40")
        self.lbl_ayuda.place(x=300, y=675)
        self.btn_otra = tk.Button(f, text="Jugar otra vez", font=FUENTE_BOTON, command=self.otra_partida)
        self.btn_bot_espera = tk.Button(f, text="Jugar contra el Bot", font=FUENTE_BOTON,
                                        command=self.bot_mientras_espera)
        self.btn_menu = tk.Button(f, text="Menú", width=5, height=1, font=FUENTE_BOTON, command=self.volver_menu)
        self.btn_menu.grid(row=2, column=8)
        self.btn_salir = tk.Button(f, text="Salir", width=5, height=1, font=FUENTE_BOTON, command=self.cerrar)
        self.btn_salir.grid(row=2, column=10)

    # ------------------------------------------------------------------
    # Navegación
    # ------------------------------------------------------------------
    def mostrar_menu(self):
        self.f_juego.pack_forget()
        self.f_menu.pack()

    def mostrar_tablero(self):
        self.f_menu.pack_forget()
        self.f_juego.pack()
        self.cache = [None] * 64
        self.mensaje = ""
        self.lbl_x.config(text="X=")
        self.lbl_y.config(text="Y=")
        self.lbl_z.config(text="Z=")

    def volver_menu(self):
        self._apagar_todo()
        self.modo = None
        self.mostrar_menu()

    def _apagar_todo(self):
        self.token += 1
        self.bot_pensando = False
        self.conectado = False
        self.esperando_respuesta = False
        if self.red:
            self.red.detener()
            self.red = None
        if self.servidor:
            self.servidor.detener()
            self.servidor = None
        self.btn_conectar.config(text="Conectar a un servidor", command=self.conectar, state="normal")
        self.btn_crear.config(state="normal")

    def cerrar(self):
        self._apagar_todo()
        guardar_config(self._config_actual())
        try:
            self.root.destroy()
        except Exception:
            pass

    def _config_actual(self):
        cfg = dict(self.cfg)
        cfg.update(nivel=self.nivel, nombre=self.var_nombre.get().strip()[:16] or "Jugador",
                   servidor=self.var_servidor.get().strip(), sala=self.var_sala.get().strip())
        return cfg

    # ------------------------------------------------------------------
    # Modos sin red: Bot y 2 jugadores locales
    # ------------------------------------------------------------------
    def elegir_nivel(self, nivel):
        if nivel not in bot.NIVELES:
            nivel = "medio"
        self.nivel = nivel
        for n, b in self.btn_nivel.items():
            b.config(bg="#9ad0ff" if n == nivel else "#f0f0f0", relief="sunken" if n == nivel else "raised")

    def _empezar_local(self, modo):
        self._apagar_todo()
        self.modo = modo
        self.partida = Partida(0)
        self.yo = 0
        self.mostrar_tablero()
        self._mostrar_info("" if modo == "local" else
                           f"Tú: Jugador 1 (X)  -  Bot ({NOMBRES_NIVEL[self.nivel]}): Jugador 2 (O)")
        self.lbl_host.config(text="")
        self._refrescar()

    def iniciar_bot(self):
        self._empezar_local("bot")

    def iniciar_local(self):
        self._empezar_local("local")

    def _estado_local(self):
        p = self.partida
        return {"tablero": p.tablero, "turno": p.turno, "estado": p.estado, "ganador": p.ganador,
                "linea": p.linea, "jugadores": ["Jugador 1", "Jugador 2" if self.modo == "local" else "Bot"],
                "revancha": [False, False], "aviso": None}

    def _turno_bot(self):
        """Si le toca al bot, lo hace pensar en un hilo (no congela la ventana)."""
        p = self.partida
        if self.modo != "bot" or p.estado != "jugando" or p.turno != 1 or self.bot_pensando:
            return
        self.bot_pensando = True
        token, tablero, nivel = self.token, list(p.tablero), self.nivel

        def pensar():
            t0 = time.monotonic()
            try:
                i = bot.elegir_jugada(tablero, MARCAS[1], nivel)
            except Exception:
                traceback.print_exc()
                i = None
            time.sleep(max(0.0, 0.45 - (time.monotonic() - t0)))      # pausa natural
            self.cola.put((("bot", token), "bot", i))
        threading.Thread(target=pensar, daemon=True).start()

    # ------------------------------------------------------------------
    # Red
    # ------------------------------------------------------------------
    def _iniciar_red(self, url, mostrar_ip=None):
        self.cfg = self._config_actual()
        guardar_config(self.cfg)
        sala = self.var_sala.get().strip() or "sala1"
        nombre = self.var_nombre.get().strip()[:16] or "Jugador"
        self.sala = sala
        self.mostrar_ip = mostrar_ip
        self.lbl_menu.config(text="", fg="red")
        self.red = red.ClienteRed(url, sala, nombre, self.cola)
        self.red.start()
        self.btn_conectar.config(text="Cancelar", command=self.cancelar_conexion)
        self.btn_crear.config(state="disabled")
        self.lbl_menu.config(text="Conectando...", fg="blue")

    def conectar(self):
        try:
            ws.separar_url(self.var_servidor.get())
        except ValueError as e:
            self.lbl_menu.config(text=str(e), fg="red")
            return
        self._apagar_todo()
        self.modo = "red"
        self._iniciar_red(self.var_servidor.get())

    def crear_partida_lan(self):
        self._apagar_todo()
        srv = server.ServidorEnHilo(ws.PUERTO_POR_DEFECTO)
        try:
            srv.iniciar()
        except OSError:
            self.lbl_menu.config(
                text=f"No se pudo abrir el puerto {ws.PUERTO_POR_DEFECTO}. ¿Ya hay un servidor abierto (server.py)? "
                     "Ciérralo o usa 'Conectar a un servidor' con localhost.", fg="red")
            return
        self.servidor = srv
        self.modo = "red"
        ips = server.ips_locales()
        texto = ("Rival: conéctate a  " + "  o  ".join(f"{ip}:{ws.PUERTO_POR_DEFECTO}" for ip in ips)) \
            if ips else "Rival: conéctate a la IP de este PC (puerto 8765)"
        self._iniciar_red(f"127.0.0.1:{ws.PUERTO_POR_DEFECTO}", mostrar_ip=texto)

    def cancelar_conexion(self):
        self.volver_menu()
        self.lbl_menu.config(text="Conexión cancelada", fg="gray30")

    def bot_mientras_espera(self):
        """Nadie se conectó: sale de la sala y juega contra el bot."""
        self.iniciar_bot()

    # ------------------------------------------------------------------
    # Eventos (hilos -> ventana)
    # ------------------------------------------------------------------
    def _sondear(self):
        try:
            while True:
                try:
                    ev = self.cola.get_nowait()
                except queue.Empty:
                    break
                try:
                    self._procesar_evento(ev)
                except Exception:
                    traceback.print_exc()
        finally:
            try:
                self.root.after(50, self._sondear)
            except Exception:
                pass

    def _procesar_evento(self, ev):
        origen, tipo, datos = ev
        if tipo == "bot":
            if origen != ("bot", self.token) or self.modo != "bot":
                return
            self.bot_pensando = False
            p = self.partida
            if p.estado != "jugando" or p.turno != 1:
                return
            if datos is None or not p.jugar(1, datos)[0]:
                datos = random.choice([i for i in range(64) if p.tablero[i] == 0])
                p.jugar(1, datos)
            self.mensaje = ""
            self._refrescar()
            return
        if origen is not self.red or self.modo != "red":
            return                                      # evento de una conexión ya abandonada
        if tipo == "conectando":
            intento, total = datos
            txt = "Conectando..." if intento == 1 else \
                f"Conectando... intento {intento}/{total} (el servidor puede estar despertando, hasta ~1 min)"
            self.lbl_menu.config(text=txt, fg="blue")
        elif tipo == "fallo":
            self._volver_con_error(datos)
        elif tipo == "cerrado":
            if not self.conectado:                       # se cayó antes de entrar a la sala
                self._volver_con_error(datos)
            else:                                        # se cayó en plena partida
                self.conectado = False
                self.mensaje = datos
                self._refrescar()
        elif tipo == "msg":
            self._mensaje_servidor(datos)

    def _volver_con_error(self, texto):
        self._apagar_todo()
        self.modo = None
        self.mostrar_menu()
        self.lbl_menu.config(text=texto, fg="red")

    def _mensaje_servidor(self, msg):
        t = msg.get("t")
        if t == "welcome":
            self.conectado = True
            self.yo = msg.get("you")
            self.sala = msg.get("sala", self.sala)
            self.mostrar_tablero()
            self.lbl_menu.config(text="")
            self.lbl_host.config(text=self.mostrar_ip or "")
            self.estado = None
        elif t == "estado":
            self.estado = msg
            self.esperando_respuesta = False
            self.mensaje = msg.get("aviso") or ""
            self._refrescar()
        elif t == "error":
            self.esperando_respuesta = False
            texto = str(msg.get("msg", "Error"))
            if self.conectado:                           # jugada rechazada por el servidor
                self.mensaje = texto
                self._refrescar()
            else:                                        # error al unirse (sala llena, nombre inválido...)
                self._volver_con_error(texto)

    # ------------------------------------------------------------------
    # Acciones del jugador
    # ------------------------------------------------------------------
    def click(self, i):
        x, y, z = coordenadas(i)
        self.lbl_x.config(text=f"X={x}")
        self.lbl_y.config(text=f"Y={y}")
        self.lbl_z.config(text=f"Z={z}")
        if self.modo in ("bot", "local"):
            p = self.partida
            if p.estado != "jugando":
                return
            if self.modo == "bot" and (p.turno != 0 or self.bot_pensando):
                self.mensaje = "Espera tu turno"
                self._refrescar()
                return
            ok, motivo = p.jugar(p.turno, i)
            self.mensaje = "" if ok else "Jugada Inválida"
            self._refrescar()
        elif self.modo == "red":
            e = self.estado
            if not self.conectado or not e or e.get("estado") != "jugando":
                return
            if e.get("turno") != self.yo:
                self.mensaje = "No es tu turno"
                self._refrescar()
                return
            if e["tablero"][i] != 0:
                self.mensaje = "Jugada Inválida"
                self._refrescar()
                return
            if self.esperando_respuesta:
                return
            self.esperando_respuesta = True
            self.mensaje = ""
            self.red.enviar({"t": "move", "i": i})

    def otra_partida(self):
        if self.modo in ("bot", "local"):
            self.partida.reiniciar(1 - self.partida.inicio)        # alterna quién abre
            self.mensaje = ""
            self.bot_pensando = False
            self.token += 1
            self._refrescar()
        elif self.modo == "red" and self.conectado:
            self.red.enviar({"t": "rematch"})

    # ------------------------------------------------------------------
    # Dibujo
    # ------------------------------------------------------------------
    def _mostrar_info(self, texto):
        self.lbl_info.config(text=texto)

    def _refrescar(self):
        """Dibuja el estado actual (local o del servidor) en la ventana."""
        e = self._estado_local() if self.modo in ("bot", "local") else self.estado
        if self.modo == "red":
            self._info_red(e)
        if not e:
            self.lbl_estado.config(text=self.mensaje or "Conectado, esperando datos...", fg="blue")
            self.lbl_turno.config(text="")
            self.btn_otra.place_forget()
            self.btn_bot_espera.place_forget()
            return
        linea = set(e["linea"] or [])
        for i in range(64):
            m = e["tablero"][i]
            clave = (m, i in linea)
            if self.cache[i] == clave:
                continue
            self.cache[i] = clave
            if i in linea:
                self.botones[i].config(text=SIMBOLO[m], font="arial 15", fg="yellow", bg="red")
            elif m == 1:
                self.botones[i].config(text="X", font="arial 15", fg="blue", bg="white")
            elif m == 2:
                self.botones[i].config(text="O", font="arial 15", fg="red", bg="white")
            else:
                self.botones[i].config(text="", font="arial 15", fg="blue", bg="white")

        estado, turno = e["estado"], e["turno"]
        self.btn_otra.place_forget()
        self.btn_bot_espera.place_forget()
        color = "green"
        turno_txt = ""
        if not self.conectado and self.modo == "red":
            texto, color = (self.mensaje or "Sin conexión con el servidor"), "red"
        elif estado == "esperando":
            texto, color = (self.mensaje or "Esperando a otro jugador..."), "orange red"
            self.btn_bot_espera.place(x=300, y=500)
        elif estado == "jugando":
            texto = self.mensaje
            color = "red" if self.mensaje else "green"
            turno_txt = self._texto_turno(e)
        elif estado == "empate":
            texto, color = "¡Empate!", "blue"
            self._boton_revancha(e)
        else:                                            # ganada
            g = e["ganador"]
            if self.modo == "local":
                texto = f"Jugador {g + 1} GANÓ"
            elif g == self.yo:
                texto = "¡Ganaste!"
            else:
                texto = "Perdiste" if self.modo == "bot" else f"Ganó {e['jugadores'][g] or 'el rival'}"
            color = "blue"
            self._boton_revancha(e)
        self.lbl_estado.config(text=texto[:48], fg=color)   # cabe sin tapar el tablero
        self.lbl_turno.config(text=turno_txt)
        if estado == "jugando" and self.modo == "bot":
            self._turno_bot()
        if self.modo == "bot" and estado == "jugando" and self.partida.turno == 1:
            self.lbl_turno.config(text="Bot pensando...")

    def _texto_turno(self, e):
        t = e["turno"]
        marca = SIMBOLO[MARCAS[t]]
        if self.modo == "red":
            return f"Tu turno ({marca})" if t == self.yo else f"Turno de {e['jugadores'][t] or 'rival'} ({marca})"
        if self.modo == "bot":
            return f"Tu turno ({marca})" if t == 0 else f"Turno del Bot ({marca})"
        return f"Jugador {t + 1} ({marca})"

    def _boton_revancha(self, e):
        if self.modo == "red":
            yo, otro = self.yo, 1 - self.yo
            if e["revancha"][yo]:
                self.btn_otra.config(text="Esperando al rival...", state="disabled")
            else:
                self.btn_otra.config(text="El rival quiere otra" if e["revancha"][otro] else "Jugar otra vez",
                                     state="normal")
        else:
            self.btn_otra.config(text="Jugar otra vez", state="normal")
        self.btn_otra.place(x=300, y=500)

    def _info_red(self, e):
        if not self.conectado:
            self.lbl_info.config(text="")
            return
        marca = SIMBOLO[MARCAS[self.yo]] if self.yo in (0, 1) else "?"
        j = (e or {}).get("jugadores", [None, None])
        rival = j[1 - self.yo] if self.yo in (0, 1) else None
        self.lbl_info.config(text=f"Sala: {self.sala}  |  Tú: {marca}  |  Rival: {rival or '(nadie aún)'}")

    # ------------------------------------------------------------------
    def ejecutar(self):
        self.root.mainloop()


if __name__ == "__main__":
    Juego().ejecutar()
