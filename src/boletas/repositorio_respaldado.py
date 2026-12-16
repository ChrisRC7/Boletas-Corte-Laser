"""Servidor de la Jetson + copia local: la aplicación sigue funcionando sin conexión (sin UI).

`RepositorioRespaldado` tiene la misma interfaz que los demás repositorios y
reparte el trabajo entre dos piezas:

- `RepositorioRemoto`: mientras hay conexión todo va al servidor, y lo que se
  lee se guarda en la copia local.
- `RespaldoLocal`: si el servidor no responde (`SinConexion`), se lee de la
  copia y lo que se guarda queda anotado para enviarlo después.

Solo la falta de respuesta activa la copia. Una clave equivocada, un
certificado distinto u otro error del servidor se muestran como siempre.

Sin conexión:
- una boleta nueva recibe un número **provisional** (desde
  `config.PRIMER_NUMERO_PROVISIONAL`): los definitivos solo los da el servidor;
- no se puede cambiar la configuración compartida ni cerrar o reabrir
  semestres, porque la contraseña la comprueba el servidor.

`sincronizar()` se llama cada pocos segundos desde un hilo
(`ui/sincronizador.py`): revisa si el servidor volvió, envía lo pendiente
(`EnvioPendientes`, en `envio_pendientes.py`) y vuelve a trabajar con él. Lo que
no se puede resolver solo (`problemas()`) espera la decisión del operador
(`resolver()`).
"""

import threading
from collections import namedtuple
from datetime import datetime

from . import config
from .envio_pendientes import CONFLICTO, SEMESTRE, EnvioPendientes, Resultado
from .repositorio_base import (ID, BoletaCambiada, ErrorDatos, RepositorioBase, SinConexion, contar_impresion,
                               es_provisional, huella_boleta, nombre_pieza, numero_de)
from .repository import MENSAJE_OTRO_SEMESTRE
from .respaldo_local import ErrorRespaldo
from .sincronizacion import campos_de, como_texto, diferencias, es_nombre_generado, nombre_definitivo

# Cómo se está trabajando. `pendientes` incluye los `problemas`; `momento` es la hora de la copia (o None).
Situacion = namedtuple('Situacion', 'en_linea pendientes problemas momento motivo')


class RepositorioRespaldado(RepositorioBase):
    """Boletas del servidor, con copia local para cuando no responde."""

    tiene_respaldo = True

    def __init__(self, remoto, respaldo):
        self._remoto = remoto
        self._respaldo = respaldo
        self.ubicacion = remoto.ubicacion
        self._candado = threading.RLock()        # Protege la copia local y lo pendiente.
        self._candado_sincronizar = threading.Lock()
        self._en_linea = False
        self._motivo = ''                        # Por qué no hay conexión (mensaje del error).
        self._version = 0                        # Sube con cada cambio local: forma parte de la huella.
        self._estado = None                      # Último estado leído del servidor.
        self._huella_copia = None                # Huella de los datos que hay en la copia.
        self._registradas = {}                   # {número anterior: Registrada} de esta sesión.
        self.aviso_respaldo = None               # Por qué no hay copia local, si no se pudo usar.

    # --- Arranque -----------------------------------------------------------
    def load(self):
        """Conecta con el servidor o, si no responde, abre la copia local. Lanza `ErrorDatos` si no hay ninguna."""
        try:
            self._respaldo.abrir()
        except ErrorRespaldo as error:
            self.aviso_respaldo = str(error)
        try:
            self._remoto.load(espera=config.SERVIDOR_TIMEOUT_REVISION if self._respaldo.tiene_copia else None)
        except SinConexion as error:
            if self._respaldo.tiene_copia:
                self._motivo = str(error)
                return
            self._motivo = str(error)
            detalle = (f"Tampoco se puede usar la copia local: {self.aviso_respaldo}" if self.aviso_respaldo else
                       "Esta PC todavía no tiene una copia local: se crea sola la primera vez que se conecta.")
            raise SinConexion(f"{error}\n\n{detalle}") from None
        self._en_linea = True
        if self._respaldo.ilegible:
            try:
                apartada = self._respaldo.apartar()
                self.aviso_respaldo += (f"\n\nSe empezó una copia nueva y la anterior quedó en '{apartada}', por si "
                                        "tenía cambios sin enviar.")
            except ErrorRespaldo as error:
                self.aviso_respaldo = str(error)
        self._revisar_de_nuevo()

    @property
    def puede_empezar_sin_copia(self):
        return self._respaldo.disponible and not self._respaldo.tiene_copia

    def empezar_sin_copia(self):
        """Sin servidor ni copia: se trabaja con la lista vacía y lo que se registre se envía al conectar."""
        self._datos['boletas'] = []

    def se_puede_mudar(self, url):
        """True si lo pendiente puede enviarse a otra dirección (nunca se conectó con la de ahora)."""
        return self._respaldo.se_puede_mudar(url)

    def mudar(self, url):
        with self._candado:
            self._respaldo.mudar(url)

    def cerrar(self):
        """Se llama al cerrar la aplicación: suelta la copia local."""
        with self._candado:
            self._respaldo.cerrar()

    def cambiar_clave(self, clave):
        """La clave del servidor cambió en la Configuración: la copia local se protege con la nueva."""
        with self._candado:
            self._respaldo.cambiar_clave(clave)

    @property
    def comparte_configuracion(self):
        if self._en_linea:
            return self._remoto.comparte_configuracion
        return self._datos['configuracion'] is not None

    @property
    def tiene_semestres(self):
        return self._en_linea and self._remoto.tiene_semestres

    # --- Conexión -------------------------------------------------------------
    @property
    def _datos(self):
        return self._respaldo.datos

    def _perder_conexion(self, error):
        """Pasa a la copia local. Si no hay copia, relanza el error."""
        with self._candado:
            if not self._respaldo.tiene_copia:
                raise error
            if self._en_linea:
                self._en_linea, self._motivo = False, str(error)
                self._version += 1

    def _pedir(self, remota, local):
        """Resultado de `remota()` o, si no hay conexión, de `local()`."""
        if self._en_linea:
            try:
                return remota()
            except SinConexion as error:
                self._perder_conexion(error)
        with self._candado:
            return local()

    def situacion(self):
        """Para mostrarla en la ventana: no espera al candado, que un envío puede tener ocupado varios segundos."""
        momento, pendientes = self._datos['momento'], self._datos['altas'] + self._datos['cambios']
        return Situacion(self._en_linea, len(pendientes), sum(1 for p in pendientes if p['problema']),
                         datetime.fromisoformat(momento) if momento else None, self._motivo)

    def _guardar_lo_leido(self, **nuevos):
        """Guarda en la copia algo leído del servidor. Si no se puede, se sigue trabajando con el servidor."""
        if not self._respaldo.disponible:
            return
        with self._candado:
            try:
                self._respaldo.actualizar(**nuevos)
                self.aviso_respaldo = None
            except ErrorRespaldo as error:
                self.aviso_respaldo = str(error)

    def _guardar_pendiente(self, deshacer):
        """Guarda un cambio hecho sin conexión. Si no se puede, lo deshace y lanza el error: no quedó guardado."""
        try:
            self._respaldo.guardar()
        except ErrorRespaldo:
            deshacer()
            raise
        self._version += 1

    # --- Boletas de la copia -----------------------------------------------------
    def _alta(self, numero):
        return next((a for a in self._datos['altas'] if a['numero'] == int(numero)), None)

    def _altas_pendientes(self):
        with self._candado:
            return [dict(a['registro'], **{ID: a['numero']}) for a in self._datos['altas']]

    def _locales(self):
        """Las boletas de la copia con todo lo pendiente encima."""
        cambios = {c['numero']: c['campos'] for c in self._datos['cambios']}
        boletas = [dict(b, **cambios.get(int(b[ID]), {})) for b in self._datos['boletas'] or []]
        return self._con_altas(boletas)

    def _con_altas(self, boletas):
        """`boletas` más las nuevas que todavía no se enviaron, por número."""
        altas = self._altas_pendientes()
        if not altas:
            return boletas
        nuevas = {a[ID] for a in altas}
        return sorted([b for b in boletas if int(b[ID]) not in nuevas] + altas, key=lambda b: int(b[ID]))

    def _local(self, numero):
        return next((b for b in self._locales() if int(b[ID]) == int(numero)), None)

    def _actual(self, numero):
        """Número definitivo de una boleta que se abrió con el provisional (los demás no cambian)."""
        numero = int(numero)
        if es_provisional(numero) and numero in self._registradas:
            return self._registradas[numero].numero
        return numero

    # --- Consultas --------------------------------------------------------------
    def estado(self):
        def remota():
            estado = self._remoto.estado()
            self._estado = dict(estado)
            if estado['huella'] is not None:
                if estado['huella'] == self._huella_copia:
                    self._guardar_lo_leido()  # Sin cambios: solo la hora.
                estado['huella'] = f"{estado['huella']}/{self._version}"
            return estado

        return self._pedir(remota, lambda: {'huella': f"local/{self._version}", 'semestre': self._datos['semestre'],
                                            'nombre': self._datos['nombre']})

    def all(self):
        return self._pedir(lambda: self._con_altas(self._leer_servidor()), self._locales)

    def _leer_servidor(self):
        """Todas las boletas del servidor; de paso, actualiza la copia local."""
        estado = self._estado or self._remoto.estado()
        boletas = self._remoto.all()
        nuevos = {'boletas': boletas, 'semestre': estado['semestre'], 'nombre': estado['nombre']}
        if boletas != self._datos['boletas']:
            nuevos['siguiente'] = self._remoto.get_next_id()
        self._guardar_lo_leido(**nuevos)
        self._huella_copia = estado['huella']
        return boletas

    def _de_fase(self, fase):
        return [b for b in self.all() if b.get('Fase Actual') == fase]

    def _recientes(self):
        return self._pedir(lambda: self._con_altas(self._remoto._recientes()), self._locales)

    def get_by_id(self, boleta_id):
        numero = self._actual(boleta_id)
        with self._candado:
            if self._alta(numero):
                return self._local(numero)
        return self._pedir(lambda: self._remoto.get_by_id(numero), lambda: self._local(numero))

    def get_next_id(self):
        def local():
            reales = [int(b[ID]) for b in self._locales() if not es_provisional(b[ID])]
            return max([int(self._datos['siguiente'])] + [n + 1 for n in reales])

        return self._pedir(self._remoto.get_next_id, local)

    def numero_impresion(self, carne, boleta_id):
        return contar_impresion(self._recientes(), carne, self._actual(boleta_id))

    def abrir_boleta(self, boleta_id=None, copiar_de=None):
        numero = self._actual(boleta_id) if boleta_id else None
        origen = self._actual(copiar_de) if copiar_de else None

        def local():
            return {'id': numero or self._nuevo_provisional(),
                    'boleta': self._local(numero) if numero else None,
                    'origen': self._local(origen) if origen else None,
                    'semestre': self._datos['semestre'],
                    'configuracion': self._datos['configuracion']}

        with self._candado:
            if numero and self._alta(numero):
                return local()  # El servidor todavía no la conoce.
            copia_de_alta = self._local(origen) if origen and self._alta(origen) else None

        def remota():
            apertura = self._remoto.abrir_boleta(numero, None if copia_de_alta else origen)
            if copia_de_alta:
                apertura['origen'] = copia_de_alta
            if apertura['configuracion']:
                self._guardar_lo_leido(configuracion=list(apertura['configuracion']))
            if apertura['boleta']:
                self._poner_en_copia(apertura['boleta'])  # Si se cae la conexión, se compara con esta versión.
            return apertura

        return self._pedir(remota, local)

    # --- Numeración ---------------------------------------------------------------
    def _nuevo_provisional(self):
        """Un número provisional que esta PC nunca usó: una ventana abierta con uno anterior lo identifica."""
        self._datos['provisional'] = max(self._datos['provisional'] + 1, config.PRIMER_NUMERO_PROVISIONAL)
        return self._datos['provisional']

    def reservar_numero(self):
        return self._pedir(self._remoto.reservar_numero, self._nuevo_provisional)

    def liberar_numero(self, boleta_id, semestre=None):
        if es_provisional(boleta_id):
            return True
        if self._en_linea:
            try:
                return self._remoto.liberar_numero(boleta_id, semestre)
            except SinConexion as error:
                # Quizá sí llegó: repetirlo después podría soltar el número cuando ya lo tiene otra PC.
                self._perder_conexion(error)
                return False
        with self._candado:
            self._datos['liberar'].append([int(boleta_id), semestre])
            self._guardar_pendiente(self._datos['liberar'].pop)
        return True

    # --- Guardar --------------------------------------------------------------------
    def add(self, record, semestre=None):
        """Guarda una boleta nueva (ver `RepositorioBase.add`); sin conexión queda pendiente de enviar.

        El número que devuelve puede ser provisional (`es_provisional`).
        """
        reservado = numero_de(record.get(ID))
        enviado = None
        if self._en_linea:
            envio = dict(record)
            if reservado and es_provisional(reservado):  # Se abrió sin conexión: el número lo da el servidor.
                envio.pop(ID)
                if es_nombre_generado(envio, reservado):
                    envio['Nombre_Pieza'] = ''
            original = campos_de(envio)
            try:
                numero = self._remoto.add(envio, semestre=semestre)
            except SinConexion as error:
                self._perder_conexion(error)
                # Pudo llegar aunque se perdiera la respuesta: se comprobará al sincronizar.
                enviado = {'registro': original, 'conocidas': [int(b[ID]) for b in self._datos['boletas'] or []]}
            else:
                record.update(envio)
                self._poner_en_copia(dict(campos_de(envio), **{ID: numero}))
                return numero
        with self._candado:
            self._exigir_semestre(semestre)
            numero = reservado or self._nuevo_provisional()
            registro = campos_de(record)
            carne = registro.get('Carné', '').strip()
            if carne and not registro.get('Nombre_Pieza', '').strip():
                registro['Nombre_Pieza'] = nombre_pieza(numero, carne,
                                                        contar_impresion(self._locales(), carne, numero))
            # `sin_numero`: True si hay que pedir un número nuevo aunque el suyo no sea provisional.
            self._datos['altas'].append({'numero': numero, 'registro': registro, 'enviado': enviado,
                                         'semestre': semestre or self._datos['semestre'], 'sin_numero': False,
                                         'problema': None})
            self._guardar_pendiente(self._datos['altas'].pop)
            record.update(registro, **{ID: numero})
            return numero

    def update(self, boleta_id, form_data, semestre=None, huella=None):
        with self._candado:
            numero = int(boleta_id)
            registrada = self._registradas.get(numero)
            if registrada and (es_provisional(numero) or huella == registrada.huella_anterior):
                # La ventana se abrió con el número anterior y mientras tanto recibió el definitivo.
                form_data = dict(form_data, Nombre_Pieza=nombre_definitivo(
                    form_data, numero, registrada.numero, registrada.nombre))
                if huella == registrada.huella_anterior:
                    huella = registrada.huella
                numero = registrada.numero
            alta = self._alta(numero)
            if alta:
                return self._cambiar_alta(alta, form_data, huella)
        if self._en_linea:
            try:
                encontrada = self._remoto.update(numero, form_data, semestre=semestre, huella=huella)
            except SinConexion as error:
                self._perder_conexion(error)  # Si llegó, repetirlo después da lo mismo.
            else:
                if encontrada:
                    self._cambiar_en_copia(numero, form_data)
                return encontrada
        with self._candado:
            return self._cambiar_local(numero, form_data, semestre, huella)

    def _cambiar_alta(self, alta, form_data, huella):
        """Cambia una boleta nueva que todavía no se envió."""
        self._exigir_huella(self._local(alta['numero']), form_data, huella)
        anterior = dict(alta)
        alta.update(registro=dict(alta['registro'], **campos_de(form_data)), problema=None)
        self._guardar_pendiente(lambda: alta.update(anterior))
        return True

    def _cambiar_local(self, numero, form_data, semestre, huella):
        """Anota el cambio de una boleta que ya existe en el servidor."""
        actual = self._local(numero)
        if actual is None:
            return False
        self._exigir_semestre(semestre)
        self._exigir_huella(actual, form_data, huella)
        nuevos = diferencias(form_data, actual)
        if not nuevos:
            return True
        cambios = self._datos['cambios']
        cambio = next((c for c in cambios if c['numero'] == numero), None)
        if cambio:
            anterior = dict(cambio)
            cambio.update(campos=dict(cambio['campos'], **nuevos), problema=None, aceptada=None)
            self._guardar_pendiente(lambda: cambio.update(anterior))
        else:
            cambios.append({'numero': numero, 'base': actual, 'campos': nuevos,
                            'semestre': semestre or self._datos['semestre'], 'aceptada': None, 'problema': None})
            self._guardar_pendiente(cambios.pop)
        return True

    @staticmethod
    def _exigir_huella(actual, form_data, huella):
        """Igual que el servidor: no pisa una boleta que cambió desde que se abrió la ventana."""
        if huella and huella != huella_boleta(actual) and diferencias(form_data, actual):
            raise BoletaCambiada("La boleta cambió mientras estaba abierta aquí.")

    def _exigir_semestre(self, semestre):
        if semestre and self._datos['semestre'] and semestre != self._datos['semestre']:
            raise ErrorDatos(MENSAJE_OTRO_SEMESTRE)

    def _cambiar_en_copia(self, numero, form_data):
        with self._candado:
            anterior = next((b for b in self._datos['boletas'] or [] if int(b[ID]) == numero), None)
            if anterior:
                self._poner_en_copia(dict(anterior, **campos_de(form_data)))

    def _poner_en_copia(self, boleta):
        with self._candado:
            try:
                self._respaldo.poner(boleta)
            except ErrorRespaldo as error:
                self.aviso_respaldo = str(error)

    # --- Solo con conexión ------------------------------------------------------------
    def _exigir_conexion(self, operacion):
        """Ejecuta algo que solo puede hacer el servidor."""
        if not self._en_linea:
            raise SinConexion("No hay conexión con el servidor de boletas y esto solo se puede hacer con conexión. "
                              "Vuelva a intentarlo cuando la aplicación indique que regresó.")
        try:
            return operacion()
        except SinConexion as error:
            self._perder_conexion(error)
            raise

    def _exigir_sin_pendientes(self):
        with self._candado:
            if self._datos['altas'] or self._datos['cambios']:
                raise ErrorDatos("Hay cambios hechos sin conexión que todavía no se enviaron al servidor. "
                                 "Espere a que se sincronicen (o resuélvalos) antes de cambiar de semestre.")

    def semestres(self):
        return self._exigir_conexion(self._remoto.semestres)

    def boletas_de_semestre(self, semestre_id):
        return self._exigir_conexion(lambda: self._remoto.boletas_de_semestre(semestre_id))

    def cerrar_semestre(self, nombre, contrasena, contrasena_nueva=None):
        self._exigir_sin_pendientes()
        return self._exigir_conexion(lambda: self._remoto.cerrar_semestre(nombre, contrasena, contrasena_nueva))

    def reabrir_semestre(self, semestre_id, contrasena, contrasena_nueva=None, nombre_actual=None):
        self._exigir_sin_pendientes()
        return self._exigir_conexion(lambda: self._remoto.reabrir_semestre(
            semestre_id, contrasena, contrasena_nueva, nombre_actual))

    def leer_configuracion(self):
        def remota():
            valores, con_contrasena = self._remoto.leer_configuracion()
            self._guardar_lo_leido(configuracion=[valores, con_contrasena])
            return valores, con_contrasena

        return self._pedir(remota, lambda: tuple(self._datos['configuracion'] or ({}, False)))

    def guardar_configuracion(self, valores, contrasena, contrasena_nueva=None):
        guardados = self._exigir_conexion(
            lambda: self._remoto.guardar_configuracion(valores, contrasena, contrasena_nueva))
        self._guardar_lo_leido(configuracion=[guardados, True])
        return guardados

    # --- Sincronización -----------------------------------------------------------------
    def _por_enviar(self):
        """True si hay algo pendiente que no está esperando al operador."""
        with self._candado:
            return bool(self._datos['liberar']) or any(
                not p['problema'] for p in self._datos['altas'] + self._datos['cambios'])

    def _revisar_de_nuevo(self):
        """Al volver la conexión se intenta otra vez lo que había quedado con problemas."""
        with self._candado:
            for pendiente in self._datos['altas'] + self._datos['cambios']:
                pendiente['problema'] = None

    def sincronizar(self):
        """Revisa la conexión y envía lo pendiente. Devuelve un `Resultado`, o None si no envió nada.

        Puede tardar (usa la red): se llama desde otro hilo. No lanza `ErrorDatos`;
        si algo impide sincronizar, lo dice `situacion().motivo`.
        """
        if not self._respaldo.disponible or not self._candado_sincronizar.acquire(blocking=False):
            return None  # Sin copia local no hay nada que enviar (o la aplicación se está cerrando).
        resultado = Resultado([], [], [])
        try:
            if self._en_linea and not self._por_enviar():
                return None
            if not self._en_linea:
                self._remoto.load(espera=config.SERVIDOR_TIMEOUT_REVISION)
                self._revisar_de_nuevo()
            if self._por_enviar():
                EnvioPendientes(self._remoto, self._respaldo, self._candado, self._registradas,
                                resultado).enviar()
            self._estado = None
            self._leer_servidor()
            with self._candado:
                self._en_linea, self._motivo = True, ''
        except SinConexion as error:
            self._motivo = str(error)
            if self._respaldo.tiene_copia:  # Si no, la aplicación se está cerrando.
                self._perder_conexion(error)
        except ErrorDatos as error:
            self._motivo = str(error)  # Respondió, pero no se puede trabajar con él (p. ej. cambió la clave).
        finally:
            self._version += 1
            self._candado_sincronizar.release()
        return resultado if any(resultado) else None

    # --- Decisiones del operador ----------------------------------------------------------
    def problemas(self):
        """Lo que no se pudo enviar solo: [{'numero', 'nueva', 'usuario', 'tipo', 'mensaje', 'campos', 'huella'}].

        `campos` (solo en los conflictos): [campo, valor de esta PC, valor del servidor].
        """
        with self._candado:
            lista = []
            for nueva, pendientes in ((True, self._datos['altas']), (False, self._datos['cambios'])):
                for pendiente in pendientes:
                    if pendiente['problema']:
                        datos = pendiente['registro'] if nueva else pendiente['base']
                        lista.append(dict(pendiente['problema'], numero=pendiente['numero'], nueva=nueva,
                                          usuario=como_texto(datos.get('Nombre_Usuario'))))
            return lista

    def resolver(self, problema, conservar):
        """Aplica la decisión sobre uno de `problemas()`. Se envía en la próxima sincronización.

        `conservar`: True = lo de esta PC (una boleta nueva de un semestre cerrado se registra
        en el actual); False = descartarlo y dejar lo que hay en el servidor.
        """
        nombre = 'altas' if problema['nueva'] else 'cambios'
        with self._candado:
            lista = self._datos[nombre]
            pendiente = next((p for p in lista if p['numero'] == problema['numero'] and p['problema']), None)
            if pendiente is None:
                return
            anteriores, anterior = list(lista), dict(pendiente)

            def deshacer():
                pendiente.update(anterior)
                lista[:] = anteriores

            if not conservar:
                lista.remove(pendiente)
            else:
                pendiente['problema'] = None
                if problema['tipo'] == CONFLICTO:
                    pendiente['aceptada'] = problema['huella']
                elif problema['tipo'] == SEMESTRE and problema['nueva']:
                    pendiente.update(semestre=None, sin_numero=True)
            self._guardar_pendiente(deshacer)
