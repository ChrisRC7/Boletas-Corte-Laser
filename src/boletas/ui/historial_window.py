"""Ventana «Historial y demanda»: dos pestañas de consulta (solo lectura).

- **Historial de impresiones**: cada vez que una pieza se puso en una
  impresora (`historial.impresiones`), con filtros por impresora, material,
  color y un texto (boleta, carné, usuario, pieza, operador o motivo). Doble
  clic o «Abrir boleta» abre la boleta elegida.
- **Demanda de material**: por material y color (`demanda.calcular`), cuánto
  hay pendiente de imprimir, en impresión y lo consumido. Al elegir una fila se
  listan las boletas pendientes de ese filamento (que también se pueden abrir).

Los datos se leen al abrir y con «🔄 Actualizar».
"""

import tkinter as tk
from tkinter import ttk, messagebox

import customtkinter as ctk

from .. import demanda, historial
from ..repository import ErrorDatos
from . import theme
from .componentes import AvisoVacio, ajustar_a_pantalla, barra_botones, barras_desplazamiento, encabezado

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
        ajustar_a_pantalla(self, 1240, 700, min_ancho=950, min_alto=480)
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
        encabezado(self, "HISTORIAL Y DEMANDA", COLOR)

        # Abajo: Actualizar a la izquierda; Cerrar y la acción principal (Abrir boleta) a la derecha.
        botones = barra_botones(self)
        secundario = theme.boton_secundario()
        ctk.CTkButton(botones, text="🔄  Actualizar", width=130, command=self.actualizar,
                      **secundario).pack(side="left", padx=12, pady=10)
        ctk.CTkLabel(botones, text="Elija una fila y pulse «Abrir boleta» (o haga doble clic).",
                     font=theme.font(12), text_color=theme.HINT).pack(side="left", padx=8)
        self.abrir_button = ctk.CTkButton(botones, text="Abrir boleta", width=130, font=theme.font(12, "bold"),
                                          command=self._abrir_seleccionada, **theme.boton_primario(theme.INK))
        self.abrir_button.pack(side="right", padx=(6, 12), pady=10)
        ctk.CTkButton(botones, text="Cerrar", width=100, command=self.destroy,
                      **secundario).pack(side="right", padx=6, pady=10)

        self.pestanas = ctk.CTkTabview(self, fg_color=theme.BG, segmented_button_selected_color=COLOR,
                                       segmented_button_selected_hover_color=theme.darken(COLOR),
                                       command=self._actualizar_boton_abrir)
        self.pestanas.pack(expand=True, fill="both", padx=8, pady=(4, 0))
        self._construir_historial(self.pestanas.add("Historial de impresiones"))
        self._construir_demanda(self.pestanas.add("Demanda de material"))
        self._actualizar_boton_abrir()

    @staticmethod
    def _tabla(parent, columnas, anchos, izquierda=(), height=None):
        marco = ctk.CTkFrame(parent, fg_color=theme.PAPER, corner_radius=6)
        tabla = ttk.Treeview(marco, columns=columnas, show='headings', height=height or 10)
        for columna, ancho in zip(columnas, anchos):
            tabla.heading(columna, text=columna)
            tabla.column(columna, width=ancho, minwidth=40, anchor='w' if columna in izquierda else 'center')
        tabla.tag_configure('par', background=theme.lighten(COLOR, 0.85))
        tabla.tag_configure('impar', background=theme.PAPER)
        barras_desplazamiento(marco, tabla)
        tabla.pack(side="left", expand=True, fill="both", padx=(6, 0), pady=6)
        tabla.aviso_vacio = AvisoVacio(marco)
        return marco, tabla

    def _construir_historial(self, pestana):
        filtros = ctk.CTkFrame(pestana, fg_color="transparent")
        filtros.pack(fill="x", pady=(0, 4))
        self.filtro_vars = {}
        self.filtro_menus = {}
        for clave, texto, ancho in (('impresora', "Impresora", 90), ('material', "Material", 130),
                                    ('color', "Color", 130)):
            ctk.CTkLabel(filtros, text=texto, font=theme.font(12, "bold"),
                         text_color=theme.TEXT).pack(side="left", padx=(8, 4))
            var = tk.StringVar(value=TODOS)
            menu = ctk.CTkOptionMenu(filtros, variable=var, values=[TODOS], width=ancho, font=theme.font(12),
                                     dynamic_resizing=False, command=lambda _v: self._mostrar_historial())
            menu.pack(side="left")
            self.filtro_vars[clave], self.filtro_menus[clave] = var, menu
        ctk.CTkLabel(filtros, text="Buscar", font=theme.font(12, "bold"),
                     text_color=theme.TEXT).pack(side="left", padx=(12, 4))
        self.texto_var = tk.StringVar()
        entrada = ctk.CTkEntry(filtros, textvariable=self.texto_var, width=220, font=theme.font(12),
                               placeholder_text="Boleta, carné, usuario, motivo…")
        entrada.pack(side="left")
        self.texto_var.trace_add('write', lambda *_: self._mostrar_historial())
        ctk.CTkButton(filtros, text="✕  Quitar filtros", width=120, command=self._limpiar_filtros,
                      **theme.boton_secundario()).pack(side="left", padx=6)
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
        self.tabla_historial.bind("<<TreeviewSelect>>", lambda _e: self._actualizar_boton_abrir())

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
        self.tabla_detalle.bind("<<TreeviewSelect>>", lambda _e: self._actualizar_boton_abrir())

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
        if not self.impresiones:
            aviso = ("Todavía no hay impresiones registradas.\n"
                     "Aparecen aquí cuando a una boleta se le elige impresora en la Fase 3.")
        else:
            aviso = "Ninguna impresión coincide con los filtros.\nPulse «✕ Quitar filtros» para ver todas."
        tabla.aviso_vacio.actualizar(not lista, aviso)
        self._actualizar_boton_abrir()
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
        tabla.aviso_vacio.actualizar(not self.demandas, "Todavía no hay material pendiente ni consumido.")
        self.tabla_detalle.delete(*self.tabla_detalle.get_children())
        self._actualizar_boton_abrir()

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
        self._actualizar_boton_abrir()

    # --- Abrir boletas -----------------------------------------------------------
    def _boleta_elegida(self):
        """Número de la boleta elegida en la pestaña visible (o None).

        En el historial la boleta es la 3.ª columna; en la demanda, la 1.ª de
        la lista de boletas pendientes del filamento.
        """
        if self.pestanas.get() == "Historial de impresiones":
            tabla, columna = self.tabla_historial, 2
        else:
            tabla, columna = self.tabla_detalle, 0
        seleccion = tabla.selection()
        if not seleccion:
            return None
        valores = tabla.item(seleccion[0], 'values')
        try:
            return int(valores[columna])
        except (IndexError, ValueError):
            return None

    def _actualizar_boton_abrir(self):
        theme.activar_primario(self.abrir_button, bool(self.abrir_boleta) and self._boleta_elegida() is not None)

    def _abrir_seleccionada(self):
        numero = self._boleta_elegida()
        if numero is not None and self.abrir_boleta:
            self.abrir_boleta(numero)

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
