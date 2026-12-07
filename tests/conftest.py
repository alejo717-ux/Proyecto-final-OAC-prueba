import asyncio, os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
import server


class ServidorDePrueba:
    """Arranca server.py en un hilo, en un puerto libre."""

    def __init__(self, ssl_ctx=None):
        self.loop = asyncio.new_event_loop()
        self.listo = threading.Event()
        self.ssl_ctx = ssl_ctx
        self.hilo = threading.Thread(target=self._correr, daemon=True)
        self.hilo.start()
        assert self.listo.wait(5)

    def _correr(self):
        asyncio.set_event_loop(self.loop)

        async def arrancar():
            self.srv = await asyncio.start_server(server.atender, "127.0.0.1", 0,
                                                  limit=8192, ssl=self.ssl_ctx)
            self.puerto = self.srv.sockets[0].getsockname()[1]
            self.listo.set()
            await self.srv.serve_forever()
        try:
            self.loop.run_until_complete(arrancar())
        except Exception:
            pass

    @property
    def url(self):
        return f"ws://127.0.0.1:{self.puerto}"

    def parar(self):
        def _stop():
            self.srv.close()
            for t in asyncio.all_tasks(self.loop):
                t.cancel()
        self.loop.call_soon_threadsafe(_stop)
        self.hilo.join(3)


@pytest.fixture
def srv():
    server.SALAS.clear()
    s = ServidorDePrueba()
    yield s
    s.parar()
    server.SALAS.clear()
