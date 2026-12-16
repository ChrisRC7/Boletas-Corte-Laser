"""Botón «✉ …» que abre en Outlook el correo de notificación de una fase.

Junta los datos del formulario, revisa que no falte nada (`correos.faltantes`),
arma el correo (`correos.armar`) y lo abre como borrador en Outlook
(`outlook.abrir_borrador`) en segundo plano. Cuando el borrador se abrió,
llama a `al_abrir()` para que la fase marque su casilla de "correo enviado".
"""

from .. import correos, outlook
from ..repositorio_base import es_provisional
from . import dialogos


def boton_correo(section, tipo, texto, al_abrir=None, antes=None):
    """Crea (sin ubicar) el botón del correo `tipo` (ver `correos`).

    `antes()` (opcional) se llama justo antes de armar el correo, p. ej. para
    poner la fecha y hora de ahora si están vacías.
    """
    boton = section.boton_fase(texto)

    def abrir():
        if antes:
            antes()
        form = section.form
        if es_provisional(form.numero):
            dialogos.aviso(form, "Boleta sin número definitivo",
                           "Esta boleta se creó sin conexión y su número es provisional: el correo llevaría un número "
                           "equivocado.\n\nEspere a que se sincronice, ciérrela y vuelva a abrirla.")
            return
        datos = {clave: var.get() for clave, var in form.vars.items()}
        datos['ID Boleta'] = form.numero
        faltan = correos.faltantes(tipo, datos)
        if faltan:
            dialogos.aviso(form, "Faltan datos para el correo",
                           "Complete estos datos antes de abrir el correo:\n\n"
                           + "\n".join(f"• {campo}" for campo in faltan))
            return
        correo = correos.armar(tipo, datos)
        boton.setEnabled(False)
        boton.setText("Abriendo Outlook…")

        def tarea():
            try:
                outlook.abrir_borrador(correo)
            except outlook.OutlookError as error:
                return error
            return None

        def terminar(error):
            boton.setEnabled(True)
            boton.setText(texto)
            if error:
                dialogos.error(form, "Outlook", str(error))
            elif al_abrir:
                al_abrir()

        form.en_segundo_plano(tarea, terminar)

    boton.clicked.connect(lambda _marcado=False: abrir())
    return boton
