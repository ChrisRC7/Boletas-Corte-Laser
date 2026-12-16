"""Servidor de boletas para la Jetson: dueño único de la base de datos SQLite.

Las PCs del laboratorio no abren el archivo `.db`: le piden los datos a este
servidor por HTTP (`repositorio_remoto.py`). Así solo un proceso escribe en
SQLite y el número de cada boleta nueva se reserva aquí, dentro de una
transacción, en cuanto una PC abre el formulario: si dos PCs crean una boleta
al mismo tiempo, una recibe el 4 y la otra el 5, nunca las dos el 4.

Uso (en la Jetson, desde la carpeta `src`):

    python3 -m boletas.servidor --db /ruta/control_impresiones.db [--puerto 8765] [--clave CLAVE]

o con `jetson/iniciar_servidor.sh`, que usa la carpeta `datos/` junto al
programa (ver `jetson/boletas-servidor.service` para arrancarlo con la Jetson).

También guarda la configuración compartida de las PCs (precio, colores,
impresoras...) junto a la base de datos; ver `configuracion_compartida.py`.
Con `--https` la conexión va cifrada (ver `certificado.py`). Por el mismo puerto
se siguen aceptando conexiones HTTP, para que una PC con la app anterior no se
quede fuera mientras se actualiza; con `--solo-https` se rechazan.

Diez claves (o contraseñas) equivocadas en un minuto desde una misma dirección
la bloquean hasta que pase ese minuto (`intentos.py`).

`--definir-contrasena-config` pide la contraseña nueva de esa configuración
por la consola, la guarda y termina.

Escucha en todas las interfaces (red local y Tailscale). Solo usa la
biblioteca estándar (no necesita PySide6 ni openpyxl, salvo para importar un
Excel antiguo) y es compatible con Python 3.6, la versión de las Jetson Nano
con JetPack 4.
"""

import argparse
import getpass
import gzip
import hmac
import json
import os
import socket
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from . import certificado, config, protocolo
from .configuracion_compartida import AlmacenConfiguracion, ContrasenaIncorrecta, ErrorConfiguracion
from .intentos import FrenoIntentos
from .repository import BoletaRepository
from .repositorio_base import BoletaCambiada, ContrasenaRechazada, ErrorDatos

# Tamaño máximo aceptado para el cuerpo de una petición (una boleta ocupa unos pocos KB).
MAX_CUERPO = 5 * 1024 * 1024
# Las respuestas más grandes que esto (la lista de boletas) se comprimen si el cliente lo acepta.
MIN_COMPRIMIR = 2048
# Segundos para completar el saludo TLS de una conexión nueva.
ESPERA_SALUDO = 10
# Primer byte de una conexión TLS (ninguna petición HTTP empieza así).
_INICIO_TLS = b"\x16"


class _ErrorPeticion(Exception):
    """Petición inválida: se responde con `estado` y el mensaje."""

    def __init__(self, estado, mensaje):
        super().__init__(mensaje)
        self.estado = estado


class ServidorBoletas(socketserver.ThreadingMixIn, HTTPServer):
    """HTTPServer que atiende cada petición en su hilo (ThreadingHTTPServer es de Python 3.7)."""

    daemon_threads = True
    allow_reuse_address = True
    # Conexiones en espera (el valor por defecto, 5, rechaza conexiones si
    # varias PCs refrescan a la vez).
    request_queue_size = 128

    def __init__(self, direccion, repositorio, clave="", almacen=None, contexto_tls=None, solo_https=False):
        HTTPServer.__init__(self, direccion, _Manejador)
        self.repo = repositorio
        self.clave = clave or ""
        # Configuración compartida entre las PCs (junto a la base de datos).
        self.almacen = almacen or AlmacenConfiguracion(_carpeta_de(repositorio.db_file))
        # SQLite ya serializa las escrituras (BEGIN IMMEDIATE); este candado evita
        # además que los hilos de este proceso esperen el bloqueo del archivo.
        self.candado_escritura = threading.Lock()
        self.contexto_tls = contexto_tls  # None = solo HTTP.
        self.solo_https = solo_https
        self.fallos_clave = FrenoIntentos()
        self.fallos_contrasena = FrenoIntentos()

    def handle_error(self, request, client_address):
        """Una conexión cortada o un saludo TLS fallido no merece un volcado completo en la bitácora."""
        error = sys.exc_info()[1]
        if isinstance(error, OSError):
            sys.stderr.write("%s - conexión interrumpida: %s\n" % (client_address[0], error))
        else:
            super().handle_error(request, client_address)


class _Manejador(BaseHTTPRequestHandler):
    """Traduce cada petición HTTP a una llamada del repositorio."""

    server_version = "BoletasLAIMI/%d" % protocolo.VERSION
    # HTTP/1.1: la conexión queda abierta para la siguiente petición de esa PC, que
    # así tarda la mitad. Se cierra tras `timeout` segundos sin uso.
    protocol_version = "HTTP/1.1"
    timeout = 90
    # Cada respuesta sale junta y sin esperar (si no, el sistema retrasa la segunda parte).
    wbufsize = -1
    disable_nagle_algorithm = True
    _cuerpo_leido = False
    cifrada = False

    # --- Conexión -----------------------------------------------------------
    def setup(self):
        # Aquí ya se está en el hilo de esta conexión: un cliente lento no detiene a los demás.
        contexto = self.server.contexto_tls
        if contexto is not None:
            self.request.settimeout(ESPERA_SALUDO)
            if self.request.recv(1, socket.MSG_PEEK) == _INICIO_TLS:
                self.request = contexto.wrap_socket(self.request, server_side=True)
                self.cifrada = True
        super().setup()

    def finish(self):
        try:
            super().finish()
        finally:
            if self.cifrada:
                self.request.close()  # El servidor solo cierra la conexión original.

    def address_string(self):
        """En la bitácora se distingue qué PCs siguen conectándose sin cifrar."""
        return self.client_address[0] + ("" if self.cifrada or not self.server.contexto_tls else " (sin cifrar)")

    # --- Métodos HTTP -------------------------------------------------------
    def do_GET(self):
        self._atender(self._get)

    def do_POST(self):
        self._atender(self._post)

    def do_PUT(self):
        self._atender(self._put)

    def do_DELETE(self):
        self._atender(self._delete)

    # --- Rutas --------------------------------------------------------------
    def _get(self, ruta, consulta):
        repo = self.server.repo
        if ruta == protocolo.RUTA_SALUD:
            return {"version": protocolo.VERSION, "configuracion": True, "semestres": True, "apertura": True,
                    "autorizado": True, "bandejas": True}
        if ruta == protocolo.RUTA_ESTADO:
            return repo.estado()
        if ruta == protocolo.RUTA_SEMESTRES:
            semestres, con_contrasena = repo.semestres()
            return {"semestres": semestres, "con_contrasena": con_contrasena}
        if ruta.startswith(protocolo.RUTA_SEMESTRES + "/") and ruta.endswith(protocolo.RUTA_BOLETAS):
            return repo.boletas_de_semestre(ruta[len(protocolo.RUTA_SEMESTRES) + 1:-len(protocolo.RUTA_BOLETAS)])
        if ruta == protocolo.RUTA_CONFIGURACION:
            almacen = self.server.almacen
            return {"valores": almacen.leer(), "con_contrasena": almacen.tiene_contrasena()}
        if ruta == protocolo.RUTA_BOLETAS:
            fase = consulta.get("fase")
            return repo._de_fase(fase) if fase is not None else repo.all()
        if ruta.startswith(protocolo.RUTA_BOLETAS + "/"):
            boleta = repo.get_by_id(self._id_de(ruta))
            if boleta is None:
                raise _ErrorPeticion(404, "La boleta no existe.")
            return boleta
        if ruta == protocolo.RUTA_SIGUIENTE:
            return {"id": repo.get_next_id()}
        if ruta == protocolo.RUTA_NUMERO_IMPRESION:
            try:
                boleta_id = int(consulta.get("id", ""))
            except ValueError:
                raise _ErrorPeticion(400, "Falta el número de boleta.")
            return {"numero": repo.numero_impresion(consulta.get("carne", ""), boleta_id)}
        raise _ErrorPeticion(404, "Ruta desconocida: %s" % ruta)

    def _post(self, ruta, consulta):
        if ruta == protocolo.RUTA_RESERVAS:
            with self.server.candado_escritura:
                return {"id": self.server.repo.reservar_numero()}
        if ruta == protocolo.RUTA_APERTURA:
            return self._abrir_boleta(self._cuerpo())
        if ruta == protocolo.RUTA_SEMESTRES:
            return self._cerrar_semestre(self._cuerpo())
        if ruta.startswith(protocolo.RUTA_SEMESTRES + "/") and ruta.endswith(protocolo.SUFIJO_REABRIR):
            return self._reabrir_semestre(
                ruta[len(protocolo.RUTA_SEMESTRES) + 1:-len(protocolo.SUFIJO_REABRIR)], self._cuerpo())
        if ruta != protocolo.RUTA_BOLETAS:
            raise _ErrorPeticion(404, "Ruta desconocida: %s" % ruta)
        registro = self._cuerpo()
        with self.server.candado_escritura:
            nuevo = self.server.repo.add(registro, semestre=consulta.get("semestre"))
        return {"id": nuevo, "registro": registro}

    def _put(self, ruta, consulta):
        if ruta == protocolo.RUTA_CONFIGURACION:
            return self._guardar_configuracion(self._cuerpo())
        if not ruta.startswith(protocolo.RUTA_BOLETAS + "/"):
            raise _ErrorPeticion(404, "Ruta desconocida: %s" % ruta)
        boleta_id = self._id_de(ruta)
        campos = self._cuerpo()
        with self.server.candado_escritura:
            encontrada = self.server.repo.update(boleta_id, campos, semestre=consulta.get("semestre"),
                                                 huella=consulta.get("huella"))
        return {"encontrada": bool(encontrada)}

    def _delete(self, ruta, consulta):
        if not ruta.startswith(protocolo.RUTA_RESERVAS + "/"):
            raise _ErrorPeticion(404, "Ruta desconocida: %s" % ruta)
        boleta_id = self._id_de(ruta)
        with self.server.candado_escritura:
            liberada = self.server.repo.liberar_numero(boleta_id, semestre=consulta.get("semestre"))
        return {"liberada": bool(liberada)}

    def _guardar_configuracion(self, datos):
        try:
            with self.server.candado_escritura:
                self._frenar(self.server.fallos_contrasena)
                valores = self.server.almacen.guardar(datos.get("valores"), str(datos.get("contrasena") or ""),
                                                      str(datos.get("contrasena_nueva") or "") or None)
        except ContrasenaIncorrecta as error:
            self.server.fallos_contrasena.registrar_fallo(self.client_address[0])
            # Frena a quien pruebe contraseñas al azar (fuera del candado: no detiene a las demás PCs).
            time.sleep(1)
            raise _ErrorPeticion(403, str(error))
        except ErrorConfiguracion as error:
            raise _ErrorPeticion(400, str(error))
        self.log_message("Configuración compartida guardada desde %s", self.client_address[0])
        return {"valores": valores}

    def _abrir_boleta(self, datos):
        try:
            boleta_id, copiar_de = (int(datos[c]) if datos.get(c) else None for c in ("id", "copiar_de"))
        except (TypeError, ValueError):
            raise _ErrorPeticion(400, "Número de boleta inválido.")
        with self.server.candado_escritura:
            apertura = self.server.repo.abrir_boleta(boleta_id, copiar_de)
        almacen = self.server.almacen
        apertura["configuracion"] = [almacen.leer(), almacen.tiene_contrasena()]
        return apertura

    def _con_contrasena(self, datos, operacion):
        """`operacion(contraseña, contraseña nueva o None)` bajo el candado; 403 si no coincide."""
        try:
            with self.server.candado_escritura:
                self._frenar(self.server.fallos_contrasena)
                return operacion(str(datos.get("contrasena") or ""), str(datos.get("contrasena_nueva") or "") or None)
        except ContrasenaRechazada as error:
            self.server.fallos_contrasena.registrar_fallo(self.client_address[0])
            time.sleep(1)  # Igual que en la configuración: frena a quien pruebe contraseñas.
            raise _ErrorPeticion(403, str(error))

    def _reabrir_semestre(self, semestre_id, datos):
        semestre, guardado = self._con_contrasena(datos, lambda contrasena, nueva: self.server.repo.reabrir_semestre(
            semestre_id, contrasena, nueva, datos.get("nombre_actual")))
        self.log_message("Semestre %s reabierto desde %s (%d boletas)", semestre["id"], self.client_address[0],
                         semestre["boletas"])
        return {"semestre": semestre, "guardado": guardado}

    def _cerrar_semestre(self, datos):
        semestre = self._con_contrasena(datos, lambda contrasena, nueva: self.server.repo.cerrar_semestre(
            datos.get("nombre"), contrasena, nueva))
        self.log_message("Semestre %s cerrado desde %s (%d boletas)", semestre["id"], self.client_address[0],
                         semestre["boletas"])
        return {"semestre": semestre}

    # --- Ayudantes ----------------------------------------------------------
    def _atender(self, accion):
        self._cuerpo_leido = False
        try:
            if self.server.solo_https and not self.cifrada:
                raise _ErrorPeticion(426, "El servidor solo acepta conexiones cifradas (HTTPS). "
                                          "Actualice la aplicación en esta PC.")
            self._revisar_clave()
            partes = urlsplit(self.path)
            consulta = {clave: valores[-1] for clave, valores in parse_qs(partes.query).items()}
            self._responder(200, accion(unquote(partes.path).rstrip("/") or "/", consulta))
        except _ErrorPeticion as error:
            self._responder(error.estado, {"error": str(error)})
        except BoletaCambiada as error:
            self._responder(409, {"error": str(error)})
        except ErrorDatos as error:
            self._responder(500, {"error": str(error)})
        except Exception as error:  # Nunca tumbar el servidor por una petición.
            self.log_error("Error inesperado: %r", error)
            self._responder(500, {"error": "Error inesperado en el servidor: %s" % error})

    def _frenar(self, freno):
        """429 si esta dirección ya falló demasiadas veces (aunque ahora acierte: si no, lo sabría)."""
        espera = freno.espera(self.client_address[0])
        if espera:
            raise _ErrorPeticion(429, "Demasiados intentos fallidos desde esta PC. Espere %d s y vuelva a "
                                      "intentarlo." % espera)

    def _revisar_clave(self):
        clave = self.server.clave
        if not clave:
            return
        self._frenar(self.server.fallos_clave)
        recibida = self.headers.get(protocolo.CABECERA_CLAVE, "")
        if not hmac.compare_digest(recibida.encode("utf-8"), clave.encode("utf-8")):
            self.server.fallos_clave.registrar_fallo(self.client_address[0])
            raise _ErrorPeticion(401, "La clave del servidor no coincide. Revise «Clave del servidor» "
                                      "en ⚙ Configuración.")

    @staticmethod
    def _id_de(ruta):
        try:
            return int(ruta.rsplit("/", 1)[1])
        except ValueError:
            raise _ErrorPeticion(400, "Número de boleta inválido.")

    def _cuerpo(self):
        try:
            largo = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            largo = -1
        if largo < 0 or largo > MAX_CUERPO:
            raise _ErrorPeticion(400, "Petición demasiado grande o sin largo.")
        try:
            contenido = self.rfile.read(largo)
            self._cuerpo_leido = True
            datos = json.loads(contenido.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise _ErrorPeticion(400, "Los datos enviados no son JSON válido.")
        if not isinstance(datos, dict):
            raise _ErrorPeticion(400, "Se esperaba un objeto JSON.")
        return datos

    def _responder(self, estado, contenido):
        cuerpo = json.dumps(contenido, ensure_ascii=False).encode("utf-8")
        comprimir = len(cuerpo) >= MIN_COMPRIMIR and "gzip" in self.headers.get("Accept-Encoding", "")
        if comprimir:
            cuerpo = gzip.compress(cuerpo, 2)
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if comprimir:
            self.send_header("Content-Encoding", "gzip")
        if not self._cuerpo_leido and self.headers.get("Content-Length", "0").strip() != "0":
            # Quedó sin leer parte de la petición: se confundiría con la siguiente.
            self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)


def _carpeta_de(db_file):
    return os.path.dirname(os.path.abspath(db_file))


def definir_contrasena_config(db_file):
    """Pide por la consola la contraseña nueva de la configuración compartida y la guarda (hash)."""
    almacen = AlmacenConfiguracion(_carpeta_de(db_file))
    nueva = getpass.getpass("Contraseña nueva de la configuración: ")
    if nueva != getpass.getpass("Repítala: "):
        print("Las contraseñas no coinciden; no se cambió nada.", file=sys.stderr)
        return 1
    try:
        almacen.definir_contrasena(nueva)
    except ErrorConfiguracion as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Contraseña de la configuración guardada en %s." % almacen.ruta_contrasena)
    return 0


def crear_servidor(db_file, puerto=None, clave="", host="0.0.0.0", contexto_tls=None, solo_https=False):
    """Prepara la base de datos (crea / migra / importa el Excel) y devuelve el servidor listo."""
    repo = BoletaRepository(db_file=db_file)
    repo.load()
    servidor = ServidorBoletas((host, config.SERVIDOR_PUERTO if puerto is None else puerto), repo, clave,
                               contexto_tls=contexto_tls, solo_https=solo_https)
    return servidor


def main(argumentos=None):
    parser = argparse.ArgumentParser(description="Servidor de boletas del LAIMI (para la Jetson).")
    parser.add_argument("--db", default=config.DB_FILE, help="archivo SQLite de las boletas")
    parser.add_argument("--excel", default=None,
                        help="Excel antiguo a importar si la base de datos todavía no existe")
    parser.add_argument("--puerto", type=int, default=config.SERVIDOR_PUERTO)
    parser.add_argument("--host", default="0.0.0.0", help="interfaz donde escuchar (todas por defecto)")
    parser.add_argument("--clave", default=os.environ.get("BOLETAS_CLAVE", ""),
                        help="clave que deben enviar las PCs (por defecto, la variable BOLETAS_CLAVE; "
                             "vacío = sin clave)")
    parser.add_argument("--https", action="store_true",
                        help="cifrar la conexión (crea el certificado la primera vez); también acepta HTTP")
    parser.add_argument("--solo-https", action="store_true",
                        help="como --https, pero rechaza a las PCs que se conecten sin cifrar")
    parser.add_argument("--definir-contrasena-config", action="store_true",
                        help="pide la contraseña nueva de la configuración compartida, la guarda y termina")
    args = parser.parse_args(argumentos)

    if args.definir_contrasena_config:
        return definir_contrasena_config(args.db)

    if args.excel:
        config.EXCEL_FILE = args.excel
    try:
        contexto, huella = (certificado.preparar(_carpeta_de(args.db)) if args.https or args.solo_https
                            else (None, ""))
        servidor = crear_servidor(args.db, args.puerto, args.clave, args.host, contexto, args.solo_https)
    except certificado.ErrorCertificado as error:
        print(str(error), file=sys.stderr)
        return 1
    except ErrorDatos as error:
        print("No se pudo abrir la base de datos: %s" % error, file=sys.stderr)
        return 1
    if servidor.repo.importadas is not None:
        print("Se importaron %d boletas del Excel." % servidor.repo.importadas)
    print("Servidor de boletas en %s://%s:%d  (base de datos: %s)"
          % ("https" if contexto else "http", args.host, args.puerto, args.db))
    if contexto:
        print("Huella del certificado: %s" % huella)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
