"""Ventana principal: listado, búsqueda, filtros y acciones sobre boletas.

Esta clase es el "controlador" de la interfaz: reacciona a los botones y delega
el acceso a datos en `BoletaRepository` y la edición en `BoletaForm`. No conoce
detalles de la base de datos. También abre la Configuración, el Orden de
impresión del día, el Historial de impresiones y demanda de material, y exporta
el reporte en Excel.
"""

import os
import sys
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, ttk, messagebox

import customtkinter as ctk

from .. import ajustes, config, reporte
from ..directorio_ad import DirectorioAD
from ..planificador import PlanificadorService
from ..repository import BoletaRepository, ErrorDatos
from ..services import UsuarioService
from . import theme
from .boleta_form import BoletaForm
from .config_window import ConfigWindow
from .historial_window import HistorialWindow
from .menu_boton import MenuBoton, crear_menu, mostrar_menu
from .plan_window import PlanWindow


class App(ctk.CTk):
    """Ventana principal de la aplicación de Control de Impresiones."""

    FILTRO_TODOS = "Todos"

    def __init__(self):
        theme.setup()
        super().__init__()
        self.title("LAIMI - Control de Impresiones")
        self.geometry("1200x650")
        self.configure(fg_color=theme.BG)

        # Los ajustes guardados desde la interfaz se aplican antes de usar config.
        error_ajustes = ajustes.cargar()

        self.repo = BoletaRepository()
        try:
            self.repo.load()
        except ErrorDatos as error:
            # Sin datos no se puede trabajar (y no se debe crear una base vacía
            # encima): se avisa y se cierra, en vez de fallar sin mensaje.
            self.withdraw()
            messagebox.showerror("No se pudieron abrir los datos", f"{error}\n\nLa aplicación se cerrará.")
            self.destroy()
            raise SystemExit(1) from None
        self.usuarios = UsuarioService(self.repo, DirectorioAD())

        self.create_widgets()
        self.show_all_boletas()
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        if error_ajustes:
            self.after(300, lambda: messagebox.showwarning("Configuración", error_ajustes))
        if self.repo.importadas is not None:
            self.after(400, lambda: messagebox.showinfo(
                "Datos importados",
                f"Se importaron {self.repo.importadas} boletas de '{self.repo.excel_file}' a la base de "
                f"datos '{self.repo.db_file}'.\n\nDesde ahora los datos se guardan en la base de datos. "
                "El Excel ya no se usa: consérvelo como respaldo."))

    # --- Ciclo de vida ----------------------------------------------------
    def on_closing(self):
        # Cada cambio ya se guardó en la base de datos en el momento: no hay nada pendiente.
        self.destroy()

    def _avisar_error_guardado(self, error, parent=None):
        """Traduce un error al escribir la base de datos a un mensaje para el usuario."""
        texto = str(error) if isinstance(error, ErrorDatos) else f"Ocurrió un error al guardar: {error}"
        messagebox.showerror("No se guardó", texto + "\n\nEl cambio no se aplicó.",
                             parent=parent or self)

    # --- Construcción de la interfaz --------------------------------------
    # Distribución (de arriba abajo):
    #   encabezado   -> LAIMI · [Herramientas ▾] [✚ Nueva boleta]  (única acción principal)
    #   búsqueda     -> campo + texto + Buscar / ✕
    #   filtros      -> una "pastilla" por fase con su cantidad de boletas
    #   tabla        -> las boletas (doble clic, Enter o clic derecho para actuar)
    #   barra inferior -> qué boleta está seleccionada y qué se puede hacer con ella
    def create_widgets(self):
        self._build_encabezado()
        self._build_busqueda()
        self._build_filtros()
        self._build_barra_seleccion()  # Se empaca abajo antes que la tabla, que llena el resto.
        self._build_tabla()

        # Atajos de teclado para las acciones más usadas (también con Bloq Mayús).
        for tecla in ("n", "N"):
            self.bind(f"<Control-{tecla}>", lambda _e: self.open_new_boleta_window())
        for tecla in ("f", "F"):
            self.bind(f"<Control-{tecla}>", lambda _e: self.search_entry.focus_set())

    def _build_encabezado(self):
        banner = ctk.CTkFrame(self, fg_color=theme.PAPER, corner_radius=0)
        banner.pack(fill="x")
        ctk.CTkLabel(banner, text="▪ ▚ LAIMI", font=theme.font(24, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(20, 30), pady=12)
        ctk.CTkLabel(banner, text="CONTROL DE IMPRESIONES", font=theme.font(22),
                     text_color=theme.TEXT).pack(side="left", pady=12)

        # Una sola acción principal a la vista; lo de uso ocasional va agrupado en
        # «Herramientas». No hay opción de borrar boletas: así no se pierde ninguna.
        ctk.CTkButton(banner, text="✚  Nueva boleta", width=150, height=36, font=theme.font(13, "bold"),
                      command=self.open_new_boleta_window, **theme.boton_primario()).pack(
            side="right", padx=(6, 20), pady=12)
        MenuBoton(banner, "Herramientas", [
            ("📋  Orden de impresión del día", self.open_plan_window),
            ("🕘  Historial y demanda de material", self.open_historial_window),
            ("📊  Exportar reporte a Excel…", self.exportar_reporte),
            None,
            ("⚙  Configuración…", self.open_config_window),
        ], width=150, height=36, font=theme.font(13), **theme.boton_secundario()).pack(side="right", padx=6)

    def _build_busqueda(self):
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=12, pady=(12, 4))

        ctk.CTkLabel(search_frame, text="Buscar por", font=theme.font(12, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(0, 6))

        self.search_field = tk.StringVar(value=config.CAMPOS_BUSQUEDA[0])
        ctk.CTkOptionMenu(search_frame, variable=self.search_field, values=config.CAMPOS_BUSQUEDA,
                          width=130, font=theme.font(12), fg_color=theme.INK,
                          button_color=theme.darken(theme.INK, 0.1),
                          button_hover_color=theme.darken(theme.INK, 0.3),
                          command=lambda _campo: self._actualizar_ayuda_busqueda()).pack(side="left")

        self.search_entry = ctk.CTkEntry(search_frame, width=300,
                                         font=theme.font(12), border_color=theme.BORDER)
        self._actualizar_ayuda_busqueda()
        self.search_entry.pack(side="left", padx=6, fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda _event: self._search_boletas())
        self.search_entry.bind("<Escape>", lambda _event: self.show_all_boletas())

        ctk.CTkButton(search_frame, text="Buscar", width=90, command=self._search_boletas,
                      **theme.boton_primario(theme.INK)).pack(side="left", padx=(0, 6))
        ctk.CTkButton(search_frame, text="✕  Quitar búsqueda", width=140, command=self.show_all_boletas,
                      **theme.boton_secundario()).pack(side="left")

    def _build_filtros(self):
        filter_frame = ctk.CTkFrame(self, fg_color="transparent")
        filter_frame.pack(fill="x", padx=12, pady=4)
        ctk.CTkLabel(filter_frame, text="Ver fase", font=theme.font(12, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(0, 8))
        # El filtro activo conserva su color completo y lleva "✔"; los demás se ven atenuados.
        # Cada pastilla muestra cuántas boletas hay en esa fase.
        self.filter_buttons = {}
        self._conteos = {}
        opciones = [(self.FILTRO_TODOS, theme.NEUTRAL)] + list(zip(config.FASES, theme.PHASE_COLORS))
        for fase, color in opciones:
            if fase == self.FILTRO_TODOS:
                command = self.show_all_boletas
            else:
                command = lambda f=fase: self.filter_boletas(f)
            button = ctk.CTkButton(
                filter_frame, text=fase, width=0, height=30, font=theme.font(12),
                fg_color=color, hover_color=theme.darken(color), command=command,
            )
            button.pack(side="left", padx=2)
            self.filter_buttons[fase] = (button, color)

    def _build_tabla(self):
        self._style_treeview()
        tree_frame = ctk.CTkFrame(self, fg_color=theme.PAPER, corner_radius=6)
        tree_frame.pack(expand=True, fill="both", padx=12, pady=(6, 0))

        # El ID va siempre primero: las acciones lo leen de values[0].
        columnas = (('ID', 'Boleta', 70, 'center'), ('Usuario', 'Usuario', 230, 'w'),
                    ('Cuenta', 'Cuenta', 150, 'w'), ('Fecha', 'Recibida', 110, 'center'),
                    ('Fase', 'Fase actual', 190, 'w'), ('Uso', 'Tipo de uso', 190, 'w'))
        self.tree = ttk.Treeview(tree_frame, columns=[c[0] for c in columnas], show='headings',
                                 selectmode='browse')
        for clave, titulo, ancho, alineacion in columnas:
            self.tree.heading(clave, text=titulo)
            self.tree.column(clave, width=ancho, anchor=alineacion)
        # Cada fila lleva un tinte suave del color de su fase.
        for fase, color in zip(config.FASES, theme.PHASE_COLORS):
            self.tree.tag_configure(fase, background=theme.lighten(color, 0.82))

        scrollbar = ctk.CTkScrollbar(tree_frame, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", expand=True, fill="both", padx=(6, 0), pady=6)
        scrollbar.pack(side="right", fill="y", pady=6)

        # Mensaje cuando no hay boletas que mostrar (se coloca encima de la tabla).
        self.vacio_label = ctk.CTkLabel(tree_frame, text="", font=theme.font(13), text_color=theme.HINT,
                                        fg_color=theme.PAPER, justify="center")

        self.tree.bind("<Double-1>", self.on_double_click)
        self.tree.bind("<Return>", self.on_double_click)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._actualizar_seleccion())
        self.tree.bind("<Button-3>", self._menu_fila)
        self.menu_fila = crear_menu(self, [
            ("Abrir boleta", self.abrir_seleccionada),
            ("Nueva boleta con los datos de esta…", self.copy_selected_boleta),
        ])

    def _build_barra_seleccion(self):
        """Barra inferior: qué boleta está elegida y las acciones que se pueden hacer con ella."""
        barra = ctk.CTkFrame(self, fg_color=theme.PAPER, corner_radius=0)
        barra.pack(side="bottom", fill="x", pady=(8, 0))
        self.total_label = ctk.CTkLabel(barra, text="", font=theme.font(12), text_color=theme.HINT)
        self.total_label.pack(side="left", padx=(20, 0), pady=10)

        self.abrir_button = ctk.CTkButton(barra, text="Abrir boleta", width=130, font=theme.font(12, "bold"),
                                          command=self.abrir_seleccionada, **theme.boton_primario(theme.INK))
        self.abrir_button.pack(side="right", padx=(6, 20), pady=10)
        self.copiar_button = ctk.CTkButton(barra, text="⧉  Nueva boleta con estos datos", width=220,
                                           font=theme.font(12), command=self.copy_selected_boleta,
                                           **theme.boton_secundario())
        self.copiar_button.pack(side="right", padx=6, pady=10)
        self.seleccion_label = ctk.CTkLabel(barra, text="", font=theme.font(12, "bold"), text_color=theme.TEXT)
        self.seleccion_label.pack(side="right", padx=12, pady=10)

    def _style_treeview(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background=theme.PAPER, fieldbackground=theme.PAPER,
                        foreground=theme.TEXT, rowheight=28, borderwidth=0,
                        font=(theme.FONT_FAMILY, 10))
        style.configure("Treeview.Heading", background=theme.PHASE_COLORS[0], foreground="white",
                        relief="flat", font=(theme.FONT_FAMILY, 10, "bold"), padding=6)
        style.map("Treeview.Heading", background=[("active", theme.darken(theme.PHASE_COLORS[0]))])
        style.map("Treeview", background=[("selected", "#1F3B63")], foreground=[("selected", "white")])

    def refresh_treeview(self, boletas, vacio="No hay boletas."):
        """Llena la tabla; si no hay filas, muestra `vacio` en su lugar."""
        self.tree.delete(*self.tree.get_children())
        for row in boletas:
            values = (
                row.get('ID Boleta', ''),
                row.get('Nombre_Usuario', ''),
                row.get('Cuenta', ''),
                row.get('F1_Fecha', ''),
                row.get('Fase Actual', ''),
                row.get('Uso', ''),
            )
            self.tree.insert('', 'end', values=values, tags=(str(row.get('Fase Actual', '')),))
        if boletas:
            self.vacio_label.place_forget()
        else:
            self.vacio_label.configure(text=vacio)
            self.vacio_label.place(relx=0.5, rely=0.4, anchor="center")
        cantidad = len(boletas)
        self.total_label.configure(text=f"{cantidad} boleta{'s' if cantidad != 1 else ''} en la lista. "
                                        "Doble clic en una fila para abrirla.")
        self._actualizar_seleccion()

    # --- Acciones de listado / búsqueda -----------------------------------
    def _search_boletas(self):
        field = self.search_field.get()
        term = self.search_entry.get().strip()
        if not term:
            # Buscar sin texto equivale a ver todas (sin ventana de aviso).
            self.show_all_boletas()
            return
        self._set_active_filter(None)
        self.refresh_treeview(self._consultar(lambda: self.repo.search(field, term)),
                              vacio=f"Ninguna boleta coincide con «{term}» en {field}.\n"
                                    "Revise el texto o elija otro campo en «Buscar por».")

    def show_all_boletas(self):
        self._limpiar_busqueda()
        boletas = self._consultar(self.repo.all)
        self._actualizar_conteos(boletas)
        self._set_active_filter(self.FILTRO_TODOS)
        self.refresh_treeview(boletas, vacio="Todavía no hay boletas.\nPulse «✚ Nueva boleta» para registrar la primera.")

    def _actualizar_ayuda_busqueda(self):
        """El texto de ayuda del cuadro de búsqueda dice qué se espera según el campo elegido."""
        self.search_entry.configure(
            placeholder_text=f"Escriba lo que busca en «{self.search_field.get()}» y pulse Enter")

    def _limpiar_busqueda(self):
        """Vacía el texto de búsqueda (CTkEntry vuelve a mostrar la ayuda si no tiene el foco)."""
        if self.search_entry.get():
            self.search_entry.delete(0, "end")

    def filter_boletas(self, fase):
        self._set_active_filter(fase)
        self.refresh_treeview(self._consultar(lambda: self.repo.filter_by_phase(fase)),
                              vacio=f"No hay boletas en «{fase}».")

    def _actualizar_conteos(self, boletas):
        """Cuántas boletas hay en cada fase (se muestra en las pastillas del filtro)."""
        self._conteos = {fase: 0 for fase in config.FASES}
        for boleta in boletas:
            fase = str(boleta.get('Fase Actual', ''))
            if fase in self._conteos:
                self._conteos[fase] += 1
        self._conteos[self.FILTRO_TODOS] = len(boletas)

    def _consultar(self, consulta):
        """Ejecuta una consulta de boletas; si la base de datos falla, avisa y devuelve []."""
        try:
            return consulta()
        except ErrorDatos as error:
            messagebox.showerror("Base de datos", str(error))
            return []

    def _set_active_filter(self, fase):
        """Resalta el botón del filtro activo (None = ninguno, p. ej. tras una búsqueda)."""
        for nombre, (button, color) in self.filter_buttons.items():
            activo = nombre == fase
            texto = f"{nombre}  ({self._conteos.get(nombre, 0)})"
            button.configure(
                text=f"✔ {texto}" if activo else texto,
                fg_color=color if activo else theme.lighten(color, 0.6),
                text_color="white" if activo else theme.TEXT,
                font=theme.font(12, "bold") if activo else theme.font(12),
            )

    # --- Acciones sobre una boleta ----------------------------------------
    def open_new_boleta_window(self):
        BoletaForm(self)

    def _id_seleccionado(self):
        """ID de la boleta elegida en la tabla (o None)."""
        seleccion = self.tree.selection()
        if not seleccion:
            return None
        valores = self.tree.item(seleccion[0], 'values')
        return int(valores[0]) if valores else None

    def _actualizar_seleccion(self):
        """Habilita las acciones de la barra inferior solo si hay una boleta elegida."""
        boleta_id = self._id_seleccionado()
        estado = "normal" if boleta_id is not None else "disabled"
        # CTkButton no atenúa el relleno al deshabilitarse: se hace aquí para que se note.
        self.abrir_button.configure(state=estado, fg_color=theme.INK if boleta_id is not None
                                    else theme.lighten(theme.INK, 0.65))
        self.copiar_button.configure(state=estado)
        if boleta_id is None:
            self.seleccion_label.configure(text="Elija una boleta de la lista", text_color=theme.HINT)
            return
        nombre = self.tree.item(self.tree.selection()[0], 'values')[1]
        texto = f"Boleta {boleta_id}" + (f":  {nombre}" if nombre else "")
        self.seleccion_label.configure(text=texto, text_color=theme.TEXT)

    def _menu_fila(self, event):
        """Clic derecho en una fila: la selecciona y muestra sus acciones."""
        fila = self.tree.identify_row(event.y)
        if not fila:
            return
        self.tree.selection_set(fila)
        self.tree.focus(fila)
        mostrar_menu(self.menu_fila, event.x_root, event.y_root)

    def abrir_seleccionada(self):
        boleta_id = self._id_seleccionado()
        if boleta_id is not None:
            BoletaForm(self, boleta_id=boleta_id)

    def copy_selected_boleta(self):
        """Nueva boleta con la Recepción de la seleccionada (usuario con varias impresiones)."""
        boleta_id = self._id_seleccionado()
        if boleta_id is None:
            messagebox.showwarning("Sin selección", "Elija en la lista la boleta cuyos datos quiere copiar.")
            return
        BoletaForm(self, copiar_de=boleta_id)

    def open_config_window(self):
        ConfigWindow(self, al_guardar=self.show_all_boletas)

    def open_historial_window(self):
        HistorialWindow(self, abrir_boleta=lambda numero: BoletaForm(self, boleta_id=numero))

    def open_plan_window(self):
        PlanWindow(self, PlanificadorService(self.repo))

    def exportar_reporte(self):
        """Genera el reporte en Excel (resumen, gráficos y detalle) donde elija el operador."""
        ahora = datetime.now()
        ruta = filedialog.asksaveasfilename(
            parent=self, title="Guardar reporte", defaultextension=".xlsx",
            initialfile=f"Reporte_impresiones_{ahora.strftime('%Y-%m-%d')}.xlsx",
            filetypes=[("Libro de Excel", "*.xlsx")])
        if not ruta:
            return
        try:
            reporte.generar(self.repo.registros(), ruta, generado=ahora)
        except ErrorDatos as error:
            messagebox.showerror("Reporte", str(error))
            return
        except PermissionError:
            messagebox.showerror("Reporte", f"No se pudo escribir '{ruta}'.\n"
                                            "Si ese archivo está abierto en Excel, ciérrelo y vuelva a intentarlo.")
            return
        except OSError as error:
            messagebox.showerror("Reporte", f"No se pudo guardar el reporte: {error}")
            return
        if sys.platform == "win32" and messagebox.askyesno(
                "Reporte", f"Reporte guardado en:\n{ruta}\n\n¿Abrirlo ahora?"):
            try:
                os.startfile(ruta)
            except OSError as error:
                messagebox.showerror("Reporte", f"No se pudo abrir el reporte: {error}")
        elif sys.platform != "win32":
            messagebox.showinfo("Reporte", f"Reporte guardado en:\n{ruta}")

    def on_double_click(self, event):
        # Doble clic en el encabezado de la tabla (no en una fila) no abre nada.
        if event.type == tk.EventType.ButtonPress and not self.tree.identify_row(event.y):
            return
        self.abrir_seleccionada()

    # --- API usada por BoletaForm -----------------------------------------
    def get_next_id(self):
        return self.repo.get_next_id()

    def numero_impresion(self, carne, boleta_id):
        return self.repo.numero_impresion(carne, boleta_id)

    def get_boleta_by_id(self, boleta_id):
        return self.repo.get_by_id(boleta_id)

    def add_new_record(self, record_dict, parent=None):
        """Añade y guarda una boleta. Devuelve True si quedó guardada."""
        try:
            self.repo.add(record_dict)
        except Exception as error:
            self._avisar_error_guardado(error, parent)
            return False
        self.show_all_boletas()
        return True

    def update_record(self, boleta_id, form_data, parent=None):
        """Actualiza y guarda una boleta. Devuelve True si quedó guardada."""
        try:
            encontrada = self.repo.update(boleta_id, form_data)
        except Exception as error:
            self._avisar_error_guardado(error, parent)
            return False
        if not encontrada:
            messagebox.showerror("Error", f"No se encontró la boleta #{boleta_id} para actualizarla.",
                                 parent=parent or self)
            return False
        self.show_all_boletas()
        return True
