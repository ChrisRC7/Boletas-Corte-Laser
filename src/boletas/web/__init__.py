"""Portal web de seguimiento para estudiantes (solo lectura).

Cada estudiante escribe su carné y ve, desde el teléfono o la computadora, en
qué fase va cada una de sus impresiones y su historial. Está pensado para
correr en un equipo siempre encendido del laboratorio (p. ej. la Jetson) que
tenga acceso a la misma base de datos SQLite que usa la aplicación de
escritorio.

    app.py       -> aplicación WSGI: rutas, API JSON y archivos de la página
    limite.py    -> límite de consultas por dirección IP
    servidor.py  -> arranque del servidor y opciones de la línea de comandos
    estatico/    -> la página (HTML, CSS, JavaScript, icono y manifiesto)

No importa nada de la interfaz de escritorio (Qt) ni escribe en la base de
datos: la abre en modo de solo lectura. Lo que se muestra de cada boleta lo
decide `boletas/seguimiento.py`.
"""
