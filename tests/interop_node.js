// Interoperabilidad: cliente WebSocket NATIVO de Node.js (implementación independiente de
// la mía) contra server.py. Uso: node interop_node.js <puerto>
const puerto = process.argv[2] || 8765;
const url = `ws://127.0.0.1:${puerto}/`;
const cliente = (nombre) => new Promise((res, rej) => {
  const ws = new WebSocket(url);
  const c = { ws, msgs: [], nombre, cerrado: null };
  ws.onmessage = (e) => c.msgs.push(JSON.parse(e.data));
  ws.onclose = (e) => { c.cerrado = e.code; };
  ws.onopen = () => res(c);
  ws.onerror = () => rej(new Error("no conectó " + nombre));
});
const sig = async (c, pred, ms = 3000) => {
  const fin = Date.now() + ms;
  for (;;) {
    const i = c.msgs.findIndex(pred);
    if (i >= 0) return c.msgs.splice(i, 1)[0];
    if (Date.now() > fin) throw new Error("timeout esperando mensaje en " + c.nombre);
    await new Promise(r => setTimeout(r, 20));
  }
};
const ok = (cond, msg) => { if (!cond) throw new Error("FALLO: " + msg); };
const env = (c, o) => c.ws.send(JSON.stringify(o));

(async () => {
  const a = await cliente("A"), b = await cliente("B");
  env(a, { t: "join", sala: "NODE1", nombre: "Ñandú ✓ 🎲" });
  let w = await sig(a, m => m.t === "welcome");
  ok(w.you === 0 && w.marca === "X", "A debe ser X");
  let e = await sig(a, m => m.t === "estado");
  ok(e.estado === "esperando", "A espera");
  ok(e.jugadores[0] === "Ñandú ✓ 🎲", "unicode ida y vuelta: " + e.jugadores[0]);
  env(b, { t: "join", sala: "NODE1", nombre: "B" });
  w = await sig(b, m => m.t === "welcome");
  ok(w.you === 1 && w.marca === "O", "B debe ser O");
  await sig(b, m => m.t === "estado" && m.estado === "jugando");
  await sig(a, m => m.t === "estado" && m.estado === "jugando");
  // X gana con la diagonal espacial 0,21,42,63 (caso 13 del enunciado)
  const jugadas = [[a, 0], [b, 1], [a, 21], [b, 2], [a, 42], [b, 3], [a, 63]];
  for (const [c, i] of jugadas) {
    env(c, { t: "move", i });
    e = await sig(a, m => m.t === "estado");
    await sig(b, m => m.t === "estado");
  }
  ok(e.estado === "ganada" && e.ganador === 0, "ganó X");
  ok(JSON.stringify(e.linea) === "[0,21,42,63]", "línea " + JSON.stringify(e.linea));
  env(a, { t: "ping" });
  await sig(a, m => m.t === "pong");
  env(b, { t: "move", i: 20 });
  const err = await sig(b, m => m.t === "error");
  ok(/terminó/.test(err.msg), "tras ganar: " + err.msg);
  // mensaje de ~5 KB (longitud extendida de 16 bits) procesado sin romper la conexión
  env(a, { t: "ping", relleno: "X".repeat(5000) });
  await sig(a, m => m.t === "pong");
  // mensaje > MAX_MENSAJE (16 KB): el servidor debe cerrar con 1009
  a.ws.send("Y".repeat(20000));
  const fin = Date.now() + 3000;
  while (a.cerrado === null && Date.now() < fin) await new Promise(r => setTimeout(r, 20));
  ok(a.cerrado === 1009, "cierre 1009 por mensaje enorme, código=" + a.cerrado);
  // cierre ordenado del otro lado
  b.ws.close(1000);
  const fin2 = Date.now() + 3000;
  while (b.cerrado === null && Date.now() < fin2) await new Promise(r => setTimeout(r, 20));
  ok(b.cerrado === 1000, "cierre ordenado, código=" + b.cerrado);
  console.log("INTEROP NODE: OK (handshake, UTF-8/emoji, longitud extendida, ping, cierre 1009 y 1000)");
  process.exit(0);
})().catch(e => { console.error(e.message); process.exit(1); });
