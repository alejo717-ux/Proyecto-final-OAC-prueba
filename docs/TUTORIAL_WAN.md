# Tutorial WAN — Tic Tac Toe 3D en Internet, gratis

Con este tutorial dos jugadores en **redes diferentes** (por ejemplo, uno en su casa y otro con datos
móviles) juegan entre sí, sin pagar y sin abrir puertos en el router.

## 1. Servicio WAN utilizado

| | |
|---|---|
| **Nombre** | Render — *Web Service*, instancia tipo **Free** |
| **Sitio oficial** | https://render.com (documentación del plan gratuito: https://render.com/docs/free) |
| **Versión** | Servicio en la nube (SaaS): no se instala ni tiene número de versión. Datos consultados en **noviembre de 2026** |
| **Cómo se obtiene** | Cuenta gratuita en render.com (se puede registrar con GitHub). Según la documentación de Render, el plan gratuito no pide tarjeta |
| **Qué ejecuta** | Nuestro `server.py` con `python server.py` (solo biblioteca estándar de Python) |

**Motivos de la elección**
1. **Es gratis** y no requiere tarjeta (el servicio de ejemplo del curso usaba un VPS de pago).
2. **Admite WebSocket** (la documentación de Render lo indica expresamente) y da **HTTPS/TLS automático** → los jugadores usan `wss://`, cifrado.
3. **Dirección pública fija** (`https://nombre.onrender.com`) sin IP pública ni redirección de puertos. Esto importa porque muchos proveedores de Internet domésticos usan CGNAT y no permiten abrir puertos.
4. Solo hace falta un repositorio de GitHub; no hay que administrar un servidor Linux.

**Límites del plan gratuito (importante para la defensa)**
- Si pasan **15 minutos sin tráfico**, el servicio se **duerme**; al siguiente acceso tarda **≈ 1 minuto** en despertar. Los mensajes del juego (y los `ping` que el cliente envía cada 20 s) cuentan como tráfico, así que durante una partida no se duerme.
- 750 horas gratis al mes por cuenta (de sobra para pruebas).
- El disco es efímero y Render puede reiniciar la instancia en cualquier momento: las salas viven en memoria y se pierden si eso ocurre (el juego muestra "Se perdió la conexión con el servidor"; basta volver al **Menú** y conectar de nuevo).

## 2. Instalación y configuración paso a paso

### Paso A — Subir el código a GitHub
1. Crea una cuenta gratuita en https://github.com.
2. **New repository** → nombre `tictactoe3d` → *Public* → Create.
3. En el repositorio: **Add file → Upload files** → arrastra el contenido de la carpeta del proyecto
   (`server.py`, `ws.py`, `logica.py`, `requirements.txt`, `render.yaml` y, si quieres, el resto) → **Commit changes**.
   - El servidor solo necesita `server.py`, `ws.py`, `logica.py` y `requirements.txt`.
   - ✅ El proyecto no contiene contraseñas ni claves. **Nunca** subas tokens ni credenciales.

### Paso B — Crear el servicio en Render
1. Entra a https://dashboard.render.com e inicia sesión (puedes usar "Sign in with GitHub").
2. **New +** → **Web Service** → elige tu repositorio `tictactoe3d` (te pedirá autorizar a Render a leer tus repositorios).
3. Completa el formulario:

| Campo | Valor |
|---|---|
| Name | `tictactoe3d-servidor` (si está tomado, Render añade un sufijo) |
| Language / Runtime | **Python 3** |
| Branch | `main` |
| Region | la más cercana (para Panamá, *Virginia / US East*) |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python server.py` |
| Instance Type | **Free** |

4. **Create Web Service**. Render clona el repositorio, ejecuta el *build* y arranca el servidor. En **Logs** debe aparecer
   `Servidor TicTacToe 3D escuchando en 0.0.0.0:10000` y el estado pasa a **Live**.
5. Arriba verás tu dirección, por ejemplo `https://tictactoe3d-servidor.onrender.com`. **Esa es la dirección WAN.**

*Alternativa de un clic:* **New + → Blueprint** y selecciona el repositorio; Render lee `render.yaml`
(que ya trae los mismos valores) y crea el servicio.

### Paso C — Comprobar que está activo
Abre la dirección en el navegador. Debe mostrar: **`Servidor TicTacToe 3D activo`**.
(Si tarda ~1 minuto, estaba dormido: es normal.)

### Paso D — Integración con el programa
No hay que modificar el código. El juego deduce el modo por la dirección que escribas:

| Escribes en "Servidor" | El juego usa | Uso |
|---|---|---|
| `192.168.1.20` o `192.168.1.20:9000` | `ws://192.168.1.20:8765` | LAN |
| `tictactoe3d-servidor.onrender.com` | `wss://tictactoe3d-servidor.onrender.com:443` | WAN |
| `wss://…` / `https://…` / `ws://…` | tal cual | cualquiera |

## 3. Direcciones, puertos, protocolos, comandos y archivos

| Elemento | Valor |
|---|---|
| Dirección WAN | `tictactoe3d-servidor.onrender.com` |
| Puerto público | **443** (HTTPS/WSS). Render lo recibe y lo reenvía a nuestro programa |
| Puerto interno | el de la variable de entorno `PORT` (Render usa 10000); `server.py` la lee solo. En LAN, 8765 |
| Protocolo | WebSocket (RFC 6455) sobre TLS (`wss`), mensajes JSON de texto |
| Comando de arranque | `python server.py` (opciones: `--puerto 9000`, `--host 0.0.0.0`) |
| Health check | `GET /salud` (cualquier ruta HTTP responde 200 "Servidor TicTacToe 3D activo") |
| Archivos | `server.py` (servidor), `ws.py` (WebSocket), `logica.py` (reglas), `requirements.txt` (vacío de dependencias), `render.yaml` (blueprint) |

## 4. Tutorial para probar en WAN (de la preparación al segundo jugador)

**Anfitrión (jugador 1)**
1. Verifica que el servicio esté **Live** y abre su URL en el navegador (así se despierta). Espera el texto "Servidor TicTacToe 3D activo".
2. En su PC: `python juego.py` (o `Juego.exe`).
3. Nombre: `Ana` · Servidor: `tictactoe3d-servidor.onrender.com` · Sala: `examen1` → **Conectar a un servidor**.
4. Aparece el tablero con "Esperando a otro jugador..." (Eres **X**).

**Segundo jugador (otra red, otra ciudad o datos móviles)**
5. En su PC: `python juego.py`.
6. Nombre: `Beto` · el **mismo** Servidor · la **misma** Sala `examen1` → **Conectar a un servidor**.
7. Ambos ven "Sala: examen1 | Tú: X/O | Rival: …". Empieza la X; el turno aparece abajo.
8. Jueguen hasta una victoria (la línea se marca en amarillo/rojo) o empate. Pulsen **Jugar otra vez** los dos: el tablero se limpia **sin reiniciar el servidor**.
9. Pruebas sugeridas para la defensa: clic en casilla ocupada ("Jugada Inválida"), clic fuera de turno ("No es tu turno"), cerrar la ventana de un jugador ("Rival desconectado").

> Para la **demostración**: abre la URL en el navegador 2 minutos antes para que el servicio esté despierto.
> La dirección debe estar activa durante la prueba acordada con el profesor.

## 5. Detener el servicio
- **En Render:** Dashboard → tu servicio → **Settings** → **Suspend Service** (se puede reanudar) o **Delete Web Service** (borra la URL).
- **Servidor local (LAN):** `Ctrl+C` en la terminal donde corre `python server.py`, o cierra la ventana.
- Para volver a LAN o a cualquier otro servidor basta cambiar la dirección en el menú del juego.

## 6. Errores comunes y soluciones

| Error | Causa | Solución |
|---|---|---|
| Mensaje "Conectando… intento 2/4 (el servidor puede estar despertando)" | El servicio gratuito estaba dormido (15 min sin uso) | Espera hasta ~1 minuto; el juego reintenta solo. Mejor: abre la URL en el navegador antes |
| "No se encontró esa dirección" | Dominio mal escrito, sin Internet, o el servicio fue eliminado | Copia el dominio exacto del panel de Render, sin `/` final y sin espacios |
| "Tiempo de espera agotado" / "El servidor no respondió como se esperaba" | El servicio aún arranca, está suspendido o falló el *deploy* | En Render revisa **Logs** y que el estado sea **Live**; reanuda si estaba suspendido |
| Build falla en Render | Archivos faltantes en GitHub (`ws.py`, `logica.py`, `requirements.txt`) o *Start Command* incorrecto | Sube todos los archivos; Start Command debe ser exactamente `python server.py` |
| "La sala 'X' ya tiene 2 jugadores" | Ya hay dos jugadores en esa sala | Usa otro nombre de sala |
| Los dos están conectados pero no se ven | Servidor o sala distintos | Escriban exactamente el mismo servidor y sala |
| "El certificado del servidor no es válido" | Reloj del PC muy desfasado o red que intercepta HTTPS | Corrige fecha/hora; prueba otra red |

## 7. Otras vías gratuitas evaluadas (por si Render no está disponible)

| Opción | Gratis | Comentario |
|---|---|---|
| **Túnel Cloudflare (`cloudflared`)** | Sí, sin cuenta | Corre `python server.py` en tu PC y en otra terminal `cloudflared tunnel --url http://localhost:8765`; muestra una URL `https://algo.trycloudflare.com` que los jugadores escriben en "Servidor". Tu PC debe quedar encendido; Cloudflare lo describe como solo para pruebas/desarrollo y sin garantía de disponibilidad. No lo pude probar de punta a punta desde mi entorno |
| **Oracle Cloud "Always Free"** | Sí (requiere verificar cuenta) | Es lo más parecido al VPS del curso: una VM Linux siempre encendida donde se instala Python y se ejecuta `server.py` (abrir el puerto 8765 en la lista de seguridad y en el firewall). Puede no haber capacidad disponible y Oracle puede reclamar instancias casi sin uso |
| **VPN (Tailscale / ZeroTier)** | Sí | Ambos PCs entran a una red privada virtual y juegan como en LAN (`Crear partida LAN` + IP de la VPN). Requiere instalar el programa en los dos PCs |
| Redirección de puertos en el router | Sí | Solo si tu proveedor te da IP pública (no CGNAT) y puedes abrir el puerto 8765 |
| *No recomendadas* | — | playit.gg (el túnel TCP genérico es de pago), Fly.io (ya no hay plan gratis para cuentas nuevas), Google Cloud Run (pide tarjeta, no está pensado para conexiones largas) |

## Fuentes
- Render — plan gratuito: https://render.com/docs/free
- Render — WebSockets: https://render.com/docs/websocket
- Render — plataformas con plan gratuito en 2026: https://render.com/articles/platforms-with-a-real-free-tier-for-developers-in-2026
- Cloudflare — Quick Tunnels: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/
- Comparativa de hosting gratuito: https://gregale.dev/articles/free-backend-hosting-tiers-compared
- playit.gg: https://playit.gg/
