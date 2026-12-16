"""Repositorio que guarda las boletas en el servidor de la Jetson (sin UI).

Tiene la misma interfaz que `repository.BoletaRepository` (ver
`repositorio_base.RepositorioBase`), pero cada operación es una petición HTTP
a `servidor.py`. El servidor es el único que toca la base de datos y asigna
el número de las boletas nuevas (al reservarlo, cuando se abre el formulario),
así que varias PCs pueden crear boletas a la vez sin repetir números.

Para que sea rápido aunque la red sea lenta (p. ej. por Tailscale): las
conexiones se reutilizan (`conexion_http.py`), una boleta se abre con una sola
petición (`abrir_boleta`) y lo que no necesita estar al segundo (autocompletar
los datos del usuario, el número de impresión provisional) sale de la última
lista leída, que la ventana principal mantiene al día.

Los fallos de red y los errores del servidor se relanzan como `ErrorDatos`
con un mensaje apto para mostrarse; si el servidor no responde, como `SinConexion`
(`repositorio_respaldado.py` sigue entonces con la copia local).
"""

import http.client
import json
from urllib.parse import quote, urlencode

from . import config, protocolo
from .conexion_http import ClienteHTTP
from .conexion_segura import CertificadoDistinto, normalizar_url
from .repositorio_base import (BoletaCambiada, ContrasenaRechazada, ErrorDatos, RepositorioBase,
                               SinConexion, contar_impresion)


# Ajustes compartidos que un servidor sin "autorizado" en /salud no conoce (ver `protocolo.py`).
AJUSTES_NUEVOS = ('MOTIVOS_REIMPRESION', 'DIMENSIONES_IMPRESORA')


class RepositorioRemoto(RepositorioBase):
    """Boletas guardadas en el servidor de boletas (`config.SERVIDOR_URL`)."""

    def __init__(self, url, clave="", huella=""):
        """`huella`: la del certificado del servidor, si se conecta por HTTPS (ver `conexion_segura.py`)."""
        url = normalizar_url(url)
        self.url = url
        self._http = ClienteHTTP(url, huella)
        self._ultima_lista = None  # Todas las boletas, de la última vez que se leyeron.
        self.clave = str(clave or '')
        self.ubicacion = url
        self.importadas = None
        self.comparte_configuracion = False  # Lo dice el servidor en /salud (load).
        self.tiene_semestres = False         # Ídem.
        self._tiene_apertura = False         # Ídem.
        self._tiene_autorizado = False       # Ídem.
        self._tiene_bandejas = False         # Ídem.

    # --- Comunicación -------------------------------------------------------
    def _pedir(self, metodo, ruta, datos=None, parametros=None, espera=None):
        """Hace una petición y devuelve la respuesta JSON. Lanza `ErrorDatos` si falla."""
        cabeceras = {'Accept': 'application/json'}
        cuerpo = None
        if datos is not None:
            cuerpo = json.dumps(datos, ensure_ascii=False).encode('utf-8')
            cabeceras['Content-Type'] = 'application/json; charset=utf-8'
        if self.clave:
            cabeceras[protocolo.CABECERA_CLAVE] = self.clave
        try:
            codigo, contenido = self._http.pedir(
                metodo, ruta + ('?' + urlencode(parametros) if parametros else ''), cuerpo, cabeceras,
                espera=espera or config.SERVIDOR_TIMEOUT_SEGUNDOS,
                # Leer o volver a guardar los mismos campos dos veces da lo mismo; un alta, no.
                repetible=metodo == 'GET' or (metodo == 'PUT' and ruta.startswith(protocolo.RUTA_BOLETAS)))
        except CertificadoDistinto as error:
            raise ErrorDatos(f"No se envió nada a {self.url}: {error}. Cierre la aplicación y vuelva a abrirla "
                             "para revisarlo; si nadie cambió el servidor, avise al encargado.") from None
        except (OSError, http.client.HTTPException) as error:
            raise SinConexion(
                f"No se pudo conectar con el servidor de boletas ({self.url}): {error}.\n"
                "Revise que la Jetson esté encendida, en la misma red, y que el servidor esté "
                "corriendo; la dirección se cambia en ⚙ Configuración.") from None
        if codigo >= 400:
            if codigo == 404 and metodo == 'GET' and ruta.startswith(protocolo.RUTA_BOLETAS + '/'):
                return None
            mensaje = self._texto_del_servidor(contenido)
            if codigo == 403 and ruta.startswith((protocolo.RUTA_CONFIGURACION, protocolo.RUTA_SEMESTRES)):
                raise ContrasenaRechazada(mensaje or "Contraseña incorrecta.")
            if codigo == 409:
                raise BoletaCambiada(mensaje or "Otra PC cambió esta boleta mientras estaba abierta aquí.")
            motivo = mensaje or http.client.responses.get(codigo, "")
            raise ErrorDatos(f"El servidor de boletas respondió un error ({codigo}): {motivo}")
        try:
            return json.loads(contenido.decode('utf-8'))
        except ValueError:
            raise ErrorDatos(f"El servidor ({self.url}) respondió algo que no es JSON: "
                             "¿es la dirección del servidor de boletas?") from None

    @staticmethod
    def _texto_del_servidor(contenido):
        try:
            return json.loads(contenido.decode('utf-8')).get('error')
        except (ValueError, AttributeError):
            return None

    # --- Operaciones básicas ------------------------------------------------
    def load(self, espera=None):
        """Comprueba que el servidor responde (en `espera` segundos) y habla la misma versión del protocolo."""
        salud = self._pedir('GET', protocolo.RUTA_SALUD, espera=espera)
        version = salud.get('version') if isinstance(salud, dict) else None
        if version != protocolo.VERSION:
            raise ErrorDatos(f"El servidor de boletas ({self.url}) es de otra versión "
                             f"({version}; esta aplicación usa la {protocolo.VERSION}). "
                             "Actualice el servidor o la aplicación.")
        # Un servidor anterior no tiene configuración compartida: se usa la de cada PC.
        self.comparte_configuracion = bool(salud.get('configuracion'))
        self.tiene_semestres = bool(salud.get('semestres'))
        self._tiene_apertura = bool(salud.get('apertura'))
        self._tiene_autorizado = bool(salud.get('autorizado'))
        self._tiene_bandejas = bool(salud.get('bandejas'))

    def all(self):
        self._ultima_lista = self._pedir('GET', protocolo.RUTA_BOLETAS)
        return self._ultima_lista

    def _recientes(self):
        return self.all() if self._ultima_lista is None else self._ultima_lista

    def _de_fase(self, fase):
        return self._pedir('GET', protocolo.RUTA_BOLETAS, parametros={'fase': fase})

    def get_by_id(self, boleta_id):
        return self._pedir('GET', f"{protocolo.RUTA_BOLETAS}/{quote(str(int(boleta_id)))}")

    def get_next_id(self):
        return int(self._pedir('GET', protocolo.RUTA_SIGUIENTE)['id'])

    def numero_impresion(self, carne, boleta_id):
        # El de una boleta nueva es provisional: el servidor lo vuelve a calcular al guardar.
        return contar_impresion(self._recientes(), carne, boleta_id)

    def abrir_boleta(self, boleta_id=None, copiar_de=None):
        if not self._tiene_apertura:
            return super().abrir_boleta(boleta_id, copiar_de)  # Servidor anterior: varias peticiones.
        return self._pedir('POST', protocolo.RUTA_APERTURA, datos={'id': boleta_id, 'copiar_de': copiar_de})

    def reservar_numero(self):
        return int(self._pedir('POST', protocolo.RUTA_RESERVAS)['id'])

    @staticmethod
    def _del_semestre(semestre):
        return {'semestre': semestre} if semestre else None

    def liberar_numero(self, boleta_id, semestre=None):
        respuesta = self._pedir('DELETE', f"{protocolo.RUTA_RESERVAS}/{int(boleta_id)}",
                                parametros=self._del_semestre(semestre))
        return bool(respuesta.get('liberada'))

    def _exigir_autorizado(self, registro):
        """Un servidor anterior descartaría la identificación sin avisar: mejor no guardar."""
        if not self._tiene_autorizado and str(registro.get('Autoriza_Identificacion') or '').strip():
            raise ErrorDatos("El servidor de boletas es de una versión anterior, que no guarda la identificación "
                             "de la persona autorizada a recoger. No se guardó la boleta.\n\n"
                             "Actualice el servidor de la Jetson y vuelva a abrir la aplicación. Mientras tanto, "
                             "escriba la identificación junto al nombre y deje vacío su campo.")

    def _exigir_bandejas(self, registro):
        """Ídem con las bandejas: se perderían el detalle y el avance de cada una."""
        if not self._tiene_bandejas and str(registro.get('Bandejas') or '').strip():
            raise ErrorDatos("El servidor de boletas es de una versión anterior, que no guarda las bandejas. "
                             "No se guardó la boleta.\n\n"
                             "Actualice el servidor de la Jetson y vuelva a abrir la aplicación.")

    def add(self, record, semestre=None):
        self._exigir_autorizado(record)
        self._exigir_bandejas(record)
        respuesta = self._pedir('POST', protocolo.RUTA_BOLETAS, datos=dict(record),
                                parametros=self._del_semestre(semestre))
        record.update(respuesta.get('registro') or {})
        return int(respuesta['id'])

    def update(self, boleta_id, form_data, semestre=None, huella=None):
        self._exigir_autorizado(form_data)
        self._exigir_bandejas(form_data)
        parametros = self._del_semestre(semestre) or {}
        if huella:
            parametros['huella'] = huella
        respuesta = self._pedir('PUT', f"{protocolo.RUTA_BOLETAS}/{int(boleta_id)}", datos=dict(form_data),
                                parametros=parametros)
        return bool(respuesta.get('encontrada'))

    # --- Cambios y semestres ------------------------------------------------
    def estado(self):
        # Un servidor anterior no tiene /estado: sin huella se relee siempre.
        estado = super().estado()
        if self.tiene_semestres:
            estado.update(self._pedir('GET', protocolo.RUTA_ESTADO))
        return estado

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
        if valores is not None and not self._tiene_autorizado:
            # Un servidor anterior rechazaría todo el guardado: estos quedan solo en esta PC.
            valores = {nombre: valor for nombre, valor in valores.items() if nombre not in AJUSTES_NUEVOS}
        datos = {'valores': valores, 'contrasena': contrasena}
        if contrasena_nueva:
            datos['contrasena_nueva'] = contrasena_nueva
        respuesta = self._pedir('PUT', protocolo.RUTA_CONFIGURACION, datos=datos)
        return respuesta.get('valores') or {}
