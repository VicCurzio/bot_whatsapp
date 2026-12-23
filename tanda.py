"""
Lo que se decide antes de mandar: a quien, con que tiempos y con que mensaje.

Esta separado de la ventana para poder probarlo: elegir mal la pestana o aceptar
un tiempo imposible no falla con un error, le manda el mensaje a gente que no
era o sin pausa entre uno y otro.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from contactos import Hoja
from envios_log import ENVIADO
from numeros import clave_de_numero, esta_marcado_para_saltear, normalizar_numero

# Entre parentesis para que no choque con una pestana que se llame "Todas".
TODAS_LAS_PESTANAS = "(Todas)"

MENSAJE_EJEMPLO = "Hola, ¿cómo estás?\nEscribí acá tu mensaje personalizado."

# pywhatkit gasta 4 segundos fijos antes de esta espera: con menos, falla
# despues de haber abierto el chat.
ESPERA_CARGA_MINIMA = 5


@dataclass(frozen=True)
class Contacto:
    """Una fila de la planilla. Si `motivo` no esta vacio, no se le manda."""

    pestana: str
    fila: int
    nombre: str
    original: Any
    numero: str | None
    motivo: str = ""


@dataclass(frozen=True)
class Tiempos:
    inicio: int
    carga: int
    pausa_min: int
    pausa_max: int


def _marcados_para_saltear(hojas: dict[str, Hoja], columna: str) -> set[str]:
    """Numeros con la marca 'mandar' en cualquier pestana, este elegida o no."""
    originales = [f[columna] for h in hojas.values() if h.tiene(columna) for f in h.filas]
    numeros = [normalizar_numero(o) for o in originales if esta_marcado_para_saltear(o)]
    return {clave_de_numero(n) for n in numeros if n}


def armar_lista(
    hojas: dict[str, Hoja], columna: str, pestana: str = TODAS_LAS_PESTANAS
) -> list[Contacto]:
    """Todas las filas de la pestana elegida, tambien las que no se van a mandar.

    Un numero repetido se manda una sola vez, la primera que aparece.
    Si en alguna fila esta marcado con 'mandar', no se le manda por ninguna.
    """
    lista: list[Contacto] = []
    vistos: dict[str, str] = {}
    marcados = _marcados_para_saltear(hojas, columna)
    for titulo, hoja in hojas.items():
        if pestana not in (TODAS_LAS_PESTANAS, titulo) or not hoja.tiene(columna):
            continue

        columna_nombre = hoja.primera_columna_distinta_de(columna)
        for fila, valores in hoja.numeradas():
            original = valores[columna]
            nombre = valores[columna_nombre] if columna_nombre else None
            numero = normalizar_numero(original)
            motivo = ""
            if esta_marcado_para_saltear(original):
                motivo = "marcado como 'mandar'"
            elif original is None:
                motivo = "sin telefono"
            elif not numero:
                motivo = "numero invalido"
            elif clave_de_numero(numero) in marcados:
                motivo = "marcado como 'mandar' en otra fila"
            elif (clave := clave_de_numero(numero)) in vistos:
                motivo = f"repetido ({vistos[clave]})"
            else:
                vistos[clave] = f"{titulo}, fila {fila}"
            lista.append(
                Contacto(
                    pestana=titulo,
                    fila=fila,
                    nombre="" if nombre is None else str(nombre),
                    original=original,
                    numero=None if motivo else numero,
                    motivo=motivo,
                )
            )
    return lista


def contar_previos(lista: list[Contacto], estados: dict[str, str]) -> tuple[int, int]:
    """Cuantos de la lista ya lo recibieron, y cuantos quedaron en duda."""
    previos = [estados.get(clave_de_numero(c.numero)) for c in lista if c.numero]
    enviados = previos.count(ENVIADO)
    return enviados, len(previos) - previos.count(None) - enviados


def saltear_previos(
    lista: list[Contacto], estados: dict[str, str], reintentar_dudosos: bool
) -> list[Contacto]:
    """La misma lista, sin los que ya lo recibieron.

    Dudoso es el que fallo o quedo cortado a la mitad: puede haberle llegado.
    """
    resultado = []
    for c in lista:
        previo = estados.get(clave_de_numero(c.numero)) if c.numero else None
        if previo == ENVIADO:
            c = replace(c, numero=None, motivo="ya enviado antes")
        elif previo and not reintentar_dudosos:
            c = replace(c, numero=None, motivo="sin confirmar en la tanda anterior")
        resultado.append(c)
    return resultado


def leer_tiempos(inicio: str, carga: str, pausa_min: str, pausa_max: str) -> Tiempos:
    """Convierte lo escrito en la ventana. ValueError con un texto para mostrar."""
    try:
        tiempos = Tiempos(int(inicio), int(carga), int(pausa_min), int(pausa_max))
    except ValueError:
        raise ValueError("Los tiempos tienen que ser números enteros, en segundos.") from None

    if tiempos.inicio < 0 or tiempos.pausa_min < 0:
        raise ValueError("Los tiempos no pueden ser negativos.")
    if tiempos.carga < ESPERA_CARGA_MINIMA:
        raise ValueError(f"La espera de carga tiene que ser de {ESPERA_CARGA_MINIMA} segundos o más.")
    if tiempos.pausa_min > tiempos.pausa_max:
        raise ValueError("El delay mínimo no puede ser mayor que el máximo.")
    return tiempos


def validar_mensaje(mensaje: str) -> None:
    """ValueError si el mensaje esta vacio o le queda algo del de ejemplo."""
    if not mensaje.strip():
        raise ValueError("El mensaje está vacío.")
    # La segunda linea es la instruccion: agregarle algo al lado no la hace un mensaje.
    if MENSAJE_EJEMPLO.splitlines()[1].rstrip(".") in mensaje:
        raise ValueError("Todavía está el texto de ejemplo. Borralo y escribí el tuyo.")
