"""
ui.py — Interfaz ReactPy (Persona 3)
Proyecto: Trivia Multijugador

¿De qué trata este archivo?
------------------------------
Construye la interfaz web del juego usando ReactPy.
Cada componente es una FUNCIÓN PURA que recibe el GameState
y retorna el árbol visual — nunca muta el estado directamente.

Pantallas:
  - Lobby      → sala de espera con lista de jugadores
  - Jugando    → pregunta actual con opciones y timer
  - Resultado  → muestra la respuesta correcta y puntos
  - Fin        → ranking final de la partida

Flujo:
  GameState → componentes ReactPy → HTML en navegador
  Clic usuario → aplicar_accion() → nuevo GameState → re-render
"""

from reactpy import component, html, hooks
import asyncio

from state import (
    GameState,
    ESTADO_LOBBY, ESTADO_JUGANDO, ESTADO_RESULTADO, ESTADO_FIN,
    ACCION_UNIRSE, ACCION_INICIAR, ACCION_RESPONDER,
    ranking, ganador, TIEMPO_POR_PREGUNTA,
)
from corrutinas import aplicar_accion, get_estado, registrar_callback, quitar_callback


# ---------------------------------------------------------------------------
# Estilos CSS en línea
# ---------------------------------------------------------------------------

ESTILO_APP = {
    "fontFamily": "Arial, sans-serif",
    "maxWidth": "700px",
    "margin": "0 auto",
    "padding": "20px",
    "background": "#f0f4f8",
    "minHeight": "100vh",
}
ESTILO_TITULO = {
    "textAlign": "center",
    "color": "#2d3748",
    "fontSize": "2rem",
    "marginBottom": "20px",
}
ESTILO_BOTON = {
    "padding": "12px 24px",
    "fontSize": "1rem",
    "background": "#4299e1",
    "color": "white",
    "border": "none",
    "borderRadius": "8px",
    "cursor": "pointer",
    "margin": "8px",
}
ESTILO_BOTON_OPCION = {
    "display": "block",
    "width": "100%",
    "padding": "14px",
    "fontSize": "1rem",
    "background": "white",
    "border": "2px solid #e2e8f0",
    "borderRadius": "8px",
    "cursor": "pointer",
    "marginBottom": "10px",
    "textAlign": "left",
    "transition": "all 0.2s",
}
ESTILO_CARD = {
    "background": "white",
    "borderRadius": "12px",
    "padding": "24px",
    "marginBottom": "16px",
    "boxShadow": "0 2px 8px rgba(0,0,0,0.1)",
}
ESTILO_TIMER = {
    "fontSize": "2rem",
    "fontWeight": "bold",
    "textAlign": "center",
    "color": "#e53e3e",
    "margin": "10px 0",
}
ESTILO_PUNTOS = {
    "fontSize": "1.2rem",
    "fontWeight": "bold",
    "color": "#38a169",
}


# ---------------------------------------------------------------------------
# Componente principal — raíz de la aplicación
# ---------------------------------------------------------------------------

@component
def App():
    """
    Componente raíz de ReactPy.
    Mantiene el estado local (nombre del jugador) y
    decide qué pantalla mostrar según el GameState.

    use_state() es el hook de ReactPy para estado local del cliente.
    use_effect() suscribe esta pestaña para recibir los cambios que
    generan las corrutinas (lanzadas una sola vez en main.py).
    """
    estado, set_estado = hooks.use_state(get_estado())
    nombre, set_nombre = hooks.use_state("")
    input_nombre, set_input = hooks.use_state("")

    # use_effect: suscribe esta pestaña para recibir actualizaciones
    # automáticas del GameState (lo que generan las corrutinas).
    # dependencies=[] asegura que esto corra UNA SOLA VEZ al montar el
    # componente — no en cada cambio de `estado`, porque las corrutinas
    # ya se lanzan una sola vez al arrancar el servidor (ver main.py).
    @hooks.use_effect(dependencies=[])
    def suscribirse():
        """
        Suscribe set_estado() para que esta pestaña se actualice cada vez
        que las corrutinas (o cualquier jugador) cambien el GameState.
        """
        registrar_callback(set_estado)
        set_estado(get_estado())  # sincroniza con el estado más reciente

        def limpiar():
            quitar_callback(set_estado)
        return limpiar

    pantalla = estado.estado

    # Render funcional puro: el árbol visual depende solo del estado
    if pantalla == ESTADO_LOBBY:
        return Lobby(estado=estado,
                     input_nombre=input_nombre,
                     set_input=set_input,
                     nombre=nombre,
                     set_nombre=set_nombre,
                     set_estado=set_estado)

    elif pantalla == ESTADO_JUGANDO:
        return PantallaJuego(estado=estado, nombre=nombre, set_estado=set_estado)

    elif pantalla == ESTADO_RESULTADO:
        return PantallaResultado(estado=estado)

    elif pantalla == ESTADO_FIN:
        return PantallaFin(estado=estado)

    return html.div("Cargando...")


# ---------------------------------------------------------------------------
# PANTALLA 1 — Lobby
# ---------------------------------------------------------------------------

@component
def Lobby(estado, input_nombre, set_input, nombre, set_nombre, set_estado):
    """
    Sala de espera. El jugador escribe su nombre y se une.
    Muestra la lista de jugadores conectados en tiempo real.
    COMPONENTE PURO: mapeo directo del GameState a HTML.
    """
    def unirse(event):
        if not input_nombre.strip():
            return
        accion = {"tipo": ACCION_UNIRSE, "nombre": input_nombre.strip()}
        nuevo_estado = aplicar_accion(accion)
        set_nombre(input_nombre.strip())
        set_estado(nuevo_estado)
        set_input("")

    def iniciar(event):
        nuevo_estado = aplicar_accion({"tipo": ACCION_INICIAR})
        set_estado(nuevo_estado)

    jugadores_lista = html.ul(
        *[html.li({"key": j.nombre,
                   "style": {"padding": "8px", "borderBottom": "1px solid #eee"}},
                  f"🐜 {j.nombre}")
          for j in estado.jugadores]
    )

    return html.div({"style": ESTILO_APP},
        html.h1({"style": ESTILO_TITULO}, "🎯 Trivia Multijugador"),
        html.div({"style": ESTILO_CARD},
            html.h2("Sala de espera"),
            html.p(f"Jugadores conectados: {len(estado.jugadores)}"),
            jugadores_lista,
        ),
        html.div({"style": ESTILO_CARD},
            html.h3("Únete al juego"),
            html.input({
                "type": "text",
                "placeholder": "Tu nombre...",
                "value": input_nombre,
                "onInput": lambda e: set_input(e["target"]["value"]),
                "style": {"padding": "10px", "fontSize": "1rem",
                          "border": "2px solid #e2e8f0", "borderRadius": "8px",
                          "marginRight": "10px"},
            }),
            html.button({"onClick": unirse, "style": ESTILO_BOTON}, "Unirme"),
        ),
        html.div({"style": {"textAlign": "center"}},
            html.button(
                {"onClick": iniciar,
                 "style": {**ESTILO_BOTON, "background": "#38a169",
                           "fontSize": "1.2rem", "padding": "14px 32px"},
                 "disabled": len(estado.jugadores) == 0},
                "🚀 Iniciar Partida"
            ),
        ) if nombre else html.div(),
    )


# ---------------------------------------------------------------------------
# PANTALLA 2 — Pregunta en curso
# ---------------------------------------------------------------------------

@component
def PantallaJuego(estado, nombre, set_estado):
    """
    Muestra la pregunta actual con el timer y las 4 opciones.
    El timer se actualiza automáticamente gracias a la Corrutina 1.
    COMPONENTE PURO.
    """
    pregunta = estado.preguntas[estado.pregunta_actual]

    # ¿Ya respondió este jugador?
    jugador_actual = next((j for j in estado.jugadores if j.nombre == nombre), None)
    ya_respondio = jugador_actual.respondio if jugador_actual else False

    def responder(idx):
        def handler(event):
            accion = {
                "tipo": ACCION_RESPONDER,
                "nombre": nombre,
                "respuesta": idx,
            }
            nuevo_estado = aplicar_accion(accion)
            set_estado(nuevo_estado)
        return handler

    # Color del timer según urgencia
    color_timer = "#e53e3e" if estado.tiempo_restante <= 5 else "#dd6b20" if estado.tiempo_restante <= 10 else "#2d3748"

    opciones = html.div(
        *[html.button({
            "key": str(i),
            "onClick": responder(i) if not ya_respondio else lambda e: None,
            "style": {
                **ESTILO_BOTON_OPCION,
                "opacity": "0.6" if ya_respondio else "1",
                "background": "#ebf8ff" if ya_respondio else "white",
            },
            "disabled": ya_respondio,
          }, f"{chr(65+i)}. {opcion}")
          for i, opcion in enumerate(pregunta.opciones)]
    )

    return html.div({"style": ESTILO_APP},
        html.h1({"style": ESTILO_TITULO}, "🎯 Trivia"),

        # Barra de progreso
        html.p({"style": {"textAlign": "center", "color": "#718096"}},
               f"Pregunta {estado.pregunta_actual + 1} de {len(estado.preguntas)}"),

        # Timer — se actualiza con cada tick de la Corrutina 1
        html.div({"style": ESTILO_CARD},
            html.div({"style": {**ESTILO_TIMER, "color": color_timer}},
                     f"⏱ {estado.tiempo_restante}s"),
        ),

        # Pregunta
        html.div({"style": ESTILO_CARD},
            html.h2({"style": {"color": "#2d3748"}}, pregunta.texto),
            opciones,
        ),

        # Estado del jugador
        html.div({"style": {**ESTILO_CARD, "textAlign": "center"}},
            html.p("✅ ¡Respuesta registrada! Esperando a los demás..."
                   if ya_respondio else f"Jugando como: {nombre}"),
        ),

        # Ranking parcial
        RankingParcial(estado=estado),
    )


# ---------------------------------------------------------------------------
# PANTALLA 3 — Resultado de la pregunta
# ---------------------------------------------------------------------------

@component
def PantallaResultado(estado):
    """
    Muestra la respuesta correcta y los puntos actuales.
    Se muestra 3 segundos y luego la Corrutina 2 avanza automáticamente.
    COMPONENTE PURO.
    """
    pregunta = estado.preguntas[estado.pregunta_actual]
    correcta = pregunta.opciones[pregunta.correcta]

    filas_jugadores = [
        html.tr({"key": j.nombre},
            html.td({"style": {"padding": "8px"}}, j.nombre),
            html.td({"style": {"padding": "8px", "textAlign": "center"}},
                    "✅" if j.respuesta == pregunta.correcta else "❌"),
            html.td({"style": {"padding": "8px", "textAlign": "right",
                               "fontWeight": "bold", "color": "#38a169"}},
                    f"{j.puntos} pts"),
        )
        for j in sorted(estado.jugadores, key=lambda j: j.puntos, reverse=True)
    ]

    return html.div({"style": ESTILO_APP},
        html.h1({"style": ESTILO_TITULO}, "📊 Resultado"),
        html.div({"style": {**ESTILO_CARD, "textAlign": "center",
                            "background": "#f0fff4", "border": "2px solid #38a169"}},
            html.h2({"style": {"color": "#276749"}}, "Respuesta correcta:"),
            html.p({"style": {"fontSize": "1.5rem", "fontWeight": "bold",
                              "color": "#22543d"}}, f"✅ {correcta}"),
        ),
        html.div({"style": ESTILO_CARD},
            html.h3("Puntuaciones"),
            html.table({"style": {"width": "100%", "borderCollapse": "collapse"}},
                html.thead(html.tr(
                    html.th({"style": {"textAlign": "left", "padding": "8px",
                                       "borderBottom": "2px solid #e2e8f0"}}, "Jugador"),
                    html.th({"style": {"padding": "8px",
                                       "borderBottom": "2px solid #e2e8f0"}}, "Resultado"),
                    html.th({"style": {"textAlign": "right", "padding": "8px",
                                       "borderBottom": "2px solid #e2e8f0"}}, "Puntos"),
                )),
                html.tbody(*filas_jugadores),
            ),
        ),
        html.p({"style": {"textAlign": "center", "color": "#718096"}},
               "Siguiente pregunta en 3 segundos..."),
    )


# ---------------------------------------------------------------------------
# PANTALLA 4 — Fin de partida
# ---------------------------------------------------------------------------

@component
def PantallaFin(estado):
    """
    Ranking final de la partida.
    El ganador se destaca con emoji de trofeo.
    COMPONENTE PURO.
    """
    ganador_juego = ganador(estado)
    jugadores_ordenados = ranking(estado)

    filas = [
        html.tr({"key": j.nombre,
                 "style": {"background": "#fffbeb" if j == jugadores_ordenados[0] else "white"}},
            html.td({"style": {"padding": "12px", "textAlign": "center", "fontSize": "1.5rem"}},
                    "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else f"{i+1}"),
            html.td({"style": {"padding": "12px", "fontWeight": "bold"}}, j.nombre),
            html.td({"style": {"padding": "12px", "textAlign": "right",
                               "fontSize": "1.3rem", "color": "#d69e2e",
                               "fontWeight": "bold"}}, f"{j.puntos} pts"),
        )
        for i, j in enumerate(jugadores_ordenados)
    ]

    return html.div({"style": ESTILO_APP},
        html.h1({"style": ESTILO_TITULO}, "🏆 Partida Terminada"),

        html.div({"style": {**ESTILO_CARD, "textAlign": "center",
                            "background": "#fffbeb", "border": "2px solid #d69e2e"}},
            html.h2({"style": {"color": "#744210"}}, "¡Ganador!"),
            html.p({"style": {"fontSize": "2rem", "fontWeight": "bold",
                              "color": "#744210"}},
                   f"🏆 {ganador_juego.nombre}" if ganador_juego else "Sin ganador"),
            html.p({"style": {"fontSize": "1.3rem", "color": "#975a16"}},
                   f"{ganador_juego.puntos} puntos" if ganador_juego else ""),
        ),

        html.div({"style": ESTILO_CARD},
            html.h3("Ranking final"),
            html.table({"style": {"width": "100%", "borderCollapse": "collapse"}},
                html.thead(html.tr(
                    html.th({"style": {"padding": "10px"}}, "Pos"),
                    html.th({"style": {"padding": "10px", "textAlign": "left"}}, "Jugador"),
                    html.th({"style": {"padding": "10px", "textAlign": "right"}}, "Puntos"),
                )),
                html.tbody(*filas),
            ),
        ),
    )


# ---------------------------------------------------------------------------
# Componente auxiliar — ranking parcial durante el juego
# ---------------------------------------------------------------------------

@component
def RankingParcial(estado):
    """Mini tabla de puntuaciones mientras se juega."""
    jugadores_ord = ranking(estado)
    filas = [
        html.li({"key": j.nombre,
                 "style": {"padding": "6px 0", "display": "flex",
                           "justifyContent": "space-between"}},
                html.span(j.nombre),
                html.span({"style": ESTILO_PUNTOS}, f"{j.puntos} pts"))
        for j in jugadores_ord
    ]
    return html.div({"style": ESTILO_CARD},
        html.h3({"style": {"marginBottom": "8px"}}, "Puntuaciones"),
        html.ul({"style": {"listStyle": "none", "padding": "0"}}, *filas),
    )
