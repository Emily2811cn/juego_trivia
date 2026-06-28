"""
corrutinas.py — Corrutinas Autónomas asyncio (Persona 2)
Proyecto: Trivia Multijugador

¿De qué trata este archivo?
------------------------------
Implementa las 3 corrutinas autónomas que el profesor exige.
Son tareas que corren en el servidor de forma continua e
independiente de los clics de los jugadores.

Usan asyncio.create_task() y asyncio.sleep() para no bloquear
el Event Loop — mientras el timer corre, el servidor sigue
aceptando respuestas de otros jugadores simultáneamente.

Las 3 corrutinas:
  1. temporizador_ronda()   → cuenta regresiva reflejada en pantalla
  2. cierre_automatico()    → cierra la ronda si el tiempo se agota
  3. penalizacion_inactivos() → resta puntos a quienes no respondieron

Cada una llama a update(estado, accion) para modificar el GameState
de forma pura — sin mutar nada directamente.
"""

import asyncio
import time
from state import (
    GameState, update,
    ACCION_TICK_TIMER, ACCION_FIN_RONDA, ACCION_SIGUIENTE,
    ACCION_FIN_PARTIDA, ACCION_RESPONDER, ACCION_PENALIZAR,
    ESTADO_JUGANDO, ESTADO_FIN,
    TIEMPO_POR_PREGUNTA, TOTAL_PREGUNTAS,
    todos_respondieron,
)


# ---------------------------------------------------------------------------
# Estado compartido en memoria (hilo único de asyncio)
# ---------------------------------------------------------------------------
# El Event Loop de asyncio es de un solo hilo, por lo que acceder a
# _estado_global desde corrutinas es seguro — no hay condiciones de carrera.
# Toda modificación pasa por update() que retorna un estado nuevo.

_estado_global: GameState = None
_callbacks_ui = []   # callbacks de ReactPy (uno por jugador/pestaña conectada)


def inicializar(estado_inicial: GameState, callback_ui):
    """
    Registra el estado inicial y, si se provee, un callback de ReactPy.
    Se llama una vez al arrancar el servidor (callback_ui=None en ese caso).
    """
    global _estado_global
    _estado_global = estado_inicial
    if callback_ui is not None:
        registrar_callback(callback_ui)


def registrar_callback(callback_ui):
    """
    Suscribe el set_estado() de una pestaña/jugador conectado para que
    reciba las actualizaciones automáticas que generan las corrutinas.
    Cada pestaña abierta llama a esto una sola vez al montarse.
    """
    if callback_ui not in _callbacks_ui:
        _callbacks_ui.append(callback_ui)


def quitar_callback(callback_ui):
    """Desuscribe un callback (p.ej. cuando se cierra/desmonta una pestaña)."""
    if callback_ui in _callbacks_ui:
        _callbacks_ui.remove(callback_ui)


def get_estado() -> GameState:
    """Retorna el estado actual (lectura pura)."""
    return _estado_global


def aplicar_accion(accion: dict) -> GameState:
    """
    Aplica una acción al estado global usando update() puro.
    Notifica a TODAS las pestañas/jugadores conectados del cambio
    para que ReactPy redibuje sus pantallas.
    FUNCIÓN PURA respecto al GameState.
    """
    global _estado_global
    _estado_global = update(_estado_global, accion)
    for callback_ui in list(_callbacks_ui):
        callback_ui(_estado_global)   # ReactPy redibuja esa pestaña
    return _estado_global


# ---------------------------------------------------------------------------
# CORRUTINA 1 — Temporizador de ronda
# ---------------------------------------------------------------------------

async def temporizador_ronda():
    """
    CORRUTINA AUTÓNOMA 1 — requerida por el enunciado.

    Corre continuamente mientras el juego está en estado JUGANDO.
    Cada segundo reduce el tiempo_restante del GameState llamando
    a update() con ACCION_TICK_TIMER.

    Usa await asyncio.sleep(1) para no bloquear el Event Loop:
    durante ese segundo el servidor sigue procesando respuestas
    de los otros jugadores sin congelarse.

    El cambio es VISIBLE en las pantallas de todos los jugadores
    porque notificamos a ReactPy con el callback.
    """
    print("[CORRUTINA 1] Temporizador iniciado")
    while True:
        await asyncio.sleep(1)   # cede el control al Event Loop

        estado = get_estado()
        if estado.estado != ESTADO_JUGANDO:
            continue

        # Tick: reduce el tiempo en 1 segundo (función pura)
        aplicar_accion({"tipo": ACCION_TICK_TIMER})
        print(f"[TIMER] Tiempo restante: {get_estado().tiempo_restante}s")


# ---------------------------------------------------------------------------
# CORRUTINA 2 — Cierre automático de ronda por tiempo agotado
# ---------------------------------------------------------------------------

async def cierre_automatico():
    """
    CORRUTINA AUTÓNOMA 2 — requerida por el enunciado.

    Monitorea si el tiempo_restante llega a 0.
    Si se acaba el tiempo, cierra la ronda automáticamente
    aunque haya jugadores que no hayan respondido.

    Luego espera 3 segundos (mostrando resultado) y avanza
    a la siguiente pregunta o termina la partida.

    Este es el evento autónomo con IMPACTO LÓGICO que exige
    el enunciado: altera el flujo del juego sin intervención humana.
    """
    print("[CORRUTINA 2] Monitor de cierre automático iniciado")
    while True:
        await asyncio.sleep(0.5)  # chequea cada medio segundo

        estado = get_estado()
        if estado.estado != ESTADO_JUGANDO:
            continue

        # ¿Se acabó el tiempo o respondieron todos?
        tiempo_agotado    = estado.tiempo_restante <= 0
        todos_listos      = todos_respondieron(estado)

        if tiempo_agotado or todos_listos:
            print(f"[CIERRE] Ronda cerrada — tiempo: {tiempo_agotado}, todos: {todos_listos}")

            # Cerrar ronda → mostrar resultado
            aplicar_accion({"tipo": ACCION_FIN_RONDA})

            # Esperar 3 segundos mostrando la respuesta correcta
            await asyncio.sleep(3)

            # ¿Es la última pregunta?
            estado_actual = get_estado()
            if estado_actual.pregunta_actual >= TOTAL_PREGUNTAS - 1:
                aplicar_accion({"tipo": ACCION_FIN_PARTIDA})
                print("[CIERRE] Partida terminada")
            else:
                aplicar_accion({"tipo": ACCION_SIGUIENTE})
                print(f"[CIERRE] Avanzando a pregunta {get_estado().pregunta_actual + 1}")


# ---------------------------------------------------------------------------
# CORRUTINA 3 — Penalización por inactividad
# ---------------------------------------------------------------------------

async def penalizacion_inactivos():
    """
    CORRUTINA AUTÓNOMA 3 — requerida por el enunciado.

    Cada 5 segundos revisa si hay jugadores que llevan más de
    la mitad del tiempo sin responder. Si es así, les resta
    puntos como penalización por inactividad.

    Esto asegura que no conviene esperar al final para responder
    — la estrategia es responder rápido para evitar la penalización.

    Genera cambios EFECTIVOS y VISIBLES sobre el GameState.
    """
    print("[CORRUTINA 3] Monitor de penalización iniciado")
    while True:
        await asyncio.sleep(5)   # chequea cada 5 segundos

        estado = get_estado()
        if estado.estado != ESTADO_JUGANDO:
            continue

        # Si queda menos de la mitad del tiempo y hay inactivos
        mitad_tiempo = TIEMPO_POR_PREGUNTA / 2
        if estado.tiempo_restante < mitad_tiempo:
            inactivos = [j for j in estado.jugadores if not j.respondio and j.conectado]
            for jugador in inactivos:
                # Restar 5 puntos por inactividad (mínimo 0)
                nuevos_puntos = max(0, jugador.puntos - 5)
                aplicar_accion({
                    "tipo": ACCION_PENALIZAR,
                    "nombre": jugador.nombre,
                    "puntos": nuevos_puntos,
                })
                print(f"[PENALIZACIÓN] {jugador.nombre} penalizado — {nuevos_puntos} pts")


# ---------------------------------------------------------------------------
# Lanzador de todas las corrutinas
# ---------------------------------------------------------------------------

async def iniciar_corrutinas():
    """
    Lanza las 3 corrutinas en paralelo usando asyncio.gather().
    Se llama una vez al arrancar el servidor de ReactPy.

    asyncio.gather() ejecuta las 3 corrutinas de forma CONCURRENTE
    en el mismo hilo del Event Loop — sin bloqueos entre ellas.
    """
    print("[SISTEMA] Lanzando corrutinas autónomas...")
    await asyncio.gather(
        temporizador_ronda(),
        cierre_automatico(),
        penalizacion_inactivos(),
    )
