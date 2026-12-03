# Control de Impresiones — Boletas de Corte Láser 🖨️ 

Aplicación de escritorio (PySide6 / Qt) para gestionar las **boletas de impresión 3D
/ corte láser** del LAIMI. Permite registrar cada solicitud y seguirla a lo
largo de sus **6 fases**, desde la recepción hasta la entrega (o cancelación).
Los datos se guardan en una base de datos **SQLite** (`control_impresiones.db`)
**en el momento** en que se crea, edita o borra una boleta. Cada cambio toca
solo la fila de esa boleta, así que varias PCs pueden usar la misma base de
datos (en una carpeta compartida) sin pisarse los cambios. Si no se puede
guardar, la app avisa y el formulario queda abierto para reintentar.

Si en la carpeta hay un `control_impresiones.xlsx` de versiones anteriores y
todavía no existe la base de datos, sus boletas **se importan solas** la primera
vez; el Excel no se modifica y queda como respaldo.

**Herramientas ▾ → 📊 Exportar reporte a Excel…** genera un Excel con el resumen del servicio
(indicadores y gráficos), las estadísticas por fase, uso, material, mes,
impresora, carrera y operador, el detalle completo de las boletas, los usuarios
y los fallos de impresión.

Los estudiantes pueden ver **en qué fase va cada impresión y su historial**
desde el teléfono o la computadora con el **portal web de seguimiento**: escriben
su carné y listo (ver [📱 Portal web para estudiantes](#-portal-web-para-estudiantes)).

El formulario de cada boleta imita la **boleta impresa**: todas las fases están
en una sola vista, una debajo de otra, cada una con su barra de color que se
**despliega u oculta** al hacer clic.

### La ventana principal

```
LAIMI  CONTROL DE IMPRESIONES               [Herramientas ▾] [✚ Nueva boleta]
Buscar por [campo ▾] [texto…]                       [Buscar] [✕ Quitar búsqueda]
Ver fase  [Todos (22)] [1. Recepción (3)] [2. Revisión (3)] …
┌ Boleta │ Usuario │ Cuenta │ Recibida │ Fase actual │ Tipo de uso ┐
└──────────────────────────────────────────────────────────────────┘
22 boletas en la lista…     Boleta 3: Ana…  [⧉ Nueva boleta con estos datos] [Abrir boleta]
```

- Arriba solo está la acción principal, **✚ Nueva boleta** (`Ctrl+N`). Lo de
  uso ocasional está agrupado en **Herramientas ▾**: Orden de impresión del
  día, Historial y demanda de material, Exportar reporte a Excel y
  Configuración.
- **Buscar**: se elige el campo, se escribe y se pulsa Enter (`Ctrl+F` lleva
  al cuadro; `Esc` o **✕ Quitar búsqueda** vuelve a mostrar todas). Buscar sin
  texto muestra todas, sin ventana de aviso.
- **Ver fase**: cada pastilla muestra cuántas boletas hay en esa fase.
- Una boleta se abre con **doble clic**, **Enter** o **Abrir boleta**. La barra
  inferior dice qué boleta está elegida; sus botones se activan al elegir una.
  El **clic derecho** en una fila muestra las mismas acciones.
- Si la lista queda vacía (búsqueda sin resultados, fase sin boletas) se
  explica en la tabla qué pasó y qué hacer.

Todas las ventanas siguen el mismo orden: título de color arriba y, abajo,
acciones de apoyo a la izquierda y **Cerrar/Cancelar + la acción principal**
en la esquina derecha (Guardar cambios, Guardar configuración, Imprimir orden,
Abrir boleta). La acción principal se ve atenuada mientras no se puede usar.
Las ventanas abren con un tamaño que cabe en la pantalla (también en laptops
de 768 px de alto) y, si una tabla no cabe a lo ancho, aparece una barra para
desplazarse a las columnas de la derecha.

---

## 🎯 ¿Qué hace?

- Registra boletas con todos los datos del usuario y de la pieza.
- Acompaña cada boleta por sus fases, **validando los campos obligatorios** al
  avanzar de fase y al guardar.
- Calcula automáticamente el **precio** según los gramos de material.
- Permite **buscar** (por ID, carné, operador o cuenta) y **filtrar por fase**.
- En las fases de Revisión e Impresión ordena por **prioridad de impresión**
  (Curso y Evento → Asistencia → Personal; a igual prioridad, por fecha de recepción).
- Registra una lista de **fallos de impresión** con fecha, hora y operador. Una
  vez registrado, un fallo **no se puede eliminar** (queda en el historial de la boleta).
- Tiene un campo de **notas de impresión** en la Fase 3.
- **Las boletas no se pueden borrar** desde la aplicación: así no se pierde
  ninguna ni su historial de impresiones. Una boleta que no sigue se pasa a la
  fase de Cancelación con su motivo.
- **↩ Regresar a Impresión** (en el Despegado y la Entrega): devuelve la pieza
  a la Impresión para volver a imprimirla. Hay que escribir el **motivo** (y el
  operador). El intento anterior (impresora, operador, fecha, filamento,
  gramos, tiempo y datos del despegado/entrega) queda archivado en la boleta
  —se ve en la Fase 3, en «Reimpresiones»— y en el historial de impresiones;
  se vacían los datos de Impresión, Despegado y Entrega para registrar la
  impresión nueva. Se confirma con «Guardar cambios».
- **Autocompleta con el Active Directory** (solo lectura):
  - En **OPERADOR** se puede escribir el usuario del correo (con o sin
    `@estudiantec.cr`) o el carné: se sustituye por el nombre completo.
    Un nombre con espacios se deja tal cual.
  - Al escribir la **cuenta** o el **carné** en la Recepción se llenan nombre del
    usuario, cuenta, carrera, carné y teléfono: primero con los datos de boletas anteriores del
    mismo usuario y, si no tiene, con los del AD.
  - En **NOMBRE DEL USUARIO** también se puede escribir el correo o el carné: se
    pasan a su campo, se autocompleta todo y el nombre se sustituye por el real.
  - Si se cambia el carné o la cuenta por los de **otra persona**, sus datos
    reemplazan a los anteriores (no hace falta borrar los campos a mano).
- **Nombre del archivo** automático: `boleta-carné-n.º de impresión del usuario`
  (1 si es su primera boleta, 2 la segunda...).
- **⧉ Nueva boleta con estos datos** (barra inferior o clic derecho): crea una
  boleta nueva con toda la Recepción de la boleta seleccionada (para usuarios que traen varias impresiones), con el siguiente
  número de boleta, el siguiente número de impresión y la fecha/hora actual.
- **Color del filamento** en la Recepción: lista con los colores disponibles del
  material elegido (se pueden marcar como agotados en la Configuración).
- **Tipo de impresora** (MK4S, Core One Plus o Cualquiera) en la Revisión; la
  Impresión muestra dónde imprimir y solo deja elegir impresoras de ese tipo.
  Se puede desactivar desde la Configuración.
- **Herramientas ▾ → ⚙ Configuración**: edita precio, materiales, colores, resoluciones,
  rellenos, usos/prioridades, impresoras y tipos **sin recompilar**. Se guarda
  en `configuracion.json` (junto a la base de datos); "Restaurar valores por defecto"
  vuelve a lo de `config.py`.
- **Correos por Outlook**: en la Impresión, «✉ Solicitar autorización» (costo
  de la pieza; marca la confirmación por «Correo Institucional») y «✉ Correo de
  inicio» (marca la casilla de notificación de inicio; si no hay fecha/hora de
  Impresión pone la de ahora); en el Despegado, «✉ Correo de finalización».
  Cada botón abre en Outlook clásico un **borrador** ya lleno (para
  `<cuenta>@estudiantec.cr`, con el asunto y texto de siempre); el operador lo
  revisa y pulsa Enviar. Los textos están en `src/boletas/correos.py`.
- **Desde PrusaSlicer…** (solo en la Recepción): con el G-code llena
  material, resolución y relleno de la Recepción y, además, los gramos y el
  tiempo de la Revisión (el precio se calcula solo). La Revisión ya no tiene
  botón propio: sus campos se pueden corregir a mano. La capa y el relleno se marcan en la opción más cercana y un
  filamento que no está en la lista va a «Otro»; si cambia algo ya lleno, lo
  avisa. Lee el G-code exportado (`.gcode` o `.bgcode`), o sliceando
  un proyecto `.3mf` (o un `.stl` si hay un perfil `.ini` en la Configuración)
  con `prusa-slicer-console.exe`. Si el perfil no tiene densidad de filamento
  los gramos se estiman con el volumen × densidad (`DENSIDAD_FILAMENTO`).
- **Herramientas ▾ → 📋 Orden de impresión del día**: calcula e imprime el orden óptimo del día (ver abajo).
- **Herramientas ▾ → 🕘 Historial y demanda de material** (solo consulta), en dos pestañas:
  - **Historial de impresiones**: cada vez que una pieza se puso en una
    impresora —incluidos los intentos que se reimprimieron, con su motivo—:
    fecha, hora, boleta, impresora (y su tipo), material, color, gramos,
    tiempo, operador, usuario y resultado (En impresión, Despegada, Entregada,
    Cancelada o Reimpresa). Se filtra por impresora, material, color y un
    texto (boleta, carné, usuario, pieza, operador o motivo). «Abrir boleta» o doble clic abre
    la boleta.
  - **Demanda de material**: por material y color, cuántas boletas y gramos
    están pendientes de imprimir (y rollos estimados), cuántas aún no tienen
    gramos, cuántas se están imprimiendo, si el color está disponible y lo
    consumido en los últimos 30 días y en total. Al elegir una fila se listan
    sus boletas pendientes.

### Orden de impresión del día

Reparte los trabajos listos (Revisión completa) entre las
impresoras activas:

- Orden por **prioridad de uso** y, a igual prioridad, el **más antiguo**.
- Cada trabajo va a una impresora del **tipo pedido** en la Revisión.
- Las impresoras **ocupadas** (boletas en Impresión) quedan libres al terminar
  (inicio + tiempo estimado) y conservan su filamento cargado.
- **Un rollo abierto por material y color**: los trabajos de un mismo filamento
  no se imprimen a la vez en dos impresoras, salvo que la demanda del día supere
  un rollo (`GRAMOS_POR_ROLLO`, 1 kg): entonces se permiten
  `ceil(gramos / 1000)` rollos a la vez.
- A igual hora de inicio se prefiere la impresora que ya tiene ese filamento.

En la ventana se pueden sacar impresoras del plan y recalcular. **Imprimir orden**
manda el reporte a la impresora predeterminada de Windows. Los trabajos sin
gramos/tiempo aparecen en "Sin programar".

### El formulario de una boleta

- Cada fase es una **barra de color** (los mismos colores de la boleta impresa)
  que se despliega u oculta al hacer clic. La barra muestra **✓** cuando la fase
  ya tiene operador y **● FASE ACTUAL** en la fase en curso.
- Las opciones (uso, material, resolución, relleno, impresora...) se marcan
  como en el papel, con casillas.
- **Una fase está bloqueada (🔒) mientras las anteriores no estén completas.**
  Al completarlas se desbloquea y se abre con un clic en su barra (igual que
  **Siguiente**). El selector de Fase Actual tampoco deja saltar fases
  incompletas; la **Cancelación** solo exige la Recepción completa.
- Volver a una fase anterior para corregir algo no retrocede la boleta: al
  guardar, queda en la fase más avanzada a la que se llegó.
- El **tiempo de impresión** se escribe en dos campos (horas y minutos) y se
  guarda como `H:MM`. Esos campos solo aceptan números.
- Los campos de **fecha** y **hora** de todas las fases solo aceptan números y
  los separadores del formato (`/` en la fecha; `:` y am/pm en la hora).
- El encabezado dice el número de boleta y si es nueva (o copia de otra).
- La barra de arriba tiene, de izquierda a derecha: **Fase actual** con
  **◀ Anterior**, el selector y **Siguiente ▶** (valida los campos
  obligatorios antes de avanzar); **Vista ▾** (expandir o contraer todas las
  fases, ir a la fase actual); y a la derecha **Cerrar** y **💾 Guardar
  cambios** (`Ctrl+S`).
- **Ahora** (junto a la fecha y hora de cada fase) pone la fecha y hora actuales.
- Los botones de correo están junto a la casilla que marcan: en la Impresión,
  fila **AVISO DE INICIO**; en el Despegado, junto a «Se imprimió correctamente».
- Al abrir una boleta existente se despliega directamente su fase actual.

### Las 6 fases

1. Recepción
2. Revisión y Preparación
3. Impresión
4. Despegado de Piezas
5. Entrega de Piezas
6. Cancelación

---

## 📱 Portal web para estudiantes

Página web de **solo lectura** donde cada estudiante escribe su **carné** y ve,
desde el teléfono o la computadora:

- Un **resumen**: cuántas impresiones tiene en curso, listas para retirar,
  entregadas y canceladas.
- Una **tarjeta por boleta** con el estado en palabras («En cola de impresión»,
  «Imprimiendo», «Lista para retirar»…), una barra de avance por fases y, en
  **Ver detalles**, la fecha de cada fase, el filamento, el material y el tiempo
  estimados, el costo, la impresora, el fin estimado de la impresión y las
  reimpresiones con su motivo.
- Arriba las boletas en curso (primero las listas para retirar) y abajo el
  **historial** (entregadas y canceladas, con el motivo de la cancelación).

```
LAIMI · Seguimiento de impresiones 3D
Carné 2024123456                                   [Cambiar carné]
[4 En curso] [1 ✓ Listas para retirar] [1 Entregadas] [1 Canceladas]
EN CURSO
┌ Boleta #6                               ✓ Lista para retirar ┐
│ Su pieza está lista. Puede pasar a retirarla al laboratorio. │
│ ████ ████ ████ ████ ////   Paso 5 de 5 · Entrega             │
│ ▸ Ver detalles                                               │
└──────────────────────────────────────────────────────────────┘
```

Se actualiza sola cada minuto mientras está abierta, tiene modo claro y oscuro,
**Recordar en este dispositivo** guarda el carné en el teléfono y se puede
agregar a la pantalla de inicio. Un enlace `http://<servidor>:8080/#<carné>`
abre directamente las impresiones de ese carné.

**Qué estado se muestra** (lo decide `seguimiento.py`):

| Fase actual de la boleta | Lo que ve el estudiante |
|--------------------------|-------------------------|
| Recepción | Recibida (sigue la revisión) |
| Revisión sin / con operador | En revisión / Revisada (costo calculado, espera impresión) |
| Impresión sin / con impresora | En cola de impresión / Imprimiendo (con fin estimado) |
| Despegado sin / con operador | Impresión terminada / Lista para retirar |
| Entrega sin / con operador | Lista para retirar / Entregada |
| Cancelación | Cancelada (con el motivo) |

**Privacidad y seguridad.** Como basta el carné, se muestra lo mínimo: ni el
nombre, ni la cuenta, ni el teléfono, ni los operadores, ni las notas internas,
ni los fallos. Cada dirección IP puede hacer como máximo
`PORTAL_CONSULTAS_POR_MINUTO` (20) consultas por minuto, para frenar a quien
pruebe carnés al azar. El carné viaja en el cuerpo de la petición (no en la
dirección), así que no queda en la bitácora del servidor. La base de datos se
abre en **modo de solo lectura**: el portal no puede modificar ni crear nada.

### Cómo arrancarlo

```bash
cd src
python web.py                                        # base de datos de configuracion.json / config.py
python web.py --db /srv/laimi/control_impresiones.db --puerto 8080
python web.py --help                                 # todas las opciones
```

- Solo necesita **Python 3.8 o superior**: no usa PySide6 ni openpyxl, así que
  corre en la Jetson sin instalar nada. Si `waitress` está instalado
  (`python3 -m pip install waitress`, opcional) se usa como servidor, que es más
  robusto; si no, el de la biblioteca estándar.
- Al arrancar muestra las direcciones donde quedó (p. ej.
  `http://192.168.1.50:8080/`). `http://<servidor>:8080/api/salud` responde
  `{"ok": true}` si puede leer la base de datos.
- Debe leer **la misma base de datos** que usan las PCs del laboratorio. Lo
  ideal es que el archivo viva en la Jetson y las PCs lo usen por una carpeta
  compartida (Samba). Si al arrancar no la encuentra, el portal sigue
  funcionando y responde «no disponible» hasta que se pueda leer.
- `configuracion.json` (la de ⚙ Configuración) se lee del directorio desde
  donde se ejecuta, o de la ruta de `--configuracion`. Puerto, límite de
  consultas y frecuencia de actualización: `PORTAL_*` en `config.py`.

### Dejarlo siempre encendido en la Jetson (systemd)

> La Jetson Nano con JetPack 4 trae Ubuntu 18.04 con Python 3.6: instale
> Python 3.8 (`sudo apt install python3.8`) y úselo para el portal.

```ini
# /etc/systemd/system/laimi-portal.service
[Unit]
Description=Portal de seguimiento de impresiones (LAIMI)
After=network-online.target
Wants=network-online.target

[Service]
User=laimi
WorkingDirectory=/home/laimi/Boletas-Corte-Laser/src
ExecStart=/usr/bin/python3.8 web.py --db /srv/laimi/control_impresiones.db
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now laimi-portal     # arranca ahora y en cada encendido
journalctl -u laimi-portal -f                # ver la bitácora
```

### Acceso desde cualquier lugar

- **En la misma red (laboratorio / campus):** abrir `http://<IP de la
  Jetson>:8080/` desde cualquier teléfono o computadora conectada a esa red.
  Conviene fijar la IP de la Jetson en el router y, si tiene cortafuegos,
  permitir el puerto (`sudo ufw allow 8080/tcp`).
- **Desde fuera (datos móviles, casa):** las redes de la universidad no suelen
  dejar entrar conexiones. Lo más simple y seguro es un **túnel** que sale desde
  la Jetson (sin abrir puertos en el router) y da una dirección `https://`:
  - **Cloudflare Tunnel** (`cloudflared`, tiene versión ARM64):
    `cloudflared tunnel --url http://localhost:8080` da una dirección de prueba;
    con un dominio propio se configura un nombre fijo.
  - **Tailscale Funnel**: `tailscale funnel 8080`.

  Detrás de un túnel o proxy, arranque el portal con `--detras-de-proxy` para
  que el límite de consultas use la IP de cada estudiante y no la del túnel.
  Antes de publicarlo fuera de la red, confírmelo con TI de la universidad.

---

## 📁 Estructura del proyecto

El código está **modularizado por capas** para que sea fácil de mantener: cada
archivo tiene una única responsabilidad y las capas no se mezclan.

```
Boletas Corte Laser/
├── README.md                  # Este archivo
├── requirements.txt           # Dependencias de Python
└── src/
    ├── main.py                # Punto de entrada (arranca la app)
    ├── web.py                 # Punto de entrada del portal web para estudiantes (solo lectura)
    ├── boletas/               # Paquete de la aplicación
    │   ├── __init__.py
    │   ├── config.py          # Constantes: fases, columnas, opciones, precio (valores por defecto)
    │   ├── ajustes.py         # Lee/guarda configuracion.json (opciones editables sin recompilar)
    │   ├── catalogo.py        # Consultas sobre las opciones (usos, colores, impresoras)
    │   ├── fechas.py          # Normaliza y lee fechas/horas escritas a mano
    │   ├── planificador.py    # Orden óptimo de impresión del día
    │   ├── repository.py      # Acceso a datos (SQLite)       [patrón Repository]
    │   ├── excel_antiguo.py   # Lee el Excel de versiones anteriores para importarlo (una vez)
    │   ├── metricas.py        # Métricas del servicio (totales y desgloses) para el reporte
    │   ├── reporte.py         # Reporte en Excel: resumen, gráficos y detalle
    │   ├── services.py        # Lógica de negocio (precio, fase, autocompletado de usuarios)
    │   ├── reimpresion.py     # Regresar una pieza a Impresión: archiva el intento y su motivo
    │   ├── historial.py       # Historial de impresiones (impresora, filamento...) desde las boletas
    │   ├── demanda.py         # Demanda de filamento por material y color
    │   ├── directorio_ad.py   # Consultas al Active Directory (solo lectura)
    │   ├── prusaslicer.py     # Gramos y tiempo desde G-code/3MF de PrusaSlicer
    │   ├── correos.py         # Plantillas de los correos al usuario (autorización, inicio, finalización)
    │   ├── outlook.py         # Abre los correos como borrador en Outlook (COM vía PowerShell)
    │   ├── seguimiento.py     # Lo que ve el estudiante de sus boletas (estado, fases, costo) en el portal
    │   ├── web/               # Portal web de seguimiento (sin Qt, solo biblioteca estándar)
    │   │   ├── app.py         # Aplicación WSGI: página, API JSON /api/consulta, cabeceras de seguridad
    │   │   ├── limite.py      # Límite de consultas por dirección IP
    │   │   ├── servidor.py    # Arranque (waitress o wsgiref) y opciones de la línea de comandos
    │   │   └── estatico/      # index.html, estilos.css, app.js, icono.svg, manifest.webmanifest
    │   └── ui/                # Interfaz gráfica (PySide6 / Qt)
    │       ├── __init__.py
    │       ├── theme.py       # Colores de cada fase, fuentes y la hoja de estilos (QSS) de toda la app
    │       ├── variables.py   # Variable/VariableBool: el valor de cada campo (observable, sin widgets)
    │       ├── enlaces.py     # Une widgets y variables; restricción de lo que se escribe; foco
    │       ├── segundo_plano.py # Tareas lentas (AD, Outlook, PrusaSlicer) en un hilo
    │       ├── dialogos.py    # Mensajes Sí/No/Aceptar y selectores de archivo en español
    │       ├── tabla.py       # Tabla de solo lectura (listados ordenables, aviso de tabla vacía)
    │       ├── menu_boton.py  # Botón «Texto ▾» que agrupa acciones y menús de clic derecho
    │       ├── componentes.py # Ventana secundaria, encabezado, barra de botones, botones, tamaño según la pantalla
    │       ├── dialogo_registro.py # Diálogo «operador + texto» (fallos y reimpresiones)
    │       ├── main_window.py # Ventana principal (listado, búsqueda, filtros)
    │       ├── boleta_form.py # Orquestador del formulario (arma secciones, navega, guarda)
    │       ├── config_window.py # Ventana de Configuración
    │       ├── plan_window.py # Ventana del orden de impresión
    │       ├── tabla_editable.py # Tabla de filas editable (usada en la Configuración)
    │       ├── importar_slicer.py # Botón «Desde PrusaSlicer…» (Recepción → también Revisión)
    │       ├── enviar_correo.py # Botones «✉ …» que abren los correos en Outlook (Impresión, Despegado)
    │       ├── regresar_impresion.py # Botón «↩ Regresar a Impresión» (Despegado, Entrega)
    │       ├── historial_window.py # Ventana «Historial y demanda» (dos pestañas)
    │       └── phases/        # Una fase por archivo (cada sección es independiente)
    │           ├── __init__.py            # Registro de fases (PHASE_CLASSES)
    │           ├── base.py                # PhaseSection: clase base de una fase
    │           ├── fase1_recepcion.py
    │           ├── fase2_revision.py
    │           ├── fase3_impresion.py
    │           ├── fase4_despegado.py
    │           ├── fase5_entrega.py
    │           └── fase6_cancelacion.py
    └── build/, dist/, main.spec  # Generados al empaquetar (ignorados por git)
```

---

## 🧱 Arquitectura y patrones de diseño

El proyecto sigue una **separación en capas** clásica. La regla principal es que
las dependencias apuntan "hacia adentro": la interfaz usa los servicios y el
repositorio, pero la lógica de datos no sabe nada de la interfaz.

```
        ┌──────────────────────────────┐
        │        UI (PySide6 / Qt)      │  main_window.py · boleta_form.py
        │  ventanas, botones, widgets   │
        └───────────────┬──────────────┘
                        │ usa
        ┌───────────────┴──────────────┐
        │      Servicios + Config       │  services.py · config.py
        │  reglas de negocio y ajustes  │
        └───────────────┬──────────────┘
                        │ usa
        ┌───────────────┴──────────────┐
        │      Repository (datos)       │  repository.py
        │  lee/escribe la base SQLite   │
        └──────────────────────────────┘
```

| Capa / módulo        | Responsabilidad                                                                 | Patrón |
|----------------------|---------------------------------------------------------------------------------|--------|
| `config.py`          | Único lugar con las constantes del dominio (fases, columnas, opciones, precio). | Configuración centralizada |
| `repository.py`      | Toda la lectura/escritura de la base SQLite y las consultas (alta, edición, búsqueda, filtros; no se borran boletas). | **Repository** |
| `metricas.py` · `reporte.py` | Calculan las métricas de las boletas y las escriben en el reporte de Excel (con gráficos). | Servicios |
| `services.py`        | Cálculos reutilizables sin interfaz: precio, detección de la fase actual y autocompletado de usuarios (historial → AD). | Servicios |
| `directorio_ad.py`   | Búsquedas de estudiantes en el Active Directory (solo lectura).                  | Adaptador |
| `prusaslicer.py`     | Lee gramos y tiempo del G-code de PrusaSlicer (texto o binario) o slicea un 3MF/STL con su consola. | Adaptador |
| `correos.py`         | Asunto y cuerpo HTML de los correos al usuario a partir de los datos de la boleta. | Plantillas |
| `outlook.py`         | Abre un correo como borrador en Outlook clásico (nunca lo envía solo).           | Adaptador |
| `seguimiento.py`     | Traduce las boletas de un carné a lo que ve el estudiante (estado en palabras, pasos con fechas, detalles), sin datos privados. | Servicio / modelo de vista |
| `web/`               | Portal web: aplicación WSGI de solo lectura (página + API JSON), límite de consultas y servidor. No importa nada de `ui/`. | Adaptador (presentación web) |
| `ui/main_window.py`  | Ventana principal: actúa como **controlador** entre la vista y el repositorio.   | Separación vista/lógica |
| `ui/theme.py`        | Colores de cada fase, fuentes y la hoja de estilos (QSS). Único lugar con la apariencia visual: los widgets solo llevan propiedades (`variante`, `color`...). | Configuración centralizada |
| `ui/variables.py` · `ui/enlaces.py` | Cada campo guarda su valor en una `Variable` enlazada al widget; la lógica de las fases solo usa las variables. | Modelo–vista |
| `ui/boleta_form.py`  | **Orquestador** del formulario: arma las secciones desplegables, navega y guarda; no conoce el detalle de cada fase. | Separación vista/lógica |
| `ui/phases/`         | **Una fase por archivo.** Cada fase (sección desplegable) es una clase autocontenida con sus widgets, callbacks y carga/guardado. | **Strategy / Plugin** |

### Cada fase es un archivo independiente

El formulario está diseñado para que **cambiar o añadir una fase solo toque su
propio archivo**, sin afectar a las demás. Cada fase es una subclase de
`PhaseSection` (en `ui/phases/base.py`) que implementa:

- `build_widgets(frame)` — construye sus widgets dentro de su sección.
  La base ofrece ayudantes para armar la cuadrícula como en la boleta
  (`new_row`, `field`, `operator_row`, `radio_group`, `checkbox`...).
- `on_populate(data)` *(opcional)* — carga datos propios al editar (p. ej. la
  lista de fallos de la Fase 3 o el motivo de la Fase 6).
- `on_collect(form_data)` *(opcional)* — aporta datos propios al guardar.

El `BoletaForm` solo recorre el registro de fases (`ui/phases/__init__.py`) y
llama a estos métodos; no contiene lógica específica de ninguna fase.

**Para añadir una fase nueva:**

1. Crea `ui/phases/faseN_nombre.py` con una subclase de `PhaseSection`.
2. Regístrala en `ui/phases/__init__.py` (`PHASE_CLASSES`).
3. Añádela a `config.FASES` y sus campos obligatorios a `config.REQUIRED_FIELDS`.
4. Añade el color de su barra a `theme.PHASE_COLORS`.

No se toca el código de las otras fases ni el de `boleta_form.py`.

**Ventajas de esta organización**

- Para cambiar una fase, una opción o el precio basta con editar `config.py`.
- El almacenamiento está aislado en `repository.py`: pasar de Excel a SQLite
  solo requirió reescribir ese archivo; cambiar a otra base de datos sería igual.
- La lógica de negocio (`services.py`) puede probarse sin abrir ninguna ventana.

---

## 🚀 Cómo ejecutarlo

Requisitos: **Python 3** con las dependencias instaladas.

```bash
cd "Boletas Corte Laser"
pip install -r requirements.txt
cd src
python main.py
```

La base de datos `control_impresiones.db` se busca/crea en el directorio desde
el que se ejecuta la aplicación (la ruta se puede cambiar en ⚙ Configuración,
p. ej. a una carpeta compartida entre varias PCs).

---

## 📦 Empaquetar como ejecutable (.exe)

Con [PyInstaller](https://pyinstaller.org/):

```bash
cd "Boletas Corte Laser/src"
python -m PyInstaller --onefile --windowed --noupx main.py
```

El ejecutable queda en `src/dist/`. PyInstaller detecta automáticamente los
módulos del paquete `boletas/` al seguir los imports desde `main.py`, e incluye
Qt (PySide6) por su cuenta: no hace falta ninguna opción extra. El `.exe` pesa
más que con CustomTkinter porque lleva Qt dentro.

> El comando regenera `main.spec`. No compiles con un `main.spec` antiguo
> (`pyinstaller main.spec`) de la versión con CustomTkinter.

---

## 🧩 Cómo hacer cambios habituales

| Quiero…                                   | Edito…                                              |
|-------------------------------------------|-----------------------------------------------------|
| Añadir/renombrar una fase                 | `config.py` → `FASES` (y `REQUIRED_FIELDS`)         |
| Cambiar precio, materiales, colores, usos/prioridades, impresoras... | **⚙ Configuración** en la app (sin recompilar). Los valores por defecto están en `config.py` (`PRECIO_POR_GRAMO`, `MATERIAL_OPTIONS`, `COLORES_POR_MATERIAL`, `USOS`, `IMPRESORAS`, `TIPOS_IMPRESORA`...) |
| Hacer editable un valor nuevo de `config.py` | Añadirlo a `ajustes.EDITABLES` y a `ui/config_window.py` |
| Cambiar el algoritmo del orden de impresión | `planificador.py`                                |
| Cambiar qué campos son obligatorios       | `config.py` → `REQUIRED_FIELDS`                     |
| Cambiar cómo se guardan/leen los datos    | `repository.py`                                     |
| Cambiar/añadir una **fase** del formulario| `ui/phases/faseN_*.py` (+ registro y `config.py`)   |
| Cambiar la ventana principal o la navegación | `ui/main_window.py` o `ui/boleta_form.py`        |
| Cambiar el color de una fase o la fuente  | `ui/theme.py` → `PHASE_COLORS` / `FONT_FAMILY`      |
| Cambiar el aspecto de botones, campos o tablas | `ui/theme.py` → `hoja_estilos()`              |
| Cambiar qué ve el estudiante en el portal (estados, textos, datos) | `seguimiento.py`                  |
| Cambiar el aspecto o el comportamiento del portal | `web/estatico/estilos.css` · `web/estatico/app.js` |
| Cambiar el puerto, el límite de consultas o la frecuencia de actualización del portal | `config.py` → `PORTAL_*` (o `python web.py --puerto …`) |

---

## 🛠️ Dependencias

- Python 3
- [sqlite3](https://docs.python.org/3/library/sqlite3.html) — base de datos (viene con Python)
- [openpyxl](https://openpyxl.readthedocs.io/) — reporte en Excel e importación del Excel anterior
- [PySide6](https://doc.qt.io/qtforpython-6/) — interfaz gráfica con Qt 6
  (ventanas, tablas, hoja de estilos)
- [waitress](https://docs.pylonsproject.org/projects/waitress/) — *opcional*,
  servidor del portal web para estudiantes (sin él se usa el de la biblioteca
  estándar). El portal no necesita PySide6 ni openpyxl.
