"""
Registro de envios, un archivo por tanda. De aca sale tambien como retomarla.

El problema que resuelve: el bot manda mensajes de a uno, despacio, durante
horas. Si se corta a mitad -- se cierra WhatsApp Web, se corta internet, se
apaga la maquina -- no queda ninguna forma de saber a quien le llego y a quien
no. La consola se pierde al cerrar la ventana, y volver a mandarle a todos es
peor que no mandar.

Cada corrida abre un archivo CSV propio, identificado por la fecha y hora de
arranque. Cada linea se escribe y se baja a disco en el momento, no al final:
si el proceso muere, lo ya escrito sigue estando.

Cada contacto deja dos filas: `iniciado` antes de mandar y el resultado despues.
Si la maquina se apaga en el medio queda solo la primera, y al retomar se sabe
que ese es dudoso: puede haberle llegado o no.

Un "envio" es un mensaje para una lista, aunque haya hecho falta mas de una
tanda para completarlo. La tanda que retoma a otra hereda su `id_envio`; mandar
de nuevo a todos abre uno nuevo.

Uso:

    registro = RegistroDeTanda(origen="contactos.xlsx", mensaje="Hola")
    registro.iniciado("+5492211234567", pestana="Hoja1", fila=3)
    registro.enviado("+5492211234567", pestana="Hoja1", fila=3)
    registro.fallido("+5492217654321", "no existe el chat", pestana="Hoja1", fila=4)
    print(registro.resumen())
"""

from __future__ import annotations

import csv
import hashlib
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from numeros import clave_de_numero

# Al lado del estado de version (~/.bot_whatsapp), no en la carpeta del
# programa: sobrevive a reinstalar o mover el bot.
CARPETA_REGISTROS = Path.home() / ".bot_whatsapp" / "envios"

COLUMNAS = [
    "id_tanda", "fecha_hora", "origen", "pestana", "fila", "numero", "estado", "detalle",
    "id_envio", "id_mensaje",
]

# Estados posibles de un contacto dentro de una tanda.
INICIADO = "iniciado"
ENVIADO = "enviado"
FALLIDO = "fallido"
# Se detuvo antes del Enter: sigue pendiente, sin ninguna duda.
NO_ENVIADO = "no enviado"
SALTEADO = "salteado"


def _ahora() -> str:
    """Fecha y hora con la diferencia horaria incluida (ISO 8601).

    Con la zona escrita, el dato sigue siendo interpretable si el archivo se
    lee desde otra maquina o despues de un cambio de horario.
    """
    return datetime.now().astimezone().isoformat(timespec="seconds")


def id_de_mensaje(mensaje: str) -> str:
    """Huella del texto, para reconocerlo sin guardarlo. Ignora espacios de mas."""
    return hashlib.sha256(" ".join(mensaje.split()).encode("utf-8")).hexdigest()[:16]


@dataclass
class Historial:
    """Que paso con cada numero en el ultimo envio de un mensaje."""

    id_envio: str = ""
    fecha: str = ""
    # clave_de_numero -> ENVIADO, FALLIDO o INICIADO
    estados: dict[str, str] = field(default_factory=dict)
    # Registros que no se pudieron leer: lo que digan no se tuvo en cuenta.
    ilegibles: list[str] = field(default_factory=list)


def leer_historial(mensaje: str, carpeta: Path | None = None) -> Historial:
    """Busca en los registros guardados a quien ya se le mando este mensaje."""
    buscado = id_de_mensaje(mensaje)
    historial = Historial()

    for ruta in sorted((carpeta or CARPETA_REGISTROS).glob("*.csv"), key=lambda r: r.stem):
        try:
            with ruta.open(encoding="utf-8-sig", newline="") as archivo:
                lector = csv.DictReader(archivo)
                filas = list(lector)
                titulos = lector.fieldnames or []
        except (OSError, UnicodeDecodeError, csv.Error):
            historial.ilegibles.append(ruta.name)
            continue

        # Excel en castellano lo guarda con punto y coma: queda un solo titulo.
        if titulos and "numero" not in titulos:
            historial.ilegibles.append(ruta.name)
            continue

        for fila in filas:
            # Las versiones hasta la 1.1.0 no anotaban el mensaje: no coinciden.
            if fila.get("id_mensaje") != buscado:
                continue
            if fila["id_envio"] != historial.id_envio:
                historial.id_envio = fila["id_envio"]
                historial.estados = {}
            estado = fila["estado"]
            if estado not in (INICIADO, ENVIADO, FALLIDO, NO_ENVIADO):
                continue
            historial.fecha = fila["fecha_hora"]
            clave = clave_de_numero(fila["numero"])
            if estado == NO_ENVIADO:
                historial.estados.pop(clave, None)
                continue
            if historial.estados.get(clave) != ENVIADO:
                historial.estados[clave] = estado

    return historial


class RegistroDeTanda:
    """Una tanda de envios y su archivo CSV."""

    def __init__(
        self,
        origen: str = "",
        carpeta: Path | None = None,
        mensaje: str = "",
        id_envio: str = "",
    ) -> None:
        self.id_tanda = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.id_envio = id_envio
        self.id_mensaje = id_de_mensaje(mensaje)
        self.origen = Path(origen).name if origen else ""
        self.enviados = 0
        self.fallidos = 0
        self.salteados = 0

        carpeta = carpeta or CARPETA_REGISTROS
        self.ruta: Path | None = None
        self._archivo = None
        self._csv = None

        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            self._archivo = self._crear_archivo(carpeta)
            self._csv = csv.writer(self._archivo)
            self._csv.writerow(COLUMNAS)
            self._archivo.flush()
        except OSError:
            # No poder escribir el registro no puede impedir el envio: se pierde
            # la trazabilidad, pero el trabajo se hace igual.
            self.ruta = None
            self._archivo = None
            self._csv = None

        self.id_envio = self.id_envio or self.id_tanda

    def _crear_archivo(self, carpeta: Path):
        """Nunca pisa un registro: dos tandas pueden arrancar en el mismo segundo."""
        base, intento = self.id_tanda, 1
        while True:
            try:
                self.ruta = carpeta / f"{self.id_tanda}.csv"
                return self.ruta.open("x", encoding="utf-8-sig", newline="")
            except FileExistsError:
                intento += 1
                self.id_tanda = f"{base}-{intento}"

    # -- escritura -----------------------------------------------------------

    def _anotar(self, numero, estado: str, detalle: str = "", pestana: str = "", fila=None) -> None:
        if estado == ENVIADO:
            self.enviados += 1
        elif estado == FALLIDO:
            self.fallidos += 1
        elif estado == SALTEADO:
            self.salteados += 1

        if self._csv is None or self._archivo is None:
            return

        try:
            self._csv.writerow(
                [
                    self.id_tanda,
                    _ahora(),
                    self.origen,
                    pestana,
                    "" if fila is None else fila,
                    numero,
                    estado,
                    detalle,
                    self.id_envio,
                    self.id_mensaje,
                ]
            )
            # Bajar a disco en el momento, sin quedar en la memoria de Windows:
            # si se corta la luz, lo escrito queda.
            self._archivo.flush()
            os.fsync(self._archivo.fileno())
        except (OSError, ValueError):
            pass

    def iniciado(self, numero, pestana: str = "", fila=None) -> None:
        self._anotar(numero, INICIADO, "", pestana, fila)

    def enviado(self, numero, pestana: str = "", fila=None) -> None:
        self._anotar(numero, ENVIADO, "", pestana, fila)

    def fallido(self, numero, error, pestana: str = "", fila=None) -> None:
        self._anotar(numero, FALLIDO, str(error), pestana, fila)

    def no_enviado(self, numero, pestana: str = "", fila=None) -> None:
        self._anotar(numero, NO_ENVIADO, "detenido antes de mandar", pestana, fila)

    def salteado(self, numero, motivo: str, pestana: str = "", fila=None) -> None:
        self._anotar(numero, SALTEADO, motivo, pestana, fila)

    def cerrar(self) -> None:
        if self._archivo is not None:
            try:
                self._archivo.close()
            except OSError:
                pass
            self._archivo = None
            self._csv = None

    # -- lectura -------------------------------------------------------------

    def resumen(self) -> str:
        partes = [f"Tanda {self.id_tanda}: {self.enviados} enviados"]
        if self.fallidos:
            partes.append(f"{self.fallidos} con error")
        if self.salteados:
            partes.append(f"{self.salteados} salteados")
        texto = ", ".join(partes)
        if self.ruta is not None:
            texto += f"\nRegistro: {self.ruta}"
        return texto

    def __enter__(self) -> "RegistroDeTanda":
        return self

    def __exit__(self, *_) -> None:
        self.cerrar()
