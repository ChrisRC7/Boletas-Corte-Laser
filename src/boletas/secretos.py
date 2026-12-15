"""Protege la clave del servidor para no guardarla en texto plano (sin UI).

En Windows se usa DPAPI (`CryptProtectData`), el mismo mecanismo con el que
Windows guarda contraseñas de navegadores y de redes Wi-Fi: el texto cifrado
solo se puede descifrar con la misma cuenta de Windows en la misma PC. Así,
aunque alguien copie `configuracion.json`, no puede leer la clave.

No necesita dependencias (solo `ctypes`). En otros sistemas no hay protección
disponible: `proteger` lanza `ErrorSecreto` y la clave se puede dar con la
variable de entorno `BOLETAS_CLAVE` (ver `ajustes.py`).
"""

import base64
import sys

# Prefijo que identifica cómo se protegió el valor guardado.
PREFIJO_DPAPI = "dpapi:"
# "Entropía" adicional propia de esta aplicación: otro programa de la misma
# cuenta de Windows no puede descifrar el valor sin conocerla.
_ENTROPIA = b"BoletasLAIMI/clave-servidor"
# No mostrar ningún diálogo de Windows al cifrar/descifrar.
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


class ErrorSecreto(OSError):
    """No se pudo proteger o recuperar la clave. El mensaje es apto para mostrarse."""


def disponible():
    """True si en este sistema se puede proteger la clave (Windows)."""
    return sys.platform == "win32"


def proteger(texto):
    """Devuelve `texto` cifrado para esta cuenta de Windows (como texto apto para JSON)."""
    if not disponible():
        raise ErrorSecreto("En este sistema no se puede guardar la clave del servidor de forma protegida. "
                           "Deje la clave vacía en la Configuración y defina la variable de entorno "
                           "BOLETAS_CLAVE.")
    cifrado = _dpapi(texto.encode("utf-8"), cifrar=True)
    return PREFIJO_DPAPI + base64.b64encode(cifrado).decode("ascii")


def recuperar(valor):
    """Descifra un valor guardado con `proteger`. Lanza `ErrorSecreto` si no se puede."""
    if not str(valor).startswith(PREFIJO_DPAPI):
        raise ErrorSecreto("La clave guardada tiene un formato desconocido.")
    if not disponible():
        raise ErrorSecreto("La clave guardada solo se puede leer en Windows.")
    try:
        cifrado = base64.b64decode(str(valor)[len(PREFIJO_DPAPI):].encode("ascii"), validate=True)
    except ValueError:
        raise ErrorSecreto("La clave guardada está dañada.") from None
    return _dpapi(cifrado, cifrar=False).decode("utf-8")


# --- DPAPI (Windows) -------------------------------------------------------------
def _dpapi(datos, cifrar):
    """Llama a CryptProtectData / CryptUnprotectData con `datos` (bytes) y devuelve bytes."""
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(contenido):
        buffer = ctypes.create_string_buffer(contenido, len(contenido))
        return DataBlob(len(contenido), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    funcion = crypt32.CryptProtectData if cifrar else crypt32.CryptUnprotectData
    funcion.argtypes = [ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.POINTER(DataBlob),
                        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob)]
    funcion.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    entrada, _buffer_entrada = blob(datos)
    entropia, _buffer_entropia = blob(_ENTROPIA)
    salida = DataBlob()
    if not funcion(ctypes.byref(entrada), None, ctypes.byref(entropia), None, None,
                   _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(salida)):
        codigo = ctypes.get_last_error()
        if cifrar:
            raise ErrorSecreto("Windows no pudo proteger la clave del servidor (error %d)." % codigo)
        raise ErrorSecreto("No se pudo leer la clave guardada del servidor (error %d). Si se guardó con "
                           "otra cuenta de Windows o en otra PC, escríbala de nuevo en ⚙ Configuración."
                           % codigo)
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(salida.pbData, ctypes.c_void_p))
