import sys
import time
import os

from contactos import explicar_error, leer_excel
from envio import (
    FALLOS_SEGUIDOS_MAXIMOS,
    FRENADA,
    NoSePuedeEnviar,
    enviar_tanda,
    preparar,
)
from envios_log import RegistroDeTanda, leer_historial
from tanda import (
    MENSAJE_EJEMPLO,
    Tiempos,
    armar_lista,
    contar_previos,
    saltear_previos,
    validar_mensaje,
)
from version import __version__, format_releases, get_releases, pending_notes, write_last_seen

# Configuración de carpeta
abspath = os.path.abspath(__file__)
os.chdir(os.path.dirname(abspath))

archivo = "contactos.xlsx"
columna_buscada = "Tel"

# Tu mensaje: reemplazá MENSAJE_EJEMPLO por el texto entre comillas triples.
mensaje_plantilla = MENSAJE_EJEMPLO

# En segundos. 25 de carga para dar tiempo a que se abra bien el chat.
TIEMPOS = Tiempos(inicio=10, carga=25, pausa_min=25, pausa_max=40)


def manejar_flags():
    """--version y --novedades salen sin enviar nada."""
    if "--version" in sys.argv or "-v" in sys.argv:
        print(f"Bot WhatsApp v{__version__}")
        sys.exit(0)

    if "--novedades" in sys.argv:
        releases = get_releases()
        print(format_releases(releases) if releases else "Todavía no hay novedades registradas.")
        write_last_seen()
        sys.exit(0)


manejar_flags()

# Si el bot se actualizó desde la última corrida, contar qué cambió.
notas = pending_notes()
if notas:
    print("=" * 60)
    print(f"NOVEDADES DE LA VERSION {__version__}")
    print("=" * 60)
    print(notas)
    print("=" * 60)
    print()
write_last_seen()

try:
    # Leemos todas las pestañas
    excel_completo = leer_excel(archivo)
    print("Excel cargado correctamente.")
except Exception as e:
    print(f"Error al cargar Excel: {explicar_error(e)}")
    sys.exit(1)

try:
    validar_mensaje(mensaje_plantilla)
    preparar()
except (ValueError, NoSePuedeEnviar) as e:
    print(f"No se puede empezar: {e}")
    sys.exit(1)

for pestana, hoja in excel_completo.items():
    if not hoja.tiene(columna_buscada):
        print(f"Pestaña '{pestana}' saltada (no tiene columna '{columna_buscada}')")


def preguntar(texto):
    """Sin nadie que conteste (una tarea programada), la respuesta es no."""
    try:
        return input(f"{texto} [s/n] ").strip().lower().startswith("s")
    except EOFError:
        return False


lista = armar_lista(excel_completo, columna_buscada)
historial = leer_historial(mensaje_plantilla)
if historial.ilegibles:
    print(f"Registros que no se pueden leer: {', '.join(historial.ilegibles)}")
    if not preguntar("No se puede saber si ya se le mandó a alguien. ¿Seguir igual?"):
        sys.exit(1)

id_envio = historial.id_envio
enviados, dudosos = contar_previos(lista, historial.estados)
if enviados or dudosos:
    print(f"Este mensaje ya se empezó a mandar: {enviados} enviados, {dudosos} sin confirmar.")
    if preguntar("¿Mandarles a TODOS de nuevo? Con 'n' se sigue solo con los que faltan."):
        id_envio = ""
    else:
        reintentar = bool(dudosos) and preguntar(
            f"A {dudosos} puede que les haya llegado. ¿Volver a mandarles?"
        )
        lista = saltear_previos(lista, historial.estados, reintentar)

total = sum(1 for c in lista if c.numero)
if not total:
    print(f"No hay a quién mandarle en la columna '{columna_buscada}'.")
    sys.exit(1)
print(f"Mensajes a enviar: {total}")

print("El bot comenzará en 10 segundos. Asegurate de tener WhatsApp Web abierto.")
time.sleep(TIEMPOS.inicio)

# Una tanda, un archivo. Si esto se corta a la mitad, el registro dice hasta
# donde llego, y al volver a correrlo se retoma desde ahi.
registro = RegistroDeTanda(origen=archivo, mensaje=mensaje_plantilla, id_envio=id_envio)
if registro.ruta:
    print(f"Registro de la tanda: {registro.ruta}")
else:
    print("Atención: no se pudo crear el registro. Si se corta, no se va a poder retomar.")

try:
    resultado = enviar_tanda(
        lista, mensaje_plantilla, TIEMPOS, registro,
        esperar=time.sleep,
        avisar=lambda texto, *_: print(texto),
    )
    if resultado == FRENADA:
        print(f"Se frenó después de {FALLOS_SEGUIDOS_MAXIMOS} errores seguidos. "
              "Revisá internet y WhatsApp Web, y volvé a correrlo para seguir.")
    else:
        print("Tarea completada. Revisá en WhatsApp que hayan salido.")
except KeyboardInterrupt:
    print("Cortado. Volvé a correrlo para seguir con los que faltan.")
finally:
    # Tambien con Ctrl+C: el resumen y la ruta del registro son justo lo que hace
    # falta cuando la tanda se corta.
    print(registro.resumen())
    registro.cerrar()
