# Bot de WhatsApp

[![CI](https://github.com/VicCurzio/bot_whatsapp/actions/workflows/ci.yml/badge.svg)](https://github.com/VicCurzio/bot_whatsapp/actions/workflows/ci.yml)

Envía un mensaje de WhatsApp a una lista de contactos tomada de un Excel. Tiene
una ventana con interfaz gráfica y una versión de consola. Funciona sobre
WhatsApp Web: abre cada chat, escribe y manda.

## Requisitos

| | |
|---|---|
| Python | 3.11 o superior (no hace falta con el `.exe`) |
| Navegador | Google Chrome, como navegador predeterminado |
| Cuenta | WhatsApp Web ya vinculado con el QR |

## Instalar en Windows, sin saber programar

1. Entrar a [Releases](https://github.com/VicCurzio/bot_whatsapp/releases) y
   bajar `Bot-WhatsApp.exe` de la última versión. Si la versión no trae ese
   archivo, todavía no se publicó el ejecutable: usar la instalación de abajo.
2. Abrirlo con doble clic. Como no está firmado, Windows puede mostrar un aviso
   azul: **Más información** y después **Ejecutar de todas formas**.
3. Vincular WhatsApp Web en el navegador predeterminado, que es el que abre el
   bot.

## Puesta en marcha (local, en cinco minutos)

```bash
git clone https://github.com/VicCurzio/bot_whatsapp.git
cd bot_whatsapp
py -m pip install -e .
py bot_gui.py
```

`pip install -e .` lee `pyproject.toml`, que fija las versiones exactas de las
dependencias. Es lo que hace que el bot funcione igual en otra máquina y no
"según lo que tuviera instalado".

## El archivo de contactos

Un Excel con una columna de teléfonos (por defecto se busca `Tel`; si no
está, la ventana usa la que empiece con "Tel", "Cel" o "WhatsApp"). Los números
se normalizan solos al formato internacional argentino; los de otros países se
rechazan. Un número repetido recibe el mensaje una sola vez. Tiene que ser `.xlsx`: el formato viejo `.xls` no se puede leer.

| Nombre | Tel |
|--------|-----|
| Juan   | 1123456789 |
| María  | 5491134567890 |

Una fila cuyo teléfono contenga la palabra "mandar" se saltea a propósito. Si junto
a la palabra está el número (`mandar 1123456789`), tampoco se le manda por otra
fila donde aparezca sin la marca.

La lectura la hace `contactos.py` con openpyxl. Si el teléfono está guardado
como número en vez de texto, se normaliza antes de usarlo: un `1123456789`
numérico llega como `1123456789.0` y, al quedarse con los dígitos, aparecía un
cero de más al final. Es decir, se le mandaba el mensaje a otro número.

## Cómo se usa

### Con interfaz gráfica

```bash
py bot_gui.py
```

1. Cargar el Excel (**Buscar** y después **Cargar**).
2. Elegir la pestaña y la columna de teléfonos. En la vista previa quedan en
   naranja las filas a las que no se les manda, con el motivo.
3. Escribir el mensaje.
4. Ajustar los tiempos de espera si hace falta.
5. **Mandar una prueba** a un número de alguien que avise si llegó. No sirve el de
   la propia cuenta.
6. **Iniciar envío** y no usar la computadora hasta que termine: el bot aprieta
   las teclas en la ventana que esté adelante.

| Parámetro | Qué hace | Por defecto |
|---|---|---|
| Espera inicio | Segundos antes de empezar | 10 |
| Espera carga | Tiempo para que cargue el chat | 25 |
| Delay min / max | Pausa entre mensajes, al azar dentro del rango | 25 / 40 |

La pausa no evita un bloqueo: ver [Advertencias](#advertencias).

### Por consola

```bash
py ejecutar_bot.py              # usa contactos.xlsx de la misma carpeta
py ejecutar_bot.py --version
py ejecutar_bot.py --novedades
```

Las variables del envío se editan al principio de `ejecutar_bot.py`: `archivo`,
`columna_buscada` y `mensaje_plantilla`.

## Registro de envíos

Cada corrida abre su propio archivo CSV en:

```text
C:\Users\<usuario>\.bot_whatsapp\envios\AAAAMMDD-HHMMSS.csv
```

Cada contacto deja una fila `iniciado` antes de mandar y otra con el resultado
(`enviado`, `fallido`, `no enviado` si se detuvo antes de mandar, o `salteado`), con la hora, el número y el detalle del
error si lo hubo. Cada línea se baja a disco en el momento, no al final.

**`enviado` quiere decir que el bot abrió el chat y apretó Enter, no que el
mensaje llegó.** El bot no se entera si la sesión estaba cerrada o si el número
no tiene WhatsApp. Por eso conviene hacer la prueba antes, y mirar los chats
después.

Existe por un motivo concreto: el bot manda de a uno durante horas y se puede
cortar solo — se cierra WhatsApp Web, se corta internet, se apaga la máquina. Sin
registro no hay forma de saber a quién le llegó, y volver a mandarle a todos es
peor que no mandar. Al terminar (o al cortarse), el bot muestra el resumen y la
ruta del archivo.

### Retomar una tanda cortada

Volver a iniciar el envío con **el mismo mensaje**. El bot encuentra a quiénes ya
les mandó y ofrece seguir solo con los que faltan. Si alguno quedó en duda, porque
dio error o se cortó en el medio, pregunta antes de volver a mandarle.

- Si se cambia el texto, aunque sea una coma, cuenta como un mensaje nuevo y les
  manda a todos.
- Las tandas hechas con la versión 1.1.0 o anterior no se pueden retomar.
- Los registros se pueden mirar con Excel, pero hay que cerrarlos **sin guardar**:
  Excel les cambia el formato y el bot ya no los puede leer.

Después de 5 errores seguidos el envío se frena solo, y se retoma igual. Este
freno no detecta una sesión de WhatsApp cerrada, porque eso no da error.

## Verificación

```bash
py -m pip install -e ".[dev]"
py -m ruff check .
py -m pytest
```

Cubren lo que se puede romper en silencio: la normalización de teléfonos, la
lectura del Excel y la tanda con el envío simulado. **Un número mal normalizado no falla, le manda el mensaje a
otra persona** — por eso es lo primero que se testeó.

El envío en sí no se puede probar automáticamente: depende de WhatsApp Web y de
un navegador abierto. Eso se prueba a mano, con una lista corta.

## Cómo están separadas las cosas

```text
numeros.py      normaliza teléfonos          <- testeado
contactos.py    lee el Excel con openpyxl    <- testeado
tanda.py        a quién, tiempos y mensaje   <- testeado
envio.py        el envío, con pywhatkit      <- testeado
envios_log.py   registro y cómo retomar      <- testeado
version.py      versión y novedades
bot_gui.py      la ventana
ejecutar_bot.py la versión de consola
```

La normalización estaba escrita dos veces, una en cada versión, con el mismo
cuerpo copiado: cualquier arreglo se aplicaba en un lado y no en el otro. Ahora
vive en un solo lugar y tiene tests.

**Un número que no se puede normalizar con seguridad se rechaza, no se adivina.**
El caso típico es el formato local con 15 ("221 15 5424585"): sacar ese 15 bien
requiere saber cuántos dígitos tiene la característica, que en Argentina varía
entre 2 y 4. Adivinar manda el mensaje a otra persona. Esos números quedan
anotados como salteados en el registro de la tanda, para corregirlos en la
planilla.

## Advertencias

- **WhatsApp te puede bloquear el número, incluso de forma permanente.** El envío
  automatizado o masivo puede violar sus términos de servicio, y ninguna
  configuración de este bot lo evita.
- Usarlo solo con listas propias y cortas, de gente que aceptó recibir el
  mensaje. Si alguien pide no recibir más, sacarlo de la planilla.
- `pywhatkit` guarda una copia de números y mensajes en
  `C:\Users\<usuario>\.bot_whatsapp\PyWhatKit_DB.txt`. Son datos personales.
- No poner en la planilla el número de la cuenta que manda. WhatsApp Web se queda en
  "Iniciando chat", el mensaje no sale y el bot lo anota igual como `enviado`.
- WhatsApp Web tiene que quedar abierto y visible durante todo el envío.
- No cerrar el navegador mientras corre.

## Entrega y versiones

Versiones semánticas, y `CHANGELOG.md` escrito para quien usa el bot: es lo
mismo que se muestra en la ventana de novedades.

```bash
py scripts/release.py minor --tag
```

La versión vive en `version.py` y `pyproject.toml` la lee de ahí, para que no
haya dos números que puedan quedar distintos.

## Empaquetar como .exe

Al subir un tag `vX.Y.Z`, `.github/workflows/exe.yml` arma el ejecutable en
Windows y lo adjunta al release. En los demás push lo arma igual, comprueba que
abra y lo deja para bajar en la pestaña Actions. Para armarlo a mano:

```bash
py -m pip install -e ".[dev]"
py -m PyInstaller bot_whatsapp.spec
```

Queda `dist/Bot WhatsApp.exe`. La receta está en `bot_whatsapp.spec`, con las dos
cosas que hay que copiar a mano o el ejecutable arranca roto: los archivos de
tema de customtkinter y el `CHANGELOG.md`, que se lee en tiempo de ejecución
para la ventana de novedades.
