"""Certificado HTTPS del servidor de boletas (sin UI).

La Jetson crea su propio certificado la primera vez que arranca con `--https`,
en la carpeta `tls/` junto a la base de datos. Como no lo firma ninguna
entidad conocida, cada PC lo reconoce por su **huella** (SHA-256), que el
operador confirma una sola vez (ver `conexion_segura.py`). La llave privada no
sale de la Jetson y solo la puede leer su dueño.

Si se borra la carpeta `tls/` se crea otro certificado, y todas las PCs
volverán a pedir que se confirme la huella.

Usa el programa `openssl` (viene con Ubuntu) solo para crearlo. Compatible con
Python 3.6 (lo importa el servidor de la Jetson).
"""

import hashlib
import os
import ssl
import subprocess

CARPETA = "tls"
ARCHIVO_CERTIFICADO = "servidor.crt"
ARCHIVO_LLAVE = "servidor.key"
DIAS_VALIDEZ = 7300


class ErrorCertificado(Exception):
    """No se pudo crear o leer el certificado. El mensaje es apto para mostrarse."""


def huella(der):
    """Huella SHA-256 de un certificado (bytes DER) como 'AB:CD:...'."""
    resumen = hashlib.sha256(der).hexdigest().upper()
    return ":".join(resumen[i:i + 2] for i in range(0, len(resumen), 2))


def preparar(carpeta):
    """(contexto TLS del servidor, huella), con el certificado de `carpeta`/tls; si no hay, lo crea."""
    destino = os.path.join(carpeta, CARPETA)
    certificado = os.path.join(destino, ARCHIVO_CERTIFICADO)
    llave = os.path.join(destino, ARCHIVO_LLAVE)
    try:
        if not os.path.exists(certificado) or not os.path.exists(llave):
            _crear(destino, certificado, llave)
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.options |= ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1
        contexto.load_cert_chain(certificado, llave)
        with open(certificado, encoding="ascii") as archivo:
            der = ssl.PEM_cert_to_DER_cert(archivo.read().strip())
    except (OSError, ValueError) as error:  # ssl.SSLError es un OSError.
        raise ErrorCertificado("No se pudo preparar el certificado HTTPS en %s: %s" % (destino, error))
    return contexto, huella(der)


def _crear(destino, certificado, llave):
    mascara = os.umask(0o077)  # La llave privada, solo para el dueño.
    try:
        os.makedirs(destino, exist_ok=True)
        proceso = subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256",
             "-days", str(DIAS_VALIDEZ), "-subj", "/CN=boletas-laimi",
             "-keyout", llave + ".tmp", "-out", certificado + ".tmp"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if proceso.returncode != 0:
            raise ErrorCertificado("openssl no pudo crear el certificado: %s"
                                   % proceso.stderr.decode("utf-8", "replace").strip()[-300:])
        os.replace(llave + ".tmp", llave)
        os.replace(certificado + ".tmp", certificado)
    finally:
        os.umask(mascara)
