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
    def create_widgets(self):
        # Encabezado con las acciones principales
        banner = ctk.CTkFrame(self, fg_color=theme.PAPER, corner_radius=0)
        banner.pack(fill="x")
        ctk.CTkLabel(banner, text="▪ ▚ LAIMI", font=theme.font(24, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(20, 30), pady=12)
        ctk.CTkLabel(banner, text="CONTROL DE IMPRESIONES", font=theme.font(22),
                     text_color=theme.TEXT).pack(side="left", pady=12)

        ctk.CTkButton(banner, text="🗑  Borrar", width=110, font=theme.font(13, "bold"),
                      fg_color=theme.DANGER, hover_color=theme.darken(theme.DANGER),
                      command=self.delete_selected_boleta).pack(side="right", padx=(6, 20))
        ctk.CTkButton(banner, text="🕘  Historial y demanda", width=180, font=theme.font(13, "bold"),
                      fg_color=theme.NEUTRAL, hover_color=theme.darken(theme.NEUTRAL),
                      command=self.open_historial_window).pack(side="right", padx=6)
        ctk.CTkButton(banner, text="📋  Orden de impresión", width=170, font=theme.font(13, "bold"),
                      fg_color=theme.PHASE_COLORS[2], hover_color=theme.darken(theme.PHASE_COLORS[2]),
                      command=self.open_plan_window).pack(side="right", padx=6)
        ctk.CTkButton(banner, text="⚙  Configuración", width=150, font=theme.font(13, "bold"),
                      fg_color=theme.NEUTRAL, hover_color=theme.darken(theme.NEUTRAL),
                      command=self.open_config_window).pack(side="right", padx=6)
        ctk.CTkButton(banner, text="⧉  Copiar", width=110, font=theme.font(13, "bold"),
                      fg_color=theme.PHASE_COLORS[0], hover_color=theme.darken(theme.PHASE_COLORS[0]),
                      command=self.copy_selected_boleta).pack(side="right", padx=6)
        ctk.CTkButton(banner, text="✚  Añadir", width=110, font=theme.font(13, "bold"),
                      fg_color=theme.SUCCESS, hover_color=theme.darken(theme.SUCCESS),
                      command=self.open_new_boleta_window).pack(side="right", padx=(6, 20))

        # Búsqueda
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=12, pady=(12, 4))

        ctk.CTkLabel(search_frame, text="Buscar por:", font=theme.font(12, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(0, 6))

        self.search_field = tk.StringVar(value=config.CAMPOS_BUSQUEDA[0])
        ctk.CTkOptionMenu(search_frame, variable=self.search_field, values=config.CAMPOS_BUSQUEDA,
                          width=130, font=theme.font(12)).pack(side="left")

        self.search_term = tk.StringVar()
        search_entry = ctk.CTkEntry(search_frame, textvariable=self.search_term, width=300, font=theme.font(12))
        search_entry.pack(side="left", padx=6, fill="x", expand=True)
        search_entry.bind("<Return>", lambda _event: self._search_boletas())

        ctk.CTkButton(search_frame, text="Buscar", width=90, command=self._search_boletas).pack(side="left", padx=(0, 6))
        ctk.CTkButton(search_frame, text="Limpiar", width=90, fg_color=theme.NEUTRAL,
                      hover_color=theme.darken(theme.NEUTRAL), command=self.show_all_boletas).pack(side="left")

        # Filtros por fase (cada botón con el color de su fase)
        filter_frame = ctk.CTkFrame(self, fg_color="transparent")
        filter_frame.pack(fill="x", padx=12, pady=4)
        ctk.CTkLabel(filter_frame, text="Filtrar por Fase:", font=theme.font(12, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(0, 8))
        # El filtro activo conserva su color completo y lleva "✔"; los demás se ven atenuados.
        self.filter_buttons = {}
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
        ctk.CTkButton(filter_frame, text="📊  Exportar reporte", width=150, height=30, font=theme.font(12, "bold"),
                      fg_color=theme.SUCCESS, hover_color=theme.darken(theme.SUCCESS),
                      command=self.exportar_reporte).pack(side="right")

        # Tabla
        self._style_treeview()
        tree_frame = ctk.CTkFrame(self, fg_color=theme.PAPER, corner_radius=6)
        tree_frame.pack(expand=True, fill="both", padx=12, pady=(6, 12))

        self.tree = ttk.Treeview(tree_frame, columns=('ID', 'Cuenta', 'Fecha', 'Fase', 'Uso'), show='headings')
        self.tree.heading('ID', text='ID Boleta')
        self.tree.heading('Cuenta', text='Cuenta')
        self.tree.heading('Fecha', text='Fecha Creación')
        self.tree.heading('Fase', text='Fase Actual')
        self.tree.heading('Uso', text='Tipo de Uso')
        self.tree.column('ID', width=80, anchor='center')
        self.tree.column('Cuenta', width=200)
        self.tree.column('Fecha', width=120, anchor='center')
        self.tree.column('Fase', width=200)
        self.tree.column('Uso', width=150)
        # Cada fila lleva un tinte suave del color de su fase.
        for fase, color in zip(config.FASES, theme.PHASE_COLORS):
            self.tree.tag_configure(fase, background=theme.lighten(color, 0.82))

        scrollbar = ctk.CTkScrollbar(tree_frame, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", expand=True, fill="both", padx=(6, 0), pady=6)
        scrollbar.pack(side="right", fill="y", pady=6)
        self.tree.bind("<Double-1>", self.on_double_click)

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

    def refresh_treeview(self, boletas):
        self.tree.delete(*self.tree.get_children())
        for row in boletas:
            values = (
                row.get('ID Boleta', ''),
                row.get('Cuenta', ''),
                row.get('F1_Fecha', ''),
                row.get('Fase Actual', ''),
                row.get('Uso', ''),
            )
            self.tree.insert('', 'end', values=values, tags=(str(row.get('Fase Actual', '')),))

    # --- Acciones de listado / búsqueda -----------------------------------
    def _search_boletas(self):
        field = self.search_field.get()
        term = self.search_term.get().strip()
        if not term:
            messagebox.showwarning("Búsqueda Vacía", "Por favor ingrese un término para buscar.")
            return
        self._set_active_filter(None)
        self.refresh_treeview(self._consultar(lambda: self.repo.search(field, term)))

    def show_all_boletas(self):
        self.search_term.set("")
        self._set_active_filter(self.FILTRO_TODOS)
        self.refresh_treeview(self._consultar(self.repo.all))

    def filter_boletas(self, fase):
        self._set_active_filter(fase)
        self.refresh_treeview(self._consultar(lambda: self.repo.filter_by_phase(fase)))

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
            button.configure(
                text=f"✔ {nombre}" if activo else nombre,
                fg_color=color if activo else theme.lighten(color, 0.6),
                text_color="white" if activo else theme.TEXT,
                font=theme.font(12, "bold") if activo else theme.font(12),
            )

    # --- Acciones sobre una boleta ----------------------------------------
    def open_new_boleta_window(self):
        BoletaForm(self)

    def copy_selected_boleta(self):
        """Nueva boleta con la Recepción de la seleccionada (usuario con varias impresiones)."""
        selected_item = self.tree.focus()
        if not selected_item:
            messagebox.showwarning("Sin selección", "Seleccione la boleta que desea copiar.")
            return
        BoletaForm(self, copiar_de=int(self.tree.item(selected_item, 'values')[0]))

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
        item_id = self.tree.focus()
        if not item_id:
            return
        item_values = self.tree.item(item_id, 'values')
        if not item_values:
            return
        BoletaForm(self, boleta_id=int(item_values[0]))

    def delete_selected_boleta(self):
        selected_item = self.tree.focus()
        if not selected_item:
            messagebox.showwarning("Sin selección", "Por favor, seleccione una boleta para borrar.")
            return
        boleta_id = int(self.tree.item(selected_item, 'values')[0])
        if not messagebox.askyesno(
            "Confirmar Borrado",
            f"¿Está seguro de que desea borrar permanentemente la boleta #{boleta_id}?",
        ):
            return
        try:
            borrada = self.repo.delete(boleta_id)
        except Exception as error:
            self._avisar_error_guardado(error)
            return
        if borrada:
            self.show_all_boletas()
            messagebox.showinfo("Éxito", f"La boleta #{boleta_id} ha sido borrada.")
        else:
            messagebox.showerror("Error", f"No se pudo encontrar la boleta #{boleta_id} para borrar.")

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
