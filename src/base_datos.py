"""
base_datos.py — Persistencia Asíncrona (Persona 4)
Proyecto: Trivia Multijugador

¿De qué trata este archivo?
------------------------------
Maneja toda la persistencia del juego usando SQLite con
operaciones 100% asíncronas mediante aiosqlite.

¿Por qué asíncrono?
  Si usáramos sqlite3 normal, cada lectura/escritura bloquearía
  el Event Loop de asyncio durante ese tiempo — congelando la UI
  de todos los jugadores mientras se guarda en disco.
  Con aiosqlite, la operación de BD usa await y el Event Loop
  sigue libre para procesar respuestas de otros jugadores.

Tablas:
  partidas    → registro de cada partida completada
  jugadores_partida → puntajes por jugador por partida
  eventos     → auditoría de cada respuesta dada
  ranking_global → tabla acumulada de todos los jugadores

Funciones:
  init_db()              → crea las tablas si no existen
  guardar_partida()      → registra el resultado de una partida
  guardar_evento()       → registra una acción importante
  obtener_ranking()      → consulta el ranking global
"""

import asyncio
import aiosqlite
import time
from datetime import datetime
from typing import List, Tuple
from state import GameState, ranking, ganador


# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------

DB_PATH = "trivia.db"   # archivo SQLite local


# ---------------------------------------------------------------------------
# Inicialización de la base de datos
# ---------------------------------------------------------------------------

async def init_db():
    """
    Crea las tablas de la BD si no existen.
    FUNCIÓN ASÍNCRONA — no bloquea el Event Loop.
    Se llama una vez al arrancar el servidor.
    """
    async with aiosqlite.connect(DB_PATH) as db:

        # Tabla de partidas
        await db.execute("""
            CREATE TABLE IF NOT EXISTS partidas (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha       TEXT    NOT NULL,
                duracion_s  REAL    NOT NULL,
                ganador     TEXT,
                n_jugadores INTEGER NOT NULL,
                n_preguntas INTEGER NOT NULL
            )
        """)

        # Tabla de resultados por jugador por partida
        await db.execute("""
            CREATE TABLE IF NOT EXISTS jugadores_partida (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                partida_id  INTEGER NOT NULL,
                nombre      TEXT    NOT NULL,
                puntos      INTEGER NOT NULL,
                posicion    INTEGER NOT NULL,
                FOREIGN KEY (partida_id) REFERENCES partidas(id)
            )
        """)

        # Tabla de auditoría de eventos
        await db.execute("""
            CREATE TABLE IF NOT EXISTS eventos (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                partida_id  INTEGER,
                timestamp   TEXT    NOT NULL,
                tipo        TEXT    NOT NULL,
                jugador     TEXT,
                detalle     TEXT
            )
        """)

        # Tabla de ranking global acumulado
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ranking_global (
                nombre          TEXT    PRIMARY KEY,
                partidas_jugadas INTEGER DEFAULT 0,
                partidas_ganadas INTEGER DEFAULT 0,
                puntos_total    INTEGER DEFAULT 0,
                mejor_puntaje   INTEGER DEFAULT 0
            )
        """)

        await db.commit()
        print("[BD] Tablas creadas/verificadas correctamente")


# ---------------------------------------------------------------------------
# Guardar resultado de una partida
# ---------------------------------------------------------------------------

async def guardar_partida(estado: GameState, duracion_s: float) -> int:
    """
    Registra el resultado completo de una partida en la BD.
    FUNCIÓN ASÍNCRONA — no bloquea el Event Loop.

    Guarda:
    - Datos generales de la partida
    - Puntaje de cada jugador con su posición
    - Actualiza el ranking global acumulado

    Retorna el ID de la partida guardada.
    """
    ganador_partida = ganador(estado)
    jugadores_ord   = ranking(estado)
    fecha           = datetime.now().isoformat()

    async with aiosqlite.connect(DB_PATH) as db:

        # 1. Insertar la partida
        cursor = await db.execute("""
            INSERT INTO partidas (fecha, duracion_s, ganador, n_jugadores, n_preguntas)
            VALUES (?, ?, ?, ?, ?)
        """, (
            fecha,
            duracion_s,
            ganador_partida.nombre if ganador_partida else None,
            len(estado.jugadores),
            len(estado.preguntas),
        ))
        partida_id = cursor.lastrowid

        # 2. Insertar resultado de cada jugador
        for posicion, jugador in enumerate(jugadores_ord, start=1):
            await db.execute("""
                INSERT INTO jugadores_partida (partida_id, nombre, puntos, posicion)
                VALUES (?, ?, ?, ?)
            """, (partida_id, jugador.nombre, jugador.puntos, posicion))

            # 3. Actualizar ranking global (INSERT OR REPLACE acumulativo)
            es_ganador = 1 if ganador_partida and jugador.nombre == ganador_partida.nombre else 0
            await db.execute("""
                INSERT INTO ranking_global (nombre, partidas_jugadas, partidas_ganadas, puntos_total, mejor_puntaje)
                VALUES (?, 1, ?, ?, ?)
                ON CONFLICT(nombre) DO UPDATE SET
                    partidas_jugadas = partidas_jugadas + 1,
                    partidas_ganadas = partidas_ganadas + ?,
                    puntos_total     = puntos_total + ?,
                    mejor_puntaje    = MAX(mejor_puntaje, ?)
            """, (
                jugador.nombre, es_ganador, jugador.puntos, jugador.puntos,
                es_ganador, jugador.puntos, jugador.puntos,
            ))

        await db.commit()
        print(f"[BD] Partida {partida_id} guardada — ganador: {ganador_partida.nombre if ganador_partida else 'N/A'}")
        return partida_id


# ---------------------------------------------------------------------------
# Registrar evento de auditoría
# ---------------------------------------------------------------------------

async def guardar_evento(
    tipo: str,
    jugador: str = None,
    detalle: str = None,
    partida_id: int = None,
):
    """
    Registra un evento importante en la tabla de auditoría.
    FUNCIÓN ASÍNCRONA — no bloquea el Event Loop.

    Ejemplos de eventos:
      - "respuesta"       → jugador respondió (hora exacta)
      - "tiempo_agotado"  → la corrutina cerró la ronda
      - "penalizacion"    → corrutina penalizó a un inactivo
      - "inicio_partida"  → partida comenzó
    """
    timestamp = datetime.now().isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO eventos (partida_id, timestamp, tipo, jugador, detalle)
            VALUES (?, ?, ?, ?, ?)
        """, (partida_id, timestamp, tipo, jugador, detalle))
        await db.commit()


# ---------------------------------------------------------------------------
# Consultar el ranking global
# ---------------------------------------------------------------------------

async def obtener_ranking_global(limite: int = 10) -> List[dict]:
    """
    Retorna el top N jugadores del ranking global acumulado.
    FUNCIÓN ASÍNCRONA — no bloquea el Event Loop.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("""
            SELECT nombre, partidas_jugadas, partidas_ganadas,
                   puntos_total, mejor_puntaje
            FROM ranking_global
            ORDER BY puntos_total DESC
            LIMIT ?
        """, (limite,))
        filas = await cursor.fetchall()
        return [dict(f) for f in filas]


# ---------------------------------------------------------------------------
# Corrutina de persistencia automática (origina desde el sistema)
# ---------------------------------------------------------------------------

async def monitor_persistencia(get_estado_fn, intervalo: int = 30):
    """
    Corrutina que guarda automáticamente el estado de la partida
    cada N segundos — sin esperar acción del usuario.

    Esto cumple el requisito: "La persistencia deberá originarse
    a partir de eventos del sistema y no únicamente por acciones
    manuales de los usuarios."
    """
    print("[BD] Monitor de persistencia iniciado")
    ultimo_frame = 0

    while True:
        await asyncio.sleep(intervalo)

        estado = get_estado_fn()
        if estado.frame != ultimo_frame and len(estado.jugadores) > 0:
            await guardar_evento(
                tipo="checkpoint_automatico",
                detalle=f"frame={estado.frame} estado={estado.estado}",
            )
            ultimo_frame = estado.frame
            print(f"[BD] Checkpoint guardado — frame {estado.frame}")


# ---------------------------------------------------------------------------
# Test básico de la BD
# ---------------------------------------------------------------------------

async def _test():
    """Prueba básica de todas las funciones de BD."""
    await init_db()
    print("✅ init_db OK")

    partida_id = await guardar_evento("test", "sistema", "prueba")
    print("✅ guardar_evento OK")

    ranking = await obtener_ranking_global()
    print(f"✅ obtener_ranking_global OK — {len(ranking)} entradas")


if __name__ == "__main__":
    asyncio.run(_test())
