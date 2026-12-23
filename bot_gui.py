import customtkinter as ctk
from tkinter import filedialog, messagebox
import queue
import threading
import time
import os
import sys

from contactos import buscar_columna_de_telefonos, explicar_error, leer_excel
from envio import (
    COMPLETA,
    DETENIDA,
    FALLOS_SEGUIDOS_MAXIMOS,
    FRENADA,
    enviar_tanda,
    mandar,
    preparar,
)
from envios_log import RegistroDeTanda, leer_historial
from numeros import normalizar_numero
from tanda import (
    MENSAJE_EJEMPLO,
    TODAS_LAS_PESTANAS,
    armar_lista,
    contar_previos,
    leer_tiempos,
    saltear_previos,
    validar_mensaje,
)
from version import __version__, format_releases, get_releases, pending_notes, write_last_seen

# En el .exe, __file__ apunta a una carpeta temporal: la planilla se busca al
# lado del ejecutable.
CARPETA_DEL_PROGRAMA = os.path.dirname(
    sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
)

# Cada fila son varios widgets: con mil contactos la ventana quedaba congelada
# medio minuto. Se mandan todos igual, esto es solo lo que se dibuja.
FILAS_EN_VISTA_PREVIA = 100

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")


class WhatsAppBotGUI:
    def __init__(self):
        self.root = ctk.CTk()
        self.root.title(f"Bot WhatsApp v{__version__}")
        self.root.geometry("1200x750")
        self.root.minsize(1000, 650)

        self.running = False
        self.stop_requested = False
        self.hojas = {}
        self.prueba_ok = False
        self.columna_mostrada = ""
        self.archivo_actual = ""

        self.pedidos = queue.Queue()

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._cerrar)
        self._atender_pedidos()

        # Si el bot se actualizo desde la ultima vez, contar que cambio.
        self.root.after(400, self._mostrar_novedades_si_hay)

    def _build_ui(self):
        # Main container
        main = ctk.CTkFrame(self.root)
        main.pack(fill="both", expand=True, padx=15, pady=15)

        # Title
        header = ctk.CTkFrame(main, fg_color="transparent")
        header.pack(fill="x", pady=(0, 15))

        title = ctk.CTkLabel(
            header, text="Bot de WhatsApp",
            font=ctk.CTkFont(size=24, weight="bold")
        )
        title.pack(side="left", expand=True)

        ctk.CTkButton(
            header, text=f"v{__version__}  ·  Novedades", width=150, height=28,
            fg_color="transparent", border_width=1,
            font=ctk.CTkFont(size=11),
            command=self._mostrar_historial
        ).pack(side="right")

        # Content: left (contacts + config) + right (message + log)
        content = ctk.CTkFrame(main)
        content.pack(fill="both", expand=True)

        content.grid_columnconfigure(0, weight=1, minsize=450)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(content)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right = ctk.CTkFrame(content)
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

        self._build_left_panel(left)
        self._build_right_panel(right)

    def _build_left_panel(self, parent):
        # File selection
        file_frame = ctk.CTkFrame(parent)
        file_frame.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(file_frame, text="Archivo Excel:",
                      font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=(10, 5))

        file_row = ctk.CTkFrame(file_frame, fg_color="transparent")
        file_row.pack(fill="x", padx=10, pady=(0, 10))

        self.file_entry = ctk.CTkEntry(file_row, placeholder_text="contactos.xlsx")
        self.file_entry.insert(0, "contactos.xlsx")
        self.file_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))

        ctk.CTkButton(file_row, text="Buscar", width=90,
                       command=self._seleccionar_archivo).pack(side="left")
        ctk.CTkButton(file_row, text="Cargar", width=90,
                       command=self._cargar_excel).pack(side="left", padx=(5, 0))

        # Sheet selector
        sheet_frame = ctk.CTkFrame(parent)
        sheet_frame.pack(fill="x", pady=(0, 10))

        sheet_row = ctk.CTkFrame(sheet_frame, fg_color="transparent")
        sheet_row.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(sheet_row, text="Pestaña:").pack(side="left", padx=(0, 5))
        self.sheet_var = ctk.StringVar(value=TODAS_LAS_PESTANAS)
        self.sheet_menu = ctk.CTkOptionMenu(sheet_row, variable=self.sheet_var,
                                             values=[TODAS_LAS_PESTANAS], width=150,
                                             command=self._actualizar_tabla)
        self.sheet_menu.pack(side="left")

        ctk.CTkLabel(sheet_row, text="Columna Tel:", font=ctk.CTkFont(size=12)).pack(side="left", padx=(15, 5))
        self.col_entry = ctk.CTkEntry(sheet_row, width=80)
        self.col_entry.insert(0, "Tel")
        self.col_entry.pack(side="left")
        self.col_entry.bind("<Return>", self._actualizar_tabla)
        self.col_entry.bind("<FocusOut>", self._actualizar_si_cambio_la_columna)

        # Contact count
        self.contactos_label = ctk.CTkLabel(
            sheet_frame, text="Contactos: 0",
            font=ctk.CTkFont(size=12))
        self.contactos_label.pack(anchor="w", padx=10, pady=(0, 5))

        # Contact table
        table_frame = ctk.CTkFrame(parent)
        table_frame.pack(fill="both", expand=True, pady=(0, 10))

        ctk.CTkLabel(table_frame, text="Vista previa de contactos",
                      font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=(10, 5))

        # Scrollable table
        self.table_scroll = ctk.CTkScrollableFrame(table_frame)
        self.table_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Config at bottom of left panel
        config_frame = ctk.CTkFrame(parent)
        config_frame.pack(fill="x")

        ctk.CTkLabel(config_frame, text="Configuración de envío",
                      font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=(10, 5))

        config_grid = ctk.CTkFrame(config_frame, fg_color="transparent")
        config_grid.pack(fill="x", padx=10, pady=(0, 10))
        config_grid.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(config_grid, text="Espera inicio (s):", font=ctk.CTkFont(size=11)).grid(row=0, column=0, sticky="w")
        self.wait_start = ctk.CTkEntry(config_grid, width=70)
        self.wait_start.insert(0, "10")
        self.wait_start.grid(row=1, column=0, sticky="w", padx=(0, 5))

        ctk.CTkLabel(config_grid, text="Espera carga (s):", font=ctk.CTkFont(size=11)).grid(row=0, column=1, sticky="w")
        self.wait_load = ctk.CTkEntry(config_grid, width=70)
        self.wait_load.insert(0, "25")
        self.wait_load.grid(row=1, column=1, sticky="w", padx=(0, 5))

        ctk.CTkLabel(config_grid, text="Delay min (s):", font=ctk.CTkFont(size=11)).grid(row=0, column=2, sticky="w")
        self.delay_min = ctk.CTkEntry(config_grid, width=70)
        self.delay_min.insert(0, "25")
        self.delay_min.grid(row=1, column=2, sticky="w", padx=(0, 5))

        ctk.CTkLabel(config_grid, text="Delay max (s):", font=ctk.CTkFont(size=11)).grid(row=0, column=3, sticky="w")
        self.delay_max = ctk.CTkEntry(config_grid, width=70)
        self.delay_max.insert(0, "40")
        self.delay_max.grid(row=1, column=3, sticky="w")

    def _build_right_panel(self, parent):
        # Message editor
        msg_frame = ctk.CTkFrame(parent)
        msg_frame.pack(fill="both", expand=True, pady=(0, 10))

        ctk.CTkLabel(msg_frame, text="Mensaje a enviar",
                      font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=(10, 5))

        self.msg_text = ctk.CTkTextbox(msg_frame, wrap="word", font=ctk.CTkFont(size=12))
        self.msg_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.msg_text.insert("1.0", MENSAJE_EJEMPLO)

        # Controls
        ctrl_frame = ctk.CTkFrame(parent)
        ctrl_frame.pack(fill="x", pady=(0, 10))

        test_row = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        test_row.pack(fill="x", padx=10, pady=(10, 0))

        self.test_entry = ctk.CTkEntry(test_row, placeholder_text="Un número para probar")
        self.test_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.test_btn = ctk.CTkButton(test_row, text="Mandar una prueba", width=160,
                                      command=self._iniciar_prueba)
        self.test_btn.pack(side="left")

        ctrl_row = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        ctrl_row.pack(fill="x", padx=10, pady=10)

        self.start_btn = ctk.CTkButton(
            ctrl_row, text="INICIAR ENVÍO", fg_color="#2ea043",
            hover_color="#1f7a34", height=40, font=ctk.CTkFont(size=14, weight="bold"),
            command=self._iniciar_envio
        )
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.stop_btn = ctk.CTkButton(
            ctrl_row, text="DETENER", fg_color="#da3633",
            hover_color="#b02625", height=40, font=ctk.CTkFont(size=14, weight="bold"),
            state="disabled", command=self._detener_envio
        )
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # Progress
        self.progress_bar = ctk.CTkProgressBar(ctrl_frame)
        self.progress_bar.pack(fill="x", padx=10, pady=(0, 10))
        self.progress_bar.set(0)

        self.progress_label = ctk.CTkLabel(ctrl_frame, text="0 / 0", font=ctk.CTkFont(size=12))
        self.progress_label.pack(anchor="e", padx=10, pady=(0, 5))

        # Log
        log_frame = ctk.CTkFrame(parent)
        log_frame.pack(fill="both", expand=True)

        ctk.CTkLabel(log_frame, text="Registro de actividad",
                      font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=10, pady=(10, 5))

        self.log_text = ctk.CTkTextbox(log_frame, wrap="word", font=ctk.CTkFont(size=11), state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Status bar
        self.status_bar = ctk.CTkLabel(
            self.root, text="Listo. Carga un archivo Excel para comenzar.",
            font=ctk.CTkFont(size=11), anchor="w",
            fg_color=("#d9d9d9", "#2b2b2b"))
        self.status_bar.pack(side="bottom", fill="x", padx=15, pady=(0, 15), ipady=2)

    # ---- Novedades ----

    def _mostrar_novedades_si_hay(self):
        """Se muestra una sola vez por version, al abrir despues de actualizar."""
        notas = pending_notes()
        write_last_seen()
        if notas:
            self._ventana_notas("Novedades", notas)

    def _mostrar_historial(self):
        releases = get_releases()
        texto = format_releases(releases) if releases else "Todavia no hay novedades registradas."
        self._ventana_notas("Historial de versiones", texto)

    def _ventana_notas(self, titulo, texto):
        ventana = ctk.CTkToplevel(self.root)
        ventana.title(titulo)
        ventana.geometry("620x520")
        ventana.transient(self.root)

        ctk.CTkLabel(
            ventana, text=titulo, font=ctk.CTkFont(size=18, weight="bold")
        ).pack(anchor="w", padx=20, pady=(20, 4))

        ctk.CTkLabel(
            ventana, text="Esto es lo que cambio en el bot.",
            font=ctk.CTkFont(size=12), text_color=("#555555", "#aaaaaa")
        ).pack(anchor="w", padx=20, pady=(0, 12))

        caja = ctk.CTkTextbox(ventana, wrap="word", font=ctk.CTkFont(size=12))
        caja.pack(fill="both", expand=True, padx=20, pady=(0, 12))
        caja.insert("1.0", texto)
        caja.configure(state="disabled")

        ctk.CTkButton(ventana, text="Entendido", command=ventana.destroy).pack(
            pady=(0, 20)
        )

        # Traer al frente sin robar el foco de forma permanente.
        ventana.after(100, ventana.lift)
        ventana.after(150, ventana.focus)

    # ---- Logic ----

    def _seleccionar_archivo(self):
        archivo = filedialog.askopenfilename(
            title="Seleccionar archivo Excel",
            filetypes=[("Archivos Excel", "*.xlsx")]
        )
        if archivo:
            self.file_entry.delete(0, "end")
            self.file_entry.insert(0, archivo)
            self._cargar_excel()

    def _cargar_excel(self):
        archivo = self.file_entry.get().strip()
        if not archivo:
            messagebox.showwarning("Sin archivo", "Seleccioná un archivo Excel primero.")
            return

        if not os.path.isabs(archivo):
            archivo = os.path.join(CARPETA_DEL_PROGRAMA, archivo)

        try:
            hojas = leer_excel(archivo)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo cargar el Excel:\n{explicar_error(e)}")
            return

        self.archivo_actual = archivo
        self.hojas = hojas
        self.sheet_menu.configure(values=[TODAS_LAS_PESTANAS, *hojas])
        self.sheet_var.set(TODAS_LAS_PESTANAS)

        col = self.col_entry.get().strip()
        if not any(h.tiene(col) for h in hojas.values()):
            encontrada = buscar_columna_de_telefonos(hojas)
            if encontrada:
                self.col_entry.delete(0, "end")
                self.col_entry.insert(0, encontrada)
                self._log(f"No hay columna '{col}'. Se usa '{encontrada}'.")

        self._log(f"Excel cargado: {os.path.basename(archivo)} ({len(hojas)} pestañas)")
        self._set_status(f"Cargado: {os.path.basename(archivo)}")
        self._actualizar_tabla()

    def _lista_elegida(self):
        """Los contactos de la pestaña y la columna que están elegidas ahora."""
        return armar_lista(self.hojas, self.col_entry.get().strip(), self.sheet_var.get())

    def _actualizar_si_cambio_la_columna(self, *_):
        if self.col_entry.get().strip() != self.columna_mostrada:
            self._actualizar_tabla()

    def _actualizar_tabla(self, *_):
        # Con una tanda en curso no se toca: la barra de progreso es la del envío.
        if self.running or not self.hojas:
            return

        for w in self.table_scroll.winfo_children():
            w.destroy()

        self.columna_mostrada = self.col_entry.get().strip()
        lista = self._lista_elegida()
        validos = sum(1 for c in lista if c.numero)
        texto = f"Contactos válidos: {validos}"
        if len(lista) > validos:
            texto += f"  ·  No se les manda: {len(lista) - validos}"
        self.contactos_label.configure(text=texto)
        self._actualizar_progreso(0, validos)

        if not lista:
            self._set_status(self._explicar_lista_vacia())

        # Show header
        header = ctk.CTkFrame(self.table_scroll, fg_color=("#e0e0e0", "#333333"))
        header.pack(fill="x", pady=(0, 2))

        for c_name in ("Pestaña", "Fila", "Nombre", "Teléfono", "Estado"):
            lbl = ctk.CTkLabel(header, text=c_name, font=ctk.CTkFont(size=11, weight="bold"))
            lbl.pack(side="left", fill="x", expand=True, padx=2, pady=2)

        # Si no entran todas, primero las que tienen un problema para corregir.
        a_mostrar = lista
        if len(lista) > FILAS_EN_VISTA_PREVIA:
            a_mostrar = sorted(lista, key=lambda c: not c.motivo)[:FILAS_EN_VISTA_PREVIA]

        for c in a_mostrar:
            row_frame = ctk.CTkFrame(self.table_scroll, fg_color="transparent")
            row_frame.pack(fill="x", pady=1)

            telefono = c.numero or ("" if c.original is None else str(c.original))
            vals = [c.pestana, str(c.fila), c.nombre[:30], telefono[:30], c.motivo or "Pendiente"]
            color = {"text_color": ("#b35900", "#ffa657")} if c.motivo else {}
            for v in vals:
                lbl = ctk.CTkLabel(row_frame, text=v, font=ctk.CTkFont(size=10), **color)
                lbl.pack(side="left", fill="x", expand=True, padx=2)

        if len(lista) > len(a_mostrar):
            ctk.CTkLabel(
                self.table_scroll, text=f"... y {len(lista) - len(a_mostrar)} filas más",
                font=ctk.CTkFont(size=11),
            ).pack(pady=6)

    def _explicar_lista_vacia(self):
        col = self.col_entry.get().strip()
        elegida = self.sheet_var.get()
        hojas = [h for n, h in self.hojas.items() if elegida in (TODAS_LAS_PESTANAS, n)]
        if any(h.tiene(col) for h in hojas):
            return "La pestaña elegida no tiene contactos."
        columnas = ", ".join(dict.fromkeys(c for h in hojas for c in h.columnas)) or "ninguna"
        return f"No hay una columna llamada '{col}'. Columnas encontradas: {columnas}"

    def _leer_configuracion(self):
        """Tiempos y mensaje ya validados. ValueError con el texto a mostrar."""
        tiempos = leer_tiempos(
            self.wait_start.get(), self.wait_load.get(), self.delay_min.get(), self.delay_max.get()
        )
        mensaje = self.msg_text.get("1.0", "end-1c")
        validar_mensaje(mensaje)
        return tiempos, mensaje

    def _iniciar_envio(self):
        if not self.archivo_actual:
            messagebox.showwarning("Sin datos", "Cargá un archivo Excel primero.")
            return

        try:
            tiempos, mensaje = self._leer_configuracion()
        except ValueError as e:
            messagebox.showwarning("Revisá antes de enviar", str(e))
            return

        self._actualizar_si_cambio_la_columna()
        lista = self._lista_elegida()
        validos = sum(1 for c in lista if c.numero)
        if not validos:
            messagebox.showwarning(
                "Sin contactos",
                "Ningún contacto tiene un teléfono válido." if lista else self._explicar_lista_vacia(),
            )
            return

        decidido = self._decidir_previos(lista, mensaje)
        if decidido is None:
            return
        lista, id_envio = decidido
        validos = sum(1 for c in lista if c.numero)
        if not validos:
            messagebox.showinfo("Nada para enviar", "No queda nadie pendiente con este mensaje.")
            return

        aviso = "" if self.prueba_ok else (
            "\n\nTodavía no confirmaste un mensaje de prueba. "
            "El bot no se entera si un mensaje no salió."
        )
        if not messagebox.askyesno(
            "Confirmar envío",
            f"Mensajes a enviar: {validos}\n"
            f"Filas que se saltean: {len(lista) - validos}\n"
            f"Pestaña: {self.sheet_var.get()}\n\n"
            f"Mensaje:\n{mensaje[:300]}{'...' if len(mensaje) > 300 else ''}{aviso}\n\n"
            "¿Empezar?",
        ):
            return

        self._bloquear_botones()
        self.stop_btn.configure(state="normal")
        self.progress_bar.set(0)
        self._actualizar_progreso(0, validos)
        self._log(f"Envío iniciado: {validos} mensajes.")
        self._set_status("Enviando mensajes...")

        threading.Thread(
            target=self._ejecutar_bot, args=(lista, tiempos, mensaje, id_envio), daemon=True
        ).start()

    def _decidir_previos(self, lista, mensaje):
        """Si este mensaje ya se empezó a mandar, pregunta cómo seguir.

        Devuelve la lista y el envío que continúa ("" si es uno nuevo), o None si
        se cancela.
        """
        historial = leer_historial(mensaje)
        if historial.ilegibles and not messagebox.askyesno(
            "Registros que no se pueden leer",
            "No se puede saber si ya se le mandó a alguien, porque estos registros no se "
            f"pueden leer:\n{', '.join(historial.ilegibles[:5])}\n\n"
            "Si los tenés abiertos en Excel, cerralos sin guardar.\n\n¿Seguir igual?",
        ):
            return None

        enviados, dudosos = contar_previos(lista, historial.estados)
        if not enviados and not dudosos:
            return lista, historial.id_envio

        seguir = messagebox.askyesnocancel(
            "Este mensaje ya se empezó a mandar",
            f"Último envío: {historial.fecha[:16].replace('T', ' ')}\n"
            f"Ya enviados: {enviados}\n"
            f"Sin confirmar: {dudosos}\n\n"
            "Sí: seguir solo con los que faltan.\n"
            "No: mandarles a todos de nuevo.\n"
            "Cancelar: no mandar nada.",
        )
        if seguir is None:
            return None
        if not seguir:
            return lista, ""

        reintentar = False
        if dudosos:
            reintentar = messagebox.askyesnocancel(
                "Contactos sin confirmar",
                f"Con {dudosos} hubo un error o se cortó justo en el medio. Puede que les "
                "haya llegado: fijate en WhatsApp.\n\n"
                "Sí: volver a mandarles.\nNo: saltearlos.",
            )
            if reintentar is None:
                return None
        return saltear_previos(lista, historial.estados, reintentar), historial.id_envio

    def _bloquear_botones(self):
        self.running = True
        self.stop_requested = False
        self.start_btn.configure(state="disabled")
        self.test_btn.configure(state="disabled")

    def _liberar_botones(self):
        self.running = False
        self.start_btn.configure(state="normal")
        self.test_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")

    def _detener_envio(self):
        self.stop_requested = True
        self.stop_btn.configure(state="disabled")
        self._log("Deteniendo envío... (esperá al mensaje actual)")
        self._set_status("Deteniendo...")

    # ---- Prueba a un solo número ----

    def _iniciar_prueba(self):
        numero = normalizar_numero(self.test_entry.get())
        if not numero:
            messagebox.showwarning("Prueba", "Escribí un número con característica, sin el 15.")
            return
        try:
            tiempos, mensaje = self._leer_configuracion()
        except ValueError as e:
            messagebox.showwarning("Revisá antes de enviar", str(e))
            return
        if not messagebox.askyesno(
            "Prueba",
            f"Se manda el mensaje a {numero}.\n\n"
            "Tiene que ser de alguien que te pueda decir si llegó, y no el de la cuenta de "
            "WhatsApp que manda: ese chat se queda en 'Iniciando chat'.\n\n¿Seguir?",
        ):
            return

        self._bloquear_botones()
        self._set_status(f"Mandando la prueba a {numero}...")
        threading.Thread(
            target=self._ejecutar_prueba, args=(numero, mensaje, tiempos.carga), daemon=True
        ).start()

    def _ejecutar_prueba(self, numero, mensaje, espera_carga):
        error = ""
        try:
            mandar(numero, mensaje, espera_carga)
        except Exception as e:
            error = str(e)
        self._en_ventana(self._terminar_prueba, error)

    def _terminar_prueba(self, error):
        self._liberar_botones()
        self.prueba_ok = False
        if error:
            self._set_status("La prueba falló")
            messagebox.showerror("Prueba", error)
            return

        self.prueba_ok = messagebox.askyesno("Prueba", "Fijate en el chat de WhatsApp: ¿salió el mensaje?")
        if self.prueba_ok:
            self._log("Prueba confirmada.")
            self._set_status("Prueba confirmada. Ya podés iniciar el envío.")
        else:
            self._set_status("La prueba no llegó")
            messagebox.showwarning(
                "Prueba",
                "No inicies el envío todavía. Revisá que WhatsApp Web esté vinculado en el "
                "navegador que se abre, que el número no sea el de esa misma cuenta, y probá con "
                "una espera de carga más larga.",
            )

    # ---- Envío ----

    def _ejecutar_bot(self, lista, tiempos, mensaje, id_envio=""):
        """Corre en otro hilo: a la ventana solo le habla por `_en_ventana`."""
        registro = None
        try:
            preparar()

            # Una tanda, un archivo. Si esto se corta a la mitad -- se cierra
            # WhatsApp Web, se corta internet -- el registro dice hasta donde
            # llego, y de ahi se retoma.
            registro = RegistroDeTanda(
                origen=self.archivo_actual, mensaje=mensaje, id_envio=id_envio
            )
            if registro.ruta:
                self._en_ventana(self._log, f"Registro de la tanda: {registro.ruta}")
            else:
                self._en_ventana(
                    self._log,
                    "Atención: no se pudo crear el registro. Si se corta, no se va a poder retomar.",
                )

            self._en_ventana(self._log, f"Arrancando en {tiempos.inicio}s...")
            self._esperar_con_stop(tiempos.inicio)

            resultado = enviar_tanda(
                lista, mensaje, tiempos, registro,
                esperar=self._esperar_con_stop,
                avisar=lambda *aviso: self._en_ventana(self._mostrar_avance, *aviso),
                detenida=lambda: self.stop_requested,
            )
            texto, estado = {
                COMPLETA: ("Tarea completada. Revisá en WhatsApp que hayan salido.", "Envío completado"),
                DETENIDA: ("Envío detenido. Para seguir, volvé a iniciarlo.", "Envío detenido"),
                FRENADA: (
                    f"Se frenó después de {FALLOS_SEGUIDOS_MAXIMOS} errores seguidos. Revisá "
                    "internet y WhatsApp Web, y volvé a iniciarlo para seguir.",
                    "Envío frenado por errores",
                ),
            }[resultado]
            self._en_ventana(self._log, texto)
            self._en_ventana(self._set_status, estado)

        except Exception as e:
            self._en_ventana(self._log, f"Error general: {e}")
            self._en_ventana(self._set_status, f"Error: {e}")
        finally:
            # Va en el finally para que el resumen y la ruta del registro
            # aparezcan tambien cuando la tanda se corta por un error.
            if registro is not None:
                for linea in registro.resumen().splitlines():
                    self._en_ventana(self._log, linea)
                registro.cerrar()

            self._en_ventana(self._liberar_botones)

    # ---- Entre el hilo de envío y la ventana ----

    def _en_ventana(self, funcion, *args):
        """Tkinter no se puede tocar desde otro hilo: se deja el pedido en la cola."""
        self.pedidos.put((funcion, args))

    def _atender_pedidos(self):
        try:
            while True:
                funcion, args = self.pedidos.get_nowait()
                funcion(*args)
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._atender_pedidos)

    def _mostrar_avance(self, texto, procesados, total):
        self._log(texto)
        self._set_status(texto)
        self.progress_bar.set(procesados / total)
        self._actualizar_progreso(procesados, total)

    def _cerrar(self):
        if self.running and not messagebox.askyesno(
            "Hay un envío en curso",
            "Si cerrás ahora, el envío se corta. Después lo podés retomar con el mismo "
            "mensaje y la misma planilla.\n\n¿Cerrar igual?",
        ):
            return
        self.root.destroy()

    def _esperar_con_stop(self, segundos):
        for _ in range(segundos):
            if self.stop_requested:
                return False
            time.sleep(1)
        return True

    def _actualizar_progreso(self, actual, total):
        self.progress_label.configure(text=f"{actual} / {total}")

    def _log(self, mensaje):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{time.strftime('%H:%M:%S')} {mensaje}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_status(self, mensaje):
        self.status_bar.configure(text=f"  {mensaje}")

    def run(self):
        self.root.mainloop()


def comprobar_envio():
    """Para el CI: 0 si el .exe trae todo lo que hace falta para mandar. No manda."""
    try:
        preparar()
    except Exception:
        return 1
    return 0


if __name__ == "__main__":
    if "--comprobar-envio" in sys.argv:
        sys.exit(comprobar_envio())
    app = WhatsAppBotGUI()
    app.run()
