"""
main.py — Punto de entrada del servidor (VERSIÓN CORREGIDA)
Proyecto: Trivia Multijugador

CORRECCIÓN: Usar Starlette directamente en lugar de FastAPI
porque ReactPy 1.1.0 requiere Starlette para add_websocket_route.

Ejecutar con:
  python main.py

Abrir en el navegador:
  http://localhost:8080
  (abrir en 3 pestañas para simular 3 jugadores simultáneos)
"""

import asyncio
import uvicorn
from contextlib import asynccontextmanager
from starlette.applications import Starlette
from reactpy.backend.starlette import configure, Options

from state import crear_estado_inicial
from base_datos import init_db
from corrutinas import inicializar, iniciar_corrutinas
from ui import App


# ---------------------------------------------------------------------------
# <head> de la página (título, viewport y estilos globales).
#
# NOTA: antes había una ruta "/" propia que devolvía un HTML estático con
# <div id="app"></div>, pero ese HTML NO incluye el <script> que ReactPy
# necesita para conectarse por WebSocket y dibujar la UI dentro de ese div.
# Esa ruta "tapaba" la ruta real de ReactPy (registrada por configure()),
# así que la página cargaba en blanco para siempre. Solución: dejar que
# ReactPy sirva su propio index.html (con el script incluido) y solo
# personalizar el <head> con las opciones de abajo.
# ---------------------------------------------------------------------------

HEAD = """
<title>Trivia Multijugador</title>
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: Arial, sans-serif; background: #f0f4f8; }
</style>
"""


# ---------------------------------------------------------------------------
# Evento de arranque (lifespan — la versión instalada de Starlette ya no
# soporta on_startup, así que usamos el context manager async estándar)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app):
    await init_db()
    estado_inicial = crear_estado_inicial()
    inicializar(estado_inicial, None)
    asyncio.create_task(iniciar_corrutinas())
    print("=" * 50)
    print("Trivia Multijugador iniciado")
    print("Abre http://localhost:8080 en tu navegador")
    print("Abre 3 pestañas para simular 3 jugadores")
    print("=" * 50)
    yield


# ---------------------------------------------------------------------------
# Crear app Starlette y registrar ReactPy
# ---------------------------------------------------------------------------

app = Starlette(lifespan=lifespan)

configure(app, App, Options(head=HEAD))


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # CORRECCIÓN: Se cambió el puerto de 8000 a 8080 para evitar el conflicto de sockets (WinError 10013)
    uvicorn.run(app, host="0.0.0.0", port=8080)