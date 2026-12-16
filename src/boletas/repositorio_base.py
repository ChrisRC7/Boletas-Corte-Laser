"""Consultas comunes a los repositorios de boletas (local y remoto), sin UI.

Hay dos formas de guardar las boletas:

- `repository.BoletaRepository`: archivo SQLite en esta PC (o carpeta compartida).
- `repositorio_remoto.RepositorioRemoto`: el servidor de la Jetson
  (`servidor.py`), que es el único que toca la base de datos.

Ambos heredan de `RepositorioBase`, que arma las consultas *derivadas*
(búsqueda, orden por prioridad, datos del usuario) a partir de unas pocas
operaciones básicas. Estas consultas se hacen siempre en la PC que las pide,
porque dependen de las opciones editables de esa PC (`config.USOS`...).

Se mantiene compatible con Python 3.6: el servidor de la Jetson importa este
módulo.
"""

import hashlib
import json
from datetime import datetime

from . import catalogo, config
from .fechas import leer_fecha_hora

ID = 'ID Boleta'


class ErrorDatos(Exception):
    """No se pudo leer o escribir la base de datos. El mensaje es apto para mostrarse."""


class SinConexion(ErrorDatos):
    """El servidor no responde (apagado, sin red...). Los demás errores sí son respuestas suyas."""


class ContrasenaRechazada(ErrorDatos):
    """El servidor rechazó la contraseña de la configuración compartida."""


class BoletaCambiada(ErrorDatos):
    """Otra PC guardó la boleta después de que se abrió aquí (ver `RepositorioBase.update`)."""


class RepositorioBase:
    """Interfaz pública de los repositorios. Las subclases implementan las operaciones básicas."""

    # Boletas importadas del Excel anterior en este arranque (None = no hubo importación).
    importadas = None
    # Texto que identifica dónde están los datos (ruta del archivo o dirección del servidor).
    ubicacion = ''

    # True si puede seguir sin servidor con una copia local (`repositorio_respaldado.py`).
    tiene_respaldo = False

    # --- Operaciones básicas (las implementa cada subclase) ------------------
    def load(self):
        """Prepara los datos para usarlos. Lanza `ErrorDatos` si no se puede."""
        raise NotImplementedError

    def all(self):
        """Todas las boletas (lista de diccionarios, vacíos -> ''), por número de boleta."""
        raise NotImplementedError

    def _de_fase(self, fase):
        """Boletas cuya `Fase Actual` es `fase`, por número de boleta."""
        raise NotImplementedError

    def get_by_id(self, boleta_id):
        """Datos de una boleta como diccionario (vacíos -> ''), o None."""
        raise NotImplementedError

    def get_next_id(self):
        """Número que *probablemente* tendrá la próxima reserva (solo informativo; no reserva nada)."""
        raise NotImplementedError

    def reservar_numero(self):
        """Reserva y devuelve el número de una boleta nueva (se llama al abrir el formulario).

        Es el menor número liberado o, si no hay, el siguiente. Se asigna de
        forma atómica: dos PCs que crean una boleta a la vez reciben números
        distintos, aunque ninguna haya guardado todavía. Lanza `ErrorDatos` si
        no se pudo reservar.
        """
        raise NotImplementedError

    def liberar_numero(self, boleta_id, semestre=None):
        """Devuelve un número reservado cuya boleta se cerró sin guardar.

        El número queda libre siempre: la próxima reserva (o la próxima boleta
        que se guarde con un número mayor) lo usa. Devuelve False si no hay
        nada que liberar (ya hay una boleta guardada con ese número, o el
        número es de un semestre que ya se cerró; ver `add`).
        """
        raise NotImplementedError

    def numero_impresion(self, carne, boleta_id):
        """Número de impresión del usuario para una boleta: 1 si es su primera."""
        raise NotImplementedError

    def add(self, record, semestre=None):
        """Guarda una boleta nueva y devuelve su número.

        Si `record['ID Boleta']` trae el número reservado con `reservar_numero`,
        se guarda con ese (error si ya existe una boleta con ese número),
        **salvo** que haya un número libre menor: entonces se guarda con el
        menor y el reservado queda libre. Quien llama compara el número
        devuelto con el reservado para avisar del cambio. Si no trae número, se
        toma uno en la misma transacción. Si `Nombre_Pieza`
        viene vacío y hay carné, se genera con el número definitivo. Lanza
        `ErrorDatos` si no se pudo guardar.

        `semestre` es la clave (`semestre_actual`) que había al abrir el
        formulario: si mientras tanto se cerró el semestre, no se guarda.
        """
        raise NotImplementedError

    def update(self, boleta_id, form_data, semestre=None, huella=None):
        """Actualiza una boleta. True si existía; lanza `ErrorDatos` si no se pudo guardar.

        Con `semestre` (ver `add`) se evita que una boleta abierta antes de
        cerrar el semestre pise la del semestre nuevo con el mismo número.

        Con `huella` (`huella_boleta` de los datos al abrirla), si otra PC la
        cambió mientras tanto no se guarda y se lanza `BoletaCambiada`. Si lo
        guardado ya es igual a `form_data` no hay conflicto (p. ej. se repitió
        la petición porque se perdió la respuesta).
        """
        raise NotImplementedError

    # --- Cambios y semestres -------------------------------------------------
    # False si el servidor es de una versión anterior, que no tiene semestres.
    tiene_semestres = True

    def estado(self):
        """{'huella', 'semestre', 'nombre'} de los datos, en una sola consulta barata.

        - `huella`: cambia cuando cambian los datos (para no releer todo), o None si no se sabe.
        - `semestre`: clave del semestre en curso (cambia al cerrarlo), o None si no se sabe.
        - `nombre`: nombre del semestre en curso si es uno reabierto ('' si no).
        """
        return {'huella': None, 'semestre': None, 'nombre': ''}

    def huella(self):
        return self.estado()['huella']

    def semestre_actual(self):
        return self.estado()['semestre']

    def nombre_semestre(self):
        return self.estado()['nombre']

    def abrir_boleta(self, boleta_id=None, copiar_de=None):
        """Todo lo que hace falta para abrir el formulario de una boleta, de una vez.

        Sin `boleta_id` reserva el número de una nueva. Devuelve un diccionario:
        - `id`: número de la boleta (el reservado, si es nueva);
        - `boleta`: sus datos (None si es nueva o no existe);
        - `origen`: datos de la boleta `copiar_de` (o None);
        - `semestre`: clave que hay que enviar al guardar (ver `add`);
        - `configuracion`: (valores compartidos, hay contraseña), o None si no se comparte.
        """
        configuracion = self.leer_configuracion() if self.comparte_configuracion else None
        semestre = self.semestre_actual()  # Antes que los datos: si se cierra en medio, no se guardará.
        origen = self.get_by_id(copiar_de) if copiar_de else None
        boleta = self.get_by_id(boleta_id) if boleta_id else None
        return {'id': boleta_id or self.reservar_numero(), 'boleta': boleta, 'origen': origen,
                'semestre': semestre, 'configuracion': configuracion}

    def semestres(self):
        """Semestres cerrados: (lista de {'id', 'nombre', 'cerrado', 'boletas'}, hay contraseña)."""
        raise NotImplementedError

    def boletas_de_semestre(self, semestre_id):
        """Todas las boletas de un semestre cerrado, como `all()`."""
        raise NotImplementedError

    def cerrar_semestre(self, nombre, contrasena, contrasena_nueva=None):
        """Guarda las boletas actuales como el semestre `nombre` y empieza de cero.

        Pide la contraseña de la configuración (`ContrasenaRechazada` si no
        coincide); si todavía no hay, `contrasena_nueva` la define. Devuelve
        los datos del semestre guardado. Si algo falla lanza `ErrorDatos` y
        las boletas quedan como estaban.
        """
        raise NotImplementedError

    def reabrir_semestre(self, semestre_id, contrasena, contrasena_nueva=None, nombre_actual=None):
        """Vuelve a poner un semestre cerrado como el actual, para poder cambiarlo.

        Si hay boletas en el semestre en curso, antes se guardan como
        `nombre_actual` (obligatorio en ese caso). Pide la contraseña igual que
        `cerrar_semestre`. Devuelve (semestre reabierto, semestre guardado o
        None). Si algo falla lanza `ErrorDatos` y todo queda como estaba.
        """
        raise NotImplementedError

    # --- Configuración compartida ------------------------------------------
    # Sin servidor no hay configuración compartida: cada PC usa su configuracion.json.
    comparte_configuracion = False

    def leer_configuracion(self):
        """Configuración compartida: (valores, hay contraseña). Lanza `ErrorDatos` si falla."""
        raise ErrorDatos("Esta configuración no se comparte: no se usa el servidor de boletas.")

    def guardar_configuracion(self, valores, contrasena, contrasena_nueva=None):
        """Guarda la configuración compartida (y/o cambia su contraseña). Lanza `ErrorDatos` si falla.

        Si la contraseña no coincide lanza `ContrasenaRechazada` (subclase de `ErrorDatos`).
        """
        raise ErrorDatos("Esta configuración no se comparte: no se usa el servidor de boletas.")

    # --- Consultas derivadas ------------------------------------------------
    def registros(self):
        """Todas las boletas como lista de diccionarios (valores vacíos -> '')."""
        return self.all()

    def search(self, field, term, boletas=None):
        """Filtra boletas por un campo y un término.

        - "ID Boleta": el número exacto (buscar 1 no devuelve la 10 ni la 11).
        - "Operador": busca en las columnas de operador de todas las fases.
        - "Autorizado": nombre o identificación de la persona autorizada a recoger. Una
          identificación se encuentra con o sin guiones («1-1234-5678» o «112345678»).
        - El resto: el texto tal cual, en cualquier parte, sin distinguir mayúsculas.

        Con `boletas` (todas, ya leídas) no se consulta la base de datos.
        """
        term = str(term).strip()
        if field == ID:
            try:
                numero = int(term.lstrip('#'))
            except ValueError:
                return []
            if boletas is not None:
                return [b for b in boletas if int(b[ID]) == numero]
            boleta = self.get_by_id(numero)
            return [boleta] if boleta else []
        columnas = {"Operador": config.COLUMNAS_OPERADOR,
                    "Autorizado": config.COLUMNAS_AUTORIZADO}.get(field, [field])
        buscado = term.lower()
        numero = _sin_separadores(buscado) if field == "Autorizado" else ''
        if not numero.isdigit():
            numero = ''  # Es un nombre: solo se busca el texto tal cual.

        def coincide(valor):
            valor = str(valor).lower()
            return buscado in valor or bool(numero and numero in _sin_separadores(valor))

        return [boleta for boleta in (self.all() if boletas is None else boletas)
                if any(coincide(boleta.get(columna, '')) for columna in columnas)]

    def filter_by_phase(self, fase, boletas=None):
        """Devuelve las boletas de una fase (`boletas`: ver `search`).

        En las fases con prioridad de impresión (Revisión e Impresión), el
        resultado se ordena por prioridad de uso y luego por fecha de recepción.
        """
        if boletas is None:
            boletas = self._de_fase(fase)
        else:
            boletas = [b for b in boletas if b.get('Fase Actual') == fase]
        if fase in config.FASES_CON_PRIORIDAD:
            boletas.sort(key=lambda b: (
                catalogo.prioridad_uso(str(b.get('Uso', '')).strip()),
                leer_fecha_hora(b.get('F1_Fecha', ''), b.get('F1_Hora', '')) or datetime.max,
                int(b[ID])))
        return boletas

    def _recientes(self):
        """Boletas para autocompletar: no hace falta que estén al segundo (el remoto evita la red)."""
        return self.all()

    def buscar_datos_usuario(self, campo, valor):
        """Datos del usuario (nombre, cuenta, carrera, carné, teléfono) de su boleta más reciente.

        `campo` es 'Carné' o 'Cuenta'. La comparación ignora mayúsculas y
        espacios. Devuelve un diccionario solo con los campos que tienen valor,
        o None si el usuario no tiene boletas anteriores.
        """
        valor = str(valor).strip().lower()
        if not valor or campo not in ('Carné', 'Cuenta'):
            return None
        coincidencias = [b for b in self._recientes() if str(b.get(campo, '')).strip().lower() == valor]
        if not coincidencias:
            return None
        ultima = coincidencias[-1]
        datos = {columna: str(ultima.get(columna, '')).strip() for columna in config.CAMPOS_DATOS_USUARIO}
        return {columna: dato for columna, dato in datos.items() if dato} or None


def _sin_separadores(texto):
    """Identificación sin guiones ni espacios: '1-1234-5678' -> '112345678'."""
    return texto.replace('-', '').replace(' ', '')


def huella_boleta(boleta):
    """Resumen de los datos de una boleta: cambia si cambia cualquier campo (los vacíos no cuentan)."""
    datos = {clave: str(valor) for clave, valor in boleta.items() if valor not in (None, '')}
    return hashlib.sha256(json.dumps(datos, sort_keys=True).encode('utf-8')).hexdigest()


def contar_impresion(boletas, carne, boleta_id):
    """Número de impresión del usuario para una boleta (1 si es su primera), según la lista `boletas`."""
    carne = str(carne).strip()
    if not carne:
        return 1
    return 1 + sum(1 for b in boletas
                   if str(b.get('Carné', '')).strip() == carne and int(b[ID]) < int(boleta_id))


def numero_de(valor):
    """Número de boleta como entero positivo, o None si `valor` no es uno (vacío, texto, 0...)."""
    if isinstance(valor, bool):
        return None
    try:
        numero = int(str(valor).strip())
    except (TypeError, ValueError):
        return None
    return numero if numero > 0 else None


def es_provisional(numero):
    """True si es el número de una boleta creada sin conexión, que todavía no tiene el definitivo."""
    return int(numero or 0) >= config.PRIMER_NUMERO_PROVISIONAL


def nombre_pieza(boleta_id, carne, numero):
    """Nombre del archivo de la pieza, NNN-carné-NN: (5, '2021023226', 1) -> '005-2021023226-01'.

    Es el número de boleta, el carné y el n.º de impresión del usuario.
    """
    return "{:03d}-{}-{:02d}".format(int(boleta_id), carne, int(numero))
