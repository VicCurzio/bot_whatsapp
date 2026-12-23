# Changelog

Todos los cambios del Bot de WhatsApp, contados para quien lo usa.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/);
las versiones siguen [SemVer](https://semver.org/lang/es/).

Lo que esta en `Sin publicar` se muestra recien cuando se corre
`python scripts/release.py`.

## [Sin publicar]


## [1.2.0] - 2026-12-23

### Agregado

- Retomar una tanda cortada: si volves a iniciar con el mismo mensaje, el bot avisa a cuantos ya les mando y sigue solo con los que faltan.
- Si un contacto quedo en duda (dio error o se corto justo en el medio), pregunta antes de volver a mandarle.
- Freno automatico: despues de 5 errores seguidos el envio se detiene, en vez de seguir gastando la lista.
- Si la planilla no tiene una columna "Tel", el bot usa la que se llame parecido ("Telefono", "Celular").
- Detener corta en el momento. Antes terminaba de mandar el mensaje en curso y podia tardar medio minuto.
- Un telefono repetido en la planilla recibe el mensaje una sola vez.
- Al cerrar la ventana con un envio en curso, pide confirmacion.
- Boton "Mandar una prueba": le manda el mensaje a un solo numero y te pregunta si salio, antes de mandarle a la lista. Tiene que ser otro numero que el de tu cuenta.
- Antes de empezar, el bot muestra cuantos mensajes va a mandar, de que pestana y con que texto, y pide confirmacion.
- La vista previa muestra tambien las filas a las que no se les manda, con el numero de fila y el motivo.

### Cambiado

- El bot no arranca si el mensaje esta vacio o sigue siendo el de ejemplo.
- Los errores al abrir la planilla y la falta de internet se explican en castellano.
- Se manda exactamente la lista que se ve en pantalla. Si cambias el Excel, volve a cargarlo.

### Arreglado

- Se elegia una pestana y el bot les mandaba a todas. Ahora respeta la elegida.
- Con el delay minimo mayor que el maximo, los mensajes salian sin pausa y cada contacto quedaba anotado dos veces.
- Los telefonos que empiezan con 15 y no tienen caracteristica se mandaban a otro numero. Ahora se rechazan.
- Algunos numeros de otros paises, y los que tenian un digito de menos, se completaban como si fueran argentinos. Ahora se rechazan.
- Despues de una tanda, el boton de iniciar quedaba apagado hasta cerrar el bot.
- Sin internet, la ventana no abria.
- La ventana podia trabarse o cerrarse en medio de un envio.
- Un numero marcado con "mandar" recibia el mensaje igual si aparecia sin la marca en otra fila.
- Con listas largas la ventana se congelaba al cargar el Excel. La vista previa muestra hasta 100 filas, primero las que tienen un problema.
- El numero de fila del registro salia corrido si la planilla tenia filas vacias en el medio.
- Dos tandas iniciadas en el mismo segundo pisaban el registro de la primera.
- Despues de un error se espera la misma pausa que despues de un envio.


## [1.1.0] - 2026-10-03

### Agregado

- Registro de envios: cada tanda deja un archivo con a quien se le mando, a que hora y que paso con cada numero. Si el envio se corta a la mitad, queda escrito hasta donde llego.
- Al terminar (o al cortarse), el bot muestra el resumen de la tanda y donde quedo el archivo.

### Cambiado

- El bot se instala con `pip install -e .` y las dependencias quedan con version fija, para que funcione igual en otra maquina.
- El Excel se lee directamente con openpyxl. Se saco pandas, que eran ~50 MB de libreria de analisis de datos para leer una columna de telefonos: el bot arranca mas rapido y el dia que se empaquete como .exe va a pesar mucho menos.

### Arreglado

- Un telefono guardado como numero en el Excel podia terminar con un cero de mas y el mensaje se mandaba a un numero equivocado.
- Los telefonos escritos en formato local con 15 ("221 15 5424585") se mandaban a otro numero. Ahora se rechazan y quedan anotados en el registro de la tanda para corregirlos en la planilla.

## [1.0.0] - 2026-08-07

### Agregado

- Ventana de novedades: al abrir el bot despues de una actualizacion, cuenta que cambio.
- Boton "Novedades" y numero de version visibles en la ventana principal.
- `python ejecutar_bot.py --version` muestra la version, y `--novedades` el historial completo.

### Arreglado

- La ventana no abria: faltaba cerrar un parentesis en el editor de mensajes.

### Cambiado

- Se sacaron los emojis de la interfaz y de los mensajes de la consola.

## [0.9.0] - 2026-08-05

### Agregado

- Interfaz de escritorio: cargar Excel, elegir pestana y columna, editar el mensaje y ver el registro de envio.
- Envio con esperas al azar entre mensajes para no parecer automatico.
- Boton de detener sin cerrar el programa.
- Version por consola (`ejecutar_bot.py`) para el envio directo.
