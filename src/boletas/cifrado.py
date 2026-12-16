"""Cifra la copia local de las boletas con la clave del servidor (sin UI).

La copia local tiene los mismos datos personales que la Jetson, así que se
protege con la misma clave: de ella se deriva la llave (scrypt, con sal) y el
contenido va en AES-256-GCM, que además detecta cualquier alteración. Sin la
clave el archivo no se puede leer, ni en esta PC ni en otra.

Si el servidor no pide clave no hay contraseña de la que partir: se usa una
llave al azar guardada en el mismo archivo, protegida con la cuenta de Windows
(`secretos.py`).
"""

import hashlib
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import secretos

_FORMATO = 1
# Costo de scrypt: unas décimas de segundo y 32 MB por intento (frena a quien pruebe claves).
_SCRYPT = {'n': 2 ** 15, 'r': 8, 'p': 1, 'maxmem': 64 * 1024 * 1024, 'dklen': 32}


class ErrorCifrado(Exception):
    """No se pudo cifrar o descifrar. El mensaje es apto para mostrarse."""


class Cofre:
    """Cifra y descifra con una clave. La llave derivada se guarda en memoria: scrypt solo corre una vez."""

    def __init__(self, clave):
        self._clave = str(clave or '')
        self._sal = None
        self._llave = None
        self._protegida = None  # Solo sin clave: la llave al azar, protegida por Windows.

    def _derivar(self, secreto, sal):
        self._sal, self._llave = sal, hashlib.scrypt(secreto.encode('utf-8'), salt=sal, **_SCRYPT)

    def _preparar(self):
        if self._llave is not None:
            return
        secreto = self._clave
        if not secreto:
            secreto = os.urandom(32).hex()
            try:
                self._protegida = secretos.proteger(secreto)
            except secretos.ErrorSecreto:
                raise ErrorCifrado("El servidor no tiene clave y este sistema no puede proteger la copia "
                                   "local.") from None
        self._derivar(secreto, os.urandom(16))

    def cifrar(self, contenido):
        """Encabezado JSON (una línea) + contenido cifrado. El encabezado va autenticado."""
        self._preparar()
        nonce = os.urandom(12)
        datos = {'formato': _FORMATO, 'sal': self._sal.hex(), 'nonce': nonce.hex()}
        if self._protegida:
            datos['llave'] = self._protegida
        encabezado = json.dumps(datos).encode('ascii')
        return encabezado + b"\n" + AESGCM(self._llave).encrypt(nonce, contenido, encabezado)

    def descifrar(self, archivo):
        """Contenido original. Lanza `ErrorCifrado` si la clave no es la misma o el archivo está dañado."""
        encabezado, _, cifrado = archivo.partition(b"\n")
        try:
            datos = json.loads(encabezado.decode('ascii'))
            formato, sal, nonce = datos['formato'], bytes.fromhex(datos['sal']), bytes.fromhex(datos['nonce'])
            protegida = datos.get('llave')
        except (ValueError, KeyError, TypeError, AttributeError):
            raise ErrorCifrado("La copia local está dañada.") from None
        if formato != _FORMATO:
            raise ErrorCifrado("La copia local es de otra versión de la aplicación.")
        try:
            secreto = secretos.recuperar(protegida) if protegida else self._clave
            self._derivar(secreto, sal)
            contenido = AESGCM(self._llave).decrypt(nonce, cifrado, encabezado)
        except (InvalidTag, ValueError, secretos.ErrorSecreto):
            self._sal = self._llave = None
            raise ErrorCifrado("La copia local está protegida con otra clave del servidor, o está dañada.") from None
        if self._clave and protegida:
            self._sal = self._llave = None  # Antes no había clave: lo próximo se cifra con la de ahora.
        else:
            self._protegida = protegida
        return contenido
