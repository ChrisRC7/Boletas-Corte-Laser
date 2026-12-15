"""Repositorio que guarda las boletas en el servidor de la Jetson (sin UI).

Tiene la misma interfaz que `repository.BoletaRepository` (ver
`repositorio_base.RepositorioBase`), pero cada operación es una petición HTTP
a `servidor.py`. El servidor es el único que toca la base de datos y asigna
el número de las boletas nuevas (al reservarlo, cuando se abre el formulario),
así que varias PCs pueden crear boletas a la vez sin repetir números.

Los fallos de red y los errores del servidor se relanzan como `ErrorDatos`
con un mensaje apto para mostrarse.
"""

import json
import socket
from urllib import error as urlerror
from urllib import request
from urllib.parse import quote, urlencode

from . import config, protocolo
from .repositorio_base import ContrasenaRechazada, ErrorDatos, RepositorioBase


class RepositorioRemoto(RepositorioBase):
    """Boletas guardadas en el servidor de boletas (`config.SERVIDOR_URL`)."""

    def __init__(self, url, clave=""):
        url = str(url).strip().rstrip('/')
        if '://' not in url:
            url = 'http://' + url
        self.url = url
        self.clave = str(clave or '')
        self.ubicacion = url
        self.importadas = None
        self.comparte_configuracion = False  # Lo dice el servidor en /salud (load).
        self.tiene_semestres = False         # Ídem.

    # --- Comunicación -------------------------------------------------------
    def _pedir(self, metodo, ruta, datos=None, parametros=None):
        """Hace una petición y devuelve la respuesta JSON. Lanza `ErrorDatos` si falla."""
        direccion = self.url + ruta + ('?' + urlencode(parametros) if parametros else '')
        cuerpo = None if datos is None else json.dumps(datos, ensure_ascii=False).encode('utf-8')
        peticion = request.Request(direccion, data=cuerpo, method=metodo)
        peticion.add_header('Accept', 'application/json')
        if cuerpo is not None:
            peticion.add_header('Content-Type', 'application/json; charset=utf-8')
        if self.clave:
            peticion.add_header(protocolo.CABECERA_CLAVE, self.clave)
        try:
            with request.urlopen(peticion, timeout=config.SERVIDOR_TIMEOUT_SEGUNDOS) as respuesta:
                return json.loads(respuesta.read().decode('utf-8'))
        except urlerror.HTTPError as error:
            if error.code == 404 and metodo == 'GET' and ruta.startswith(protocolo.RUTA_BOLETAS + '/'):
                return None
            if error.code == 403 and ruta.startswith((protocolo.RUTA_CONFIGURACION, protocolo.RUTA_SEMESTRES)):
                raise ContrasenaRechazada(self._texto_del_servidor(error) or "Contraseña incorrecta.") from None
            raise ErrorDatos(self._mensaje_del_servidor(error)) from None
        except (urlerror.URLError, socket.timeout, ConnectionError) as error:
            motivo = getattr(error, 'reason', error)
            raise ErrorDatos(
                f"No se pudo conectar con el servidor de boletas ({self.url}): {motivo}.\n"
                "Revise que la Jetson esté encendida, en la misma red, y que el servidor esté "
                "corriendo; la dirección se cambia en ⚙ Configuración.") from None
        except ValueError:
            raise ErrorDatos(f"El servidor ({self.url}) respondió algo que no es JSON: "
                             "¿es la dirección del servidor de boletas?") from None

    @staticmethod
    def _texto_del_servidor(error):
        try:
            return json.loads(error.read().decode('utf-8')).get('error')
        except (ValueError, AttributeError, OSError):
            return None

    def _mensaje_del_servidor(self, error):
        mensaje = self._texto_del_servidor(error)
        return f"El servidor de boletas respondió un error ({error.code}): {mensaje or error.reason}"

    # --- Operaciones básicas ------------------------------------------------
    def load(self):
        """Comprueba que el servidor responde y habla la misma versión del protocolo."""
        salud = self._pedir('GET', protocolo.RUTA_SALUD)
        version = salud.get('version') if isinstance(salud, dict) else None
        if version != protocolo.VERSION:
            raise ErrorDatos(f"El servidor de boletas ({self.url}) es de otra versión "
                             f"({version}; esta aplicación usa la {protocolo.VERSION}). "
                             "Actualice el servidor o la aplicación.")
        # Un servidor anterior no tiene configuración compartida: se usa la de cada PC.
        self.comparte_configuracion = bool(salud.get('configuracion'))
        self.tiene_semestres = bool(salud.get('semestres'))

    def all(self):
        return self._pedir('GET', protocolo.RUTA_BOLETAS)

    def _de_fase(self, fase):
        return self._pedir('GET', protocolo.RUTA_BOLETAS, parametros={'fase': fase})

    def get_by_id(self, boleta_id):
        return self._pedir('GET', f"{protocolo.RUTA_BOLETAS}/{quote(str(int(boleta_id)))}")

    def get_next_id(self):
        return int(self._pedir('GET', protocolo.RUTA_SIGUIENTE)['id'])

    def numero_impresion(self, carne, boleta_id):
        carne = str(carne).strip()
        if not carne:
            return 1
        respuesta = self._pedir('GET', protocolo.RUTA_NUMERO_IMPRESION,
                                parametros={'carne': carne, 'id': int(boleta_id)})
        return int(respuesta['numero'])

    def reservar_numero(self):
        return int(self._pedir('POST', protocolo.RUTA_RESERVAS)['id'])

    @staticmethod
    def _del_semestre(semestre):
        return {'semestre': semestre} if semestre else None

    def liberar_numero(self, boleta_id, semestre=None):
        respuesta = self._pedir('DELETE', f"{protocolo.RUTA_RESERVAS}/{int(boleta_id)}",
                                parametros=self._del_semestre(semestre))
        return bool(respuesta.get('liberada'))

    def add(self, record, semestre=None):
        respuesta = self._pedir('POST', protocolo.RUTA_BOLETAS, datos=dict(record),
                                parametros=self._del_semestre(semestre))
        record.update(respuesta.get('registro') or {})
        return int(respuesta['id'])

    def update(self, boleta_id, form_data, semestre=None):
        respuesta = self._pedir('PUT', f"{protocolo.RUTA_BOLETAS}/{int(boleta_id)}", datos=dict(form_data),
                                parametros=self._del_semestre(semestre))
        return bool(respuesta.get('encontrada'))

    # --- Cambios y semestres ------------------------------------------------
    def huella(self):
        # Un servidor anterior no tiene /estado: None = releer siempre.
        return self._pedir('GET', protocolo.RUTA_ESTADO).get('huella') if self.tiene_semestres else None

    def semestre_actual(self):
        return self._pedir('GET', protocolo.RUTA_ESTADO).get('semestre') if self.tiene_semestres else None

    def nombre_semestre(self):
        return str(self._pedir('GET', protocolo.RUTA_ESTADO).get('nombre') or '') if self.tiene_semestres else ''

    def _exigir_semestres(self):
        if not self.tiene_semestres:
            raise ErrorDatos("El servidor de boletas es de una versión anterior, que no maneja semestres. "
                             "Actualice el servidor de la Jetson y vuelva a abrir la aplicación.")

    def semestres(self):
        self._exigir_semestres()
        respuesta = self._pedir('GET', protocolo.RUTA_SEMESTRES)
        return respuesta.get('semestres') or [], bool(respuesta.get('con_contrasena'))

    def boletas_de_semestre(self, semestre_id):
        self._exigir_semestres()
        return self._pedir('GET', f"{protocolo.RUTA_SEMESTRES}/{quote(str(semestre_id))}{protocolo.RUTA_BOLETAS}")

    def cerrar_semestre(self, nombre, contrasena, contrasena_nueva=None):
        self._exigir_semestres()
        datos = {'nombre': nombre, 'contrasena': contrasena}
        if contrasena_nueva:
            datos['contrasena_nueva'] = contrasena_nueva
        return self._pedir('POST', protocolo.RUTA_SEMESTRES, datos=datos)['semestre']

    def reabrir_semestre(self, semestre_id, contrasena, contrasena_nueva=None, nombre_actual=None):
        self._exigir_semestres()
        datos = {'contrasena': contrasena, 'nombre_actual': nombre_actual}
        if contrasena_nueva:
            datos['contrasena_nueva'] = contrasena_nueva
        respuesta = self._pedir(
            'POST', f"{protocolo.RUTA_SEMESTRES}/{quote(str(semestre_id))}{protocolo.SUFIJO_REABRIR}", datos=datos)
        return respuesta['semestre'], respuesta.get('guardado')

    # --- Configuración compartida ------------------------------------------
    def leer_configuracion(self):
        respuesta = self._pedir('GET', protocolo.RUTA_CONFIGURACION)
        valores = respuesta.get('valores') if isinstance(respuesta, dict) else None
        return (valores if isinstance(valores, dict) else {}), bool(respuesta.get('con_contrasena'))

    def guardar_configuracion(self, valores, contrasena, contrasena_nueva=None):
        datos = {'valores': valores, 'contrasena': contrasena}
        if contrasena_nueva:
            datos['contrasena_nueva'] = contrasena_nueva
        respuesta = self._pedir('PUT', protocolo.RUTA_CONFIGURACION, datos=datos)
        return respuesta.get('valores') or {}
