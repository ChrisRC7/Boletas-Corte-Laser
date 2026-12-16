"""Envía al servidor lo que se hizo sin conexión (sin UI).

`EnvioPendientes.enviar()` recorre lo pendiente de la copia local: libera los
números que no se usaron, crea las boletas nuevas y aplica los cambios. Las
reglas para comparar y juntar datos están en `sincronizacion.py`.

- Cada cosa se borra de lo pendiente solo cuando el servidor la confirmó, y se
  guarda en ese momento: si se corta a la mitad, se sigue donde quedó.
- Antes de crear una boleta se anota que se va a enviar. Si se pierde la
  respuesta, la próxima vez se busca en el servidor en lugar de crearla otra vez.
- Lo que no se puede resolver solo queda marcado con su `problema` y no se
  vuelve a enviar hasta que el operador decida o vuelva la conexión.
"""

from collections import namedtuple

from .repositorio_base import ID, BoletaCambiada, ErrorDatos, SinConexion, es_provisional, huella_boleta
from .sincronizacion import (buscar_enviada, campos_de, como_texto, diferencias, es_misma_boleta,
                             es_nombre_generado, fusionar, nombre_definitivo)

# Tipos de problema que esperan al operador.
CONFLICTO = "conflicto"   # Otra PC cambió los mismos campos.
SEMESTRE = "semestre"     # El semestre se cerró antes de enviarlo.
RECHAZADA = "rechazada"   # El servidor no la aceptó.

# Lo que se hizo. `nuevas`: [(número anterior, definitivo, nombre de la pieza)]; las otras dos, números.
Resultado = namedtuple('Resultado', 'nuevas actualizadas problemas')
# Una boleta nueva que ya recibió su número definitivo, por si sigue abierta con el anterior.
Registrada = namedtuple('Registrada', 'numero huella_anterior huella nombre')


class EnvioPendientes:

    def __init__(self, remoto, respaldo, candado, registradas, resultado):
        """`registradas` ({número anterior: Registrada}) y `resultado` se van llenando al enviar."""
        self._remoto = remoto
        self._respaldo = respaldo
        self._candado = candado
        self._registradas = registradas
        self._resultado = resultado
        self._semestre = None
        self._servidor = {}  # {número: boleta} que hay ahora en el servidor.

    def enviar(self):
        """Envía todo lo que no tiene `problema`. Lanza `SinConexion` si se corta (lo enviado ya quedó anotado)."""
        datos = self._respaldo.datos
        self._semestre = self._remoto.estado()['semestre']
        self._servidor = {int(b[ID]): b for b in self._remoto.all()}
        self._liberar_numeros()
        # El candado se toma para cada boleta: entre una y otra se puede seguir guardando.
        for lista, enviar in ((datos['altas'], self._enviar_alta), (datos['cambios'], self._enviar_cambio)):
            with self._candado:
                pendientes = sorted(lista, key=lambda p: p['numero'])
            for pendiente in pendientes:
                with self._candado:
                    if any(p is pendiente for p in lista) and not pendiente['problema']:
                        enviar(pendiente)

    def _liberar_numeros(self):
        numeros = self._respaldo.datos['liberar']
        while True:
            with self._candado:
                if not numeros:
                    return
                numero, semestre = numeros.pop(0)
                # Se borra antes de enviarla para no repetirla nunca: la segunda vez podría
                # soltar el número cuando ya lo tiene otra PC.
                self._respaldo.guardar()
            try:
                self._remoto.liberar_numero(numero, semestre)
            except SinConexion:
                raise
            except ErrorDatos:
                pass  # El número solo queda sin usar.

    def _marcar_problema(self, pendiente, tipo, mensaje, campos=(), huella=None):
        pendiente['problema'] = {'tipo': tipo, 'mensaje': mensaje, 'campos': list(campos), 'huella': huella}
        self._respaldo.guardar()
        self._resultado.problemas.append(pendiente['numero'])

    def _quitar(self, lista, pendiente):
        lista[:] = [p for p in lista if p is not pendiente]

    # --- Boletas nuevas -----------------------------------------------------
    def _enviar_alta(self, alta):
        numero = alta['numero']
        if alta['enviado']:
            guardada = buscar_enviada(alta['enviado']['registro'], alta['enviado']['conocidas'], self._servidor)
            if guardada is not None:
                self._registrar(alta, self._servidor[guardada])
                return
        if alta['semestre'] and self._semestre and alta['semestre'] != self._semestre:
            self._marcar_problema(alta, SEMESTRE,
                                  "Se creó sin conexión y, antes de enviarla, se cerró el semestre.")
            return
        envio = dict(alta['registro'])
        if es_nombre_generado(envio, numero):
            envio['Nombre_Pieza'] = ''  # Lleva el número: lo genera el servidor con el definitivo.
        if not (es_provisional(numero) or alta['sin_numero'] or numero in self._servidor):
            envio[ID] = numero  # Lo había reservado el servidor.
        alta['enviado'] = {'registro': campos_de(envio), 'conocidas': sorted(self._servidor)}
        self._respaldo.guardar()
        try:
            definitivo = self._remoto.add(envio, semestre=self._semestre)
        except SinConexion:
            raise
        except ErrorDatos as error:
            alta['enviado'] = None
            self._marcar_problema(alta, RECHAZADA, str(error))
            return
        self._servidor[definitivo] = dict(campos_de(envio), **{ID: definitivo})
        self._registrar(alta, self._servidor[definitivo])

    def _registrar(self, alta, guardada):
        """La boleta ya está en el servidor como `guardada`: deja de estar pendiente."""
        anterior, definitivo = alta['numero'], int(guardada[ID])
        nombre = como_texto(guardada.get('Nombre_Pieza'))
        datos = self._respaldo.datos
        self._quitar(datos['altas'], alta)
        # Si se cambió después de enviarla por primera vez, la diferencia va como un cambio aparte.
        ahora = dict(alta['registro'],
                     Nombre_Pieza=nombre_definitivo(alta['registro'], anterior, definitivo, nombre))
        faltan = {campo: valor for campo, valor in diferencias(ahora, guardada).items() if campo in guardada}
        if faltan:
            datos['cambios'].append({'numero': definitivo, 'base': dict(guardada), 'campos': faltan,
                                     'semestre': None, 'aceptada': None, 'problema': None})
        self._registradas[anterior] = Registrada(
            definitivo, huella_boleta(dict(alta['registro'], **{ID: anterior})), huella_boleta(guardada), nombre)
        self._respaldo.poner(guardada)
        self._respaldo.guardar()
        self._resultado.nuevas.append((anterior, definitivo, nombre))

    # --- Cambios a boletas que ya existían --------------------------------------
    def _enviar_cambio(self, cambio):
        numero, actual = cambio['numero'], self._servidor.get(cambio['numero'])
        otro_semestre = cambio['semestre'] and self._semestre and cambio['semestre'] != self._semestre
        if actual is None or (otro_semestre and not es_misma_boleta(cambio['base'], actual)):
            self._marcar_problema(cambio, SEMESTRE, "Se cambió sin conexión y, antes de enviar el cambio, se cerró "
                                                    "el semestre de esta boleta.")
            return
        aplicar, conflictos = fusionar(cambio['base'], cambio['campos'], actual)
        huella = huella_boleta(actual)
        if conflictos and cambio['aceptada'] != huella:
            self._marcar_problema(
                cambio, CONFLICTO, "Otra PC cambió los mismos datos de esta boleta.", huella=huella,
                campos=[[campo, cambio['campos'][campo], como_texto(actual.get(campo))] for campo in conflictos])
            return
        aplicar.update({campo: cambio['campos'][campo] for campo in conflictos})
        if aplicar:
            nueva = dict(actual, **aplicar)
            try:
                if not self._remoto.update(numero, campos_de(nueva), semestre=self._semestre, huella=huella):
                    return  # Ya no existe: la próxima revisión lo explica.
            except SinConexion:
                raise
            except BoletaCambiada:
                return  # Cambió justo ahora: se vuelve a comparar en la próxima revisión.
            except ErrorDatos as error:
                self._marcar_problema(cambio, RECHAZADA, str(error))
                return
            self._servidor[numero] = nueva
            self._respaldo.poner(nueva)
        self._quitar(self._respaldo.datos['cambios'], cambio)
        self._respaldo.guardar()
        self._resultado.actualizadas.append(numero)
