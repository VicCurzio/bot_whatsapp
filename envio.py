"""
El unico lugar que toca pywhatkit.

Se importa recien al mandar y no al abrir el programa: pywhatkit se fija si hay
internet al importarse y, si no hay, tira un error que impedia abrir la ventana.

Ojo con lo que significa que `mandar` termine bien: pywhatkit abre el chat y
aprieta Enter, pero no se entera de si el mensaje salio. Con la sesion cerrada o
un numero sin WhatsApp tampoco falla.
"""

from __future__ import annotations

import contextlib
from pathlib import Path

# pywhatkit deja un PyWhatKit_DB.txt con numeros y mensajes en la carpeta actual.
# Se manda a la carpeta del usuario: no termina en el repo, y siempre se puede
# escribir (si no se puede, falla despues de haber mandado el mensaje).
CARPETA_DE_TRABAJO = Path.home() / ".bot_whatsapp"


class NoSePuedeEnviar(Exception):
    """No se puede arrancar la tanda. El texto es para mostrarlo tal cual."""


def preparar():
    """Carga pywhatkit, o explica por que no se puede."""
    try:
        import pywhatkit
    except Exception as error:
        if type(error).__name__ == "InternetException":
            raise NoSePuedeEnviar(
                "No hay conexión a internet. Revisala y volvé a intentar."
            ) from error
        raise NoSePuedeEnviar(f"No se pudo preparar el envío: {error}") from error
    return pywhatkit


def mandar(numero: str, mensaje: str, espera_carga: int) -> None:
    pywhatkit = preparar()
    CARPETA_DE_TRABAJO.mkdir(parents=True, exist_ok=True)
    with contextlib.chdir(CARPETA_DE_TRABAJO):
        pywhatkit.sendwhatmsg_instantly(
            numero, mensaje, wait_time=espera_carga, tab_close=True
        )
