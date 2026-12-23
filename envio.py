"""
El envio: el ciclo de la tanda, y el unico lugar que toca pywhatkit.

La ventana y la consola usan el mismo ciclo, para que un arreglo valga en las dos.

Se importa recien al mandar y no al abrir el programa: pywhatkit se fija si hay
internet al importarse y, si no hay, tira un error que impedia abrir la ventana.

Ojo con lo que significa que `mandar` termine bien: pywhatkit abre el chat y
aprieta Enter, pero no se entera de si el mensaje salio. Con la sesion cerrada o
un numero sin WhatsApp tampoco falla.
"""

from __future__ import annotations

import contextlib
import random
import time
from collections.abc import Callable
from pathlib import Path

from envios_log import RegistroDeTanda
from tanda import Contacto, Tiempos

# pywhatkit deja un PyWhatKit_DB.txt con numeros y mensajes en la carpeta actual.
# Se manda a la carpeta del usuario: no termina en el repo, y siempre se puede
# escribir (si no se puede, falla despues de haber mandado el mensaje).
CARPETA_DE_TRABAJO = Path.home() / ".bot_whatsapp"


# Tantos fallos seguidos no son numeros malos: se cayo internet o el navegador.
# Seguir solo quemaria el resto de la lista.
FALLOS_SEGUIDOS_MAXIMOS = 5

COMPLETA = "completa"
DETENIDA = "detenida"
FRENADA = "frenada"


class NoSePuedeEnviar(Exception):
    """No se puede arrancar la tanda. El texto es para mostrarlo tal cual."""


class DetenidoAntesDeMandar(Exception):
    """Se toco Detener antes del Enter: seguro que el mensaje no salio."""


class _RelojInterrumpible:
    """Reemplaza a `time` dentro de pywhatkit, para poder cortar sus esperas.

    pywhatkit duerme la espera de carga de una sola vez, asi que Detener no hacia
    nada hasta que el mensaje salia. En la version fijada en pyproject.toml, todas
    las esperas que pasan por aca son anteriores al Enter.
    """

    localtime = staticmethod(time.localtime)

    def __init__(self, detenida: Callable[[], bool]) -> None:
        self._detenida = detenida

    def sleep(self, segundos: float) -> None:
        fin = time.monotonic() + segundos
        while (falta := fin - time.monotonic()) > 0:
            if self._detenida():
                raise DetenidoAntesDeMandar
            time.sleep(min(falta, 0.2))
        if self._detenida():
            raise DetenidoAntesDeMandar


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


def mandar(
    numero: str,
    mensaje: str,
    espera_carga: int,
    detenida: Callable[[], bool] = lambda: False,
) -> None:
    pywhatkit = preparar()
    pywhatkit.whats.time = _RelojInterrumpible(detenida)
    CARPETA_DE_TRABAJO.mkdir(parents=True, exist_ok=True)
    with contextlib.chdir(CARPETA_DE_TRABAJO):
        pywhatkit.sendwhatmsg_instantly(
            numero, mensaje, wait_time=espera_carga, tab_close=True
        )


def enviar_tanda(
    lista: list[Contacto],
    mensaje: str,
    tiempos: Tiempos,
    registro: RegistroDeTanda,
    esperar: Callable[[int], object],
    avisar: Callable[[str, int, int], object],
    detenida: Callable[[], bool] = lambda: False,
) -> str:
    """Manda la lista de a uno. Devuelve COMPLETA, DETENIDA o FRENADA.

    `avisar` recibe un texto, cuantos se procesaron y el total.
    """
    total = sum(1 for c in lista if c.numero)
    procesados = 0
    fallos_seguidos = 0

    for c in lista:
        if detenida():
            return DETENIDA

        if not c.numero:
            registro.salteado(c.original, c.motivo, c.pestana, c.fila)
            continue

        registro.iniciado(c.numero, c.pestana, c.fila)
        try:
            mandar(c.numero, mensaje, tiempos.carga, detenida)
        except DetenidoAntesDeMandar:
            registro.no_enviado(c.numero, c.pestana, c.fila)
            avisar(
                f"Detenido antes de mandarle a {c.numero}. Cerrá esa pestaña de WhatsApp.",
                procesados, total,
            )
            return DETENIDA
        except Exception as error:
            registro.fallido(c.numero, error, c.pestana, c.fila)
            fallos_seguidos += 1
            texto = f"Error con {c.numero}: {error}"
        else:
            fallos_seguidos = 0
            if detenida():
                # El clic en Detener le saca el foco al navegador, y el Enter pudo
                # caer en la ventana del bot. Queda `iniciado`: al retomar se pregunta.
                texto = f"Sin confirmar: {c.numero}. Fijate en el chat si salió."
            else:
                registro.enviado(c.numero, c.pestana, c.fila)
                texto = f"Enviado a {c.numero}"

        procesados += 1
        avisar(f"[{procesados}/{total}] {texto}", procesados, total)

        if fallos_seguidos >= FALLOS_SEGUIDOS_MAXIMOS:
            return FRENADA

        # Tambien despues de un error: reintentar enseguida no ayuda.
        if procesados < total and not detenida():
            espera = random.randint(tiempos.pausa_min, tiempos.pausa_max)
            avisar(f"Esperando {espera}s...", procesados, total)
            esperar(espera)

    return COMPLETA
