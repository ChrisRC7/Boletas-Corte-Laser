"""Ventana «Historial y demanda»: dos pestañas de consulta (solo lectura).

- **Historial de impresiones**: cada vez que una pieza se puso en una
  impresora (`historial.impresiones`), con filtros por impresora, material,
  color y un texto (boleta, carné, usuario, pieza, operador o motivo). Doble
  clic abre la boleta.
- **Demanda de material**: por material y color (`demanda.calcular`), cuánto
  hay pendiente de imprimir, en impresión y lo consumido. Al elegir una fila se
  listan las boletas pendientes de ese filamento.

Los datos se leen al abrir y con «🔄 Actualizar».
"""

import tkinter as tk
from tkinter import ttk, messagebox

import customtkinter as ctk

from .. import demanda, historial
from ..repository import ErrorDatos
from . import theme

COLOR = theme.PHASE_COLORS[2]
TODOS = "Todos"


def _gramos(valor):
    return f"{valor:,.1f}" if valor else ""


class HistorialWindow(ctk.CTkToplevel):

    def __init__(self, parent_app, abrir_boleta=None):
        super().__init__(parent_app)
        self.parent_app = parent_app
        self.abrir_boleta = abrir_boleta
        self.registros = []
        self.impresiones = []
        self.demandas = []
        self.title("Historial de impresiones y demanda de material")
        self.geometry("1240x700")
        self.minsize(950, 520)
        self.configure(fg_color=theme.BG)

        self._construir()
        self.actualizar()
        self.after(200, self._al_frente)

    def _al_frente(self):
        if self.winfo_exists():
            self.lift()
            self.focus_force()

    # --- Construcción -------------------------------------------------------
    def _construir(self):
        encabezado = ctk.CTkFrame(self, fg_color=COLOR, corner_radius=0)
        encabezado.pack(fill="x")
        ctk.CTkLabel(encabezado, text="HISTORIAL Y DEMANDA", font=theme.font(16, "bold"),
                     text_color="white").pack(side="left", padx=16, pady=8)

        botones = ctk.CTkFrame(self, fg_color=theme.PAPER, corner_radius=0)
        botones.pack(side="bottom", fill="x")
        neutral = dict(fg_color=theme.NEUTRAL, hover_color=theme.darken(theme.NEUTRAL))
        ctk.CTkButton(botones, text="🔄  Actualizar", width=130, command=self.actualizar,
                      **neutral).pack(side="left", padx=12, pady=10)
        ctk.CTkButton(botones, text="Cerrar", width=100, command=self.destroy,
                      **neutral).pack(side="right", padx=12, pady=10)

        self.pestanas = ctk.CTkTabview(self, fg_color=theme.BG, segmented_button_selected_color=COLOR,
                                       segmented_button_selected_hover_color=theme.darken(COLOR))
        self.pestanas.pack(expand=True, fill="both", padx=8, pady=(4, 0))
        self._construir_historial(self.pestanas.add("Historial de impresiones"))
        self._construir_demanda(self.pestanas.add("Demanda de material"))

    @staticmethod
    def _tabla(parent, columnas, anchos, izquierda=(), height=None):
        marco = ctk.CTkFrame(parent, fg_color=theme.PAPER, corner_radius=6)
        tabla = ttk.Treeview(marco, columns=columnas, show='headings', height=height or 10)
        for columna, ancho in zip(columnas, anchos):
            tabla.heading(columna, text=columna)
            tabla.column(columna, width=ancho, minwidth=40, anchor='w' if columna in izquierda else 'center')
        tabla.tag_configure('par', background=theme.lighten(COLOR, 0.85))
        tabla.tag_configure('impar', background=theme.PAPER)
        barra = ctk.CTkScrollbar(marco, command=tabla.yview)
        tabla.configure(yscrollcommand=barra.set)
        tabla.pack(side="left", expand=True, fill="both", padx=(6, 0), pady=6)
        barra.pack(side="right", fill="y", pady=6)
        return marco, tabla

    def _construir_historial(self, pestana):
        filtros = ctk.CTkFrame(pestana, fg_color="transparent")
        filtros.pack(fill="x", pady=(0, 4))
        self.filtro_vars = {}
        self.filtro_menus = {}
        for clave, texto, ancho in (('impresora', "Impresora:", 90), ('material', "Material:", 130),
                                    ('color', "Color:", 130)):
            ctk.CTkLabel(filtros, text=texto, font=theme.font(12, "bold"),
                         text_color=theme.TEXT).pack(side="left", padx=(8, 4))
            var = tk.StringVar(value=TODOS)
            menu = ctk.CTkOptionMenu(filtros, variable=var, values=[TODOS], width=ancho, font=theme.font(12),
                                     dynamic_resizing=False, command=lambda _v: self._mostrar_historial())
            menu.pack(side="left")
            self.filtro_vars[clave], self.filtro_menus[clave] = var, menu
        ctk.CTkLabel(filtros, text="Buscar:", font=theme.font(12, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(12, 4))
        self.texto_var = tk.StringVar()
        entrada = ctk.CTkEntry(filtros, textvariable=self.texto_var, width=220, font=theme.font(12),
                               placeholder_text="Boleta, carné, usuario, motivo…")
        entrada.pack(side="left")
        self.texto_var.trace_add('write', lambda *_: self._mostrar_historial())
        ctk.CTkButton(filtros, text="Limpiar", width=80, fg_color=theme.NEUTRAL,
                      hover_color=theme.darken(theme.NEUTRAL), command=self._limpiar_filtros).pack(side="left", padx=6)
        self.historial_total = ctk.CTkLabel(filtros, text="", font=theme.font(12), text_color=theme.TEXT)
        self.historial_total.pack(side="right", padx=8)

        columnas = ('Fecha', 'Hora', 'Boleta', 'Impresora', 'Material', 'Color', 'Gramos', 'Tiempo',
                    'Operador', 'Usuario', 'Carné', 'Resultado', 'Motivo de reimpresión')
        anchos = (85, 75, 55, 115, 80, 90, 65, 60, 100, 140, 75, 95, 200)
        marco, self.tabla_historial = self._tabla(
            pestana, columnas, anchos, izquierda=('Impresora', 'Operador', 'Usuario', 'Motivo de reimpresión'))
        marco.pack(expand=True, fill="both")
        self.tabla_historial.tag_configure('reimpresa', foreground=theme.ACCENT_RED)
        self.tabla_historial.bind("<Double-1>", self._abrir_desde_historial)

    def _construir_demanda(self, pestana):
        ctk.CTkLabel(
            pestana, font=theme.font(11), text_color=theme.HINT, anchor="w", justify="left",
            text=(f"Pendiente = aún no se ha puesto a imprimir (sin canceladas; las reimpresiones vuelven a contar). "
                  f"Consumido = gramos de todas las impresiones del historial; «{demanda.DIAS_RECIENTES} días» = "
                  "las puestas en ese periodo. Seleccione una fila para ver sus boletas pendientes."),
            wraplength=1150).pack(fill="x", padx=8, pady=(0, 4))

        columnas = ('Material', 'Color', 'Disponible', 'Boletas pendientes', 'Gramos pendientes', 'Rollos',
                    'Sin gramos', 'En impresión', f'Consumido {demanda.DIAS_RECIENTES} días', 'Consumido total',
                    'Impresiones')
        anchos = (100, 105, 80, 130, 130, 60, 80, 95, 130, 115, 85)
        marco, self.tabla_demanda = self._tabla(pestana, columnas, anchos, izquierda=('Material', 'Color'))
        marco.pack(expand=True, fill="both")
        self.tabla_demanda.tag_configure('agotado', foreground=theme.ACCENT_RED)
        self.tabla_demanda.bind("<<TreeviewSelect>>", lambda _e: self._mostrar_detalle_demanda())

        ctk.CTkLabel(pestana, text="BOLETAS PENDIENTES DEL FILAMENTO SELECCIONADO", font=theme.font(12, "bold"),
                     text_color=theme.TEXT, anchor="w").pack(fill="x", padx=8, pady=(6, 0))
        columnas = ('Boleta', 'Fase', 'Usuario', 'Gramos', 'Tiempo', 'Uso')
        anchos = (60, 190, 230, 80, 70, 200)
        marco, self.tabla_detalle = self._tabla(pestana, columnas, anchos, izquierda=('Fase', 'Usuario', 'Uso'),
                                                height=6)
        marco.pack(fill="x")
        self.tabla_detalle.bind("<Double-1>", self._abrir_desde_detalle)

    # --- Datos -----------------------------------------------------------------
    def actualizar(self):
        try:
            self.registros = self.parent_app.repo.registros()
        except ErrorDatos as error:
            messagebox.showerror("Base de datos", str(error), parent=self)
            return
        self.impresiones = historial.impresiones(self.registros)
        self.demandas = demanda.calcular(self.registros)
        for clave, menu in self.filtro_menus.items():
            opciones = [TODOS] + historial.valores(self.impresiones, clave)
            menu.configure(values=opciones)
            if self.filtro_vars[clave].get() not in opciones:
                self.filtro_vars[clave].set(TODOS)
        self._mostrar_historial()
        self._mostrar_demanda()

    def _limpiar_filtros(self):
        for var in self.filtro_vars.values():
            var.set(TODOS)
        self.texto_var.set("")  # Vuelve a mostrar el historial (trace).

    def _filtro(self, clave):
        valor = self.filtro_vars[clave].get()
        return None if valor == TODOS else valor

    def _mostrar_historial(self):
        lista = historial.filtrar(self.impresiones, impresora=self._filtro('impresora'),
                                  material=self._filtro('material'), color=self._filtro('color'),
                                  texto=self.texto_var.get())
        tabla = self.tabla_historial
        tabla.delete(*tabla.get_children())
        for n, i in enumerate(lista):
            etiquetas = ('par' if n % 2 == 0 else 'impar',)
            if i.resultado == historial.REIMPRESA:
                etiquetas += ('reimpresa',)
            impresora = f"{i.impresora} · {i.tipo_impresora}" if i.tipo_impresora else i.impresora
            tabla.insert('', 'end', tags=etiquetas, values=(
                i.fecha, i.hora, i.boleta, impresora, i.material, i.color, _gramos(i.gramos), i.tiempo,
                i.operador, i.usuario, i.carne, i.resultado, i.motivo))
        gramos = sum(i.gramos or 0 for i in lista)
        self.historial_total.configure(text=f"{len(lista)} impresiones · {gramos:,.1f} g")

    def _mostrar_demanda(self):
        tabla = self.tabla_demanda
        tabla.delete(*tabla.get_children())
        for n, d in enumerate(self.demandas):
            etiquetas = ('par' if n % 2 == 0 else 'impar',)
            disponible = {True: "Sí", False: "Agotado", None: "—"}[d.disponible]
            if d.disponible is False and d.pendientes:
                etiquetas += ('agotado',)
            tabla.insert('', 'end', iid=str(n), tags=etiquetas, values=(
                d.material, d.color, disponible, len(d.pendientes) or "", _gramos(d.gramos_pendientes),
                d.rollos or "", d.sin_gramos or "", len(d.en_impresion) or "",
                _gramos(d.consumido_reciente), _gramos(d.consumido), d.impresiones or ""))
        self.tabla_detalle.delete(*self.tabla_detalle.get_children())

    def _mostrar_detalle_demanda(self):
        tabla = self.tabla_detalle
        tabla.delete(*tabla.get_children())
        seleccion = self.tabla_demanda.selection()
        if not seleccion:
            return
        d = self.demandas[int(seleccion[0])]
        por_numero = {int(r.get('ID Boleta') or 0): r for r in self.registros}
        for n, numero in enumerate(d.pendientes):
            r = por_numero.get(numero, {})
            tabla.insert('', 'end', tags=('par' if n % 2 == 0 else 'impar',), values=(
                numero, r.get('Fase Actual', ''), r.get('Nombre_Usuario', '') or r.get('Cuenta', ''),
                r.get('Uso_Material_g', ''), r.get('Tiempo_Impresion_HHMM', ''), r.get('Uso', '')))

    # --- Abrir boletas -----------------------------------------------------------
    def _abrir(self, tabla):
        item = tabla.focus()
        if item and self.abrir_boleta:
            valores = tabla.item(item, 'values')
            if valores:
                self.abrir_boleta(int(valores[0]))

    def _abrir_desde_historial(self, _event):
        item = self.tabla_historial.focus()
        if item and self.abrir_boleta:
            self.abrir_boleta(int(self.tabla_historial.item(item, 'values')[2]))

    def _abrir_desde_detalle(self, _event):
        self._abrir(self.tabla_detalle)
