# Control de Impresiones — Boletas de Corte Láser 🖨️ 

Aplicación de escritorio (PySide6 / Qt) para gestionar las **boletas de impresión 3D
/ corte láser** del LAIMI. Permite registrar cada solicitud y seguirla a lo
largo de sus **6 fases**, desde la recepción hasta la entrega (o cancelación).
Los datos se guardan en una base de datos **SQLite** (`control_impresiones.db`)
**en el momento** en que se crea o edita una boleta. Lo normal es que esa base
de datos esté en la **Jetson** y que todas las PCs del laboratorio hablen con
el **servidor de boletas** que corre allí (ver [Servidor en la Jetson](#-servidor-de-boletas-en-la-jetson)):
el número de cada boleta nueva lo asigna el servidor al guardarla, así que dos
PCs que guardan a la vez nunca reciben el mismo número. Sin servidor configurado,
la app usa un archivo SQLite en la propia PC. Si no se puede guardar, la app
avisa y el formulario queda abierto para reintentar.

Si en la carpeta hay un `control_impresiones.xlsx` de versiones anteriores y
todavía no existe la base de datos, sus boletas **se importan solas** la primera
vez; el Excel no se modifica y queda como respaldo.

**Herramientas ▾ → 📊 Exportar reporte a Excel…** genera un Excel con el resumen del servicio
(indicadores y gráficos), las estadísticas por fase, uso, material, color, mes,
impresora, carrera y operador (**cada tabla en su propia hoja**: «Por fase»,
«Por uso»...), el detalle completo de las boletas, los usuarios y los fallos
de impresión.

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
desplazarse a las columnas de la derecha. La ventana de la **boleta** siempre
ocupa toda la pantalla (sin tapar la barra de tareas): se puede minimizar o
cambiar a otra ventana, pero no reducir.

---

## 🎯 ¿Qué hace?

- Registra boletas con todos los datos del usuario y de la pieza.
- Acompaña cada boleta por sus fases, **validando los campos obligatorios** al
  avanzar de fase y al guardar.
- Calcula automáticamente el **precio**: gramos de una pieza × precio por gramo
  × piezas (la original + la **cantidad de copias** de la Recepción; se
  digita 0 si es solo la original). Se recalcula al cambiar los gramos o las
  copias; abrir una boleta vieja no cambia el precio que ya tenía guardado.
- En el **Despegado**, la casilla **«Verificar la cantidad de piezas»** dice
  cuántas piezas contar (p. ej. 2 copias = 3 piezas: la original y las 2
  copias) para asegurarse de que se imprimieron todas.
- Permite **buscar** (por ID, carné, operador, cuenta o persona **autorizada** a
  recoger: su nombre o su identificación, con o sin guiones) y **filtrar por fase**.
- En las fases de Revisión e Impresión ordena por **prioridad de impresión**
  (Curso y Evento → Asistencia → Personal; a igual prioridad, por fecha de recepción).
- Registra una lista de **fallos de impresión** con fecha, hora y operador. Una
  vez registrado, un fallo **no se puede eliminar** (queda en el historial de la boleta).
- Tiene un campo de **notas de impresión** en la Fase 3.
- **Las boletas no se pueden borrar** desde la aplicación: así no se pierde
  ninguna ni su historial de impresiones. Una boleta que no sigue se pasa a la
  fase de Cancelación con su motivo.
- La lista **se actualiza sola** cada 10 segundos: las boletas nuevas o
  cambiadas desde otra PC aparecen sin hacer nada, y se conservan la búsqueda,
  el filtro y la boleta elegida. Si se pierde la conexión, lo dice la barra
  inferior y se reintenta sola. (El tiempo es `SEGUNDOS_ACTUALIZACION` en
  `config.py`.)
- **Herramientas ▾ → 📄 Hoja de firmas (PDF)**: hoja tamaño carta para firmar a
  mano, con tres columnas: **n.º de boleta**, **firma de autorización
  (correo)** —la autorización también puede darse por correo— y **firma de
  recibido**. Se elige la primera boleta (pueden ser números que aún no se han
  usado; se sugiere la página de la próxima boleta) y cuántas hojas. Cada hoja
  lleva **siempre 30 boletas**, con filas altas que ocupan toda la página: no se
  puede generar una hoja a medias. Los números llevan al menos tres cifras
  (`001`, `061`, `1000`).
- **Semestres** (ver [🎓 Semestres](#-semestres)): guardar las boletas con un
  nombre, empezar de cero y consultar o exportar las anteriores.
- **↩ Volver a imprimir** (en el Despegado y la Entrega): devuelve la boleta
  a **Revisión y Preparación**, en espera de volver a imprimirse (así no aparece en
  Impresión mientras nada se imprime). Hay que elegir el **motivo** de una lista
  (editable en ⚙ Configuración → Opciones; con «Otro» se escribe) e indicar el
  operador; se puede añadir un detalle. El estudiante ve el motivo en el portal. El intento anterior (impresora, operador, fecha, filamento,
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
- **Autoriza a recoger**: la identificación (carné o cédula) y el nombre van en campos
  separados. Con un carné, el nombre se llena solo (boletas anteriores o AD); con
  una cédula se escribe a mano. Las boletas viejas conservan los dos datos juntos
  en el nombre y también se encuentran al buscar por «Autorizado».
- **Nombre del archivo** automático: `NNN-carné-NN` (n.º de boleta, carné y n.º de
  impresión del usuario), p. ej. `005-2021000000-01`
  (1 si es su primera boleta, 2 la segunda...).
- **⧉ Nueva boleta con estos datos** (barra inferior o clic derecho): crea una
  boleta nueva con toda la Recepción de la boleta seleccionada (para usuarios que traen varias impresiones), con el siguiente
  número de boleta, el siguiente número de impresión y la fecha/hora actual.
- **Curso** en la Recepción: con el uso «1. Curso», INDICAR muestra los cursos de la
  carrera del estudiante (la carrera viene del Active Directory; los cursos, de
  los planes de estudio públicos del TEC, porque el AD no los tiene). Si la
  carrera está vacía o no se reconoce, salen los de todas.
- **Listas que se filtran al escribir** (curso, color y las de la Configuración): no
  distinguen mayúsculas ni tildes y aceptan un valor que no esté en la lista. La
  **rueda del ratón** no cambia ninguna lista desplegable.
- **Color del filamento** en la Recepción: lista con los colores disponibles del
  material elegido (se pueden marcar como agotados en la Configuración). Por
  defecto trae solo la lista del proveedor, con los nombres en inglés: 19
  colores normales de PLA y ABS, 7 transparentes y 6 fluorescentes de PLA, y 8
  de PETG y de TPU (ASA no tiene: el color se escribe a mano). Al instalar la
  v1.1.0, una configuración guardada antes pasa una vez a esta lista.
  En ⚙ Configuración → Colores están **agrupados por material**, en secciones
  que se contraen o expanden; un color nuevo se agrega desde la barra de arriba
  y se coloca solo en la sección de su material.
- **Varias bandejas en una boleta**: si las piezas comparten material, color,
  resolución y relleno pero no caben en una sola impresión, la boleta se divide en
  **bandejas** (una por G-code), con un solo número, cobro y entrega.
  - En «Desde PrusaSlicer…» se eligen **todos los G-code a la vez** y se crea una
    bandeja por archivo (avisa si alguno no coincide). A mano: «Dividir en bandejas…»
    en la Revisión; cada bandeja tiene su botón «PrusaSlicer…» para llenar el peso y
    el tiempo con su G-code. Con un solo archivo, la boleta funciona como siempre.
  - Los gramos y el tiempo son la suma de las bandejas y el **precio no se multiplica
    por las copias**, porque el G-code de cada bandeja ya las incluye.
  - En la Impresión cada bandeja se inicia (impresora, operador y hora) y se marca
    impresa por separado. Se puede guardar a medias; al Despegado solo se pasa con
    todas impresas. Si falla una, se vuelve a imprimir solo esa (Más ▾).
  - «↩ Volver a imprimir» pregunta qué bandejas repetir; la boleta
    sigue en Impresión si queda alguna iniciada. En el orden de impresión
    cada bandeja pendiente es un trabajo aparte, y el portal muestra cuántas van.
  - **Actualice primero el servidor de la Jetson y luego todas las PCs**: una
    aplicación anterior no puede guardar cambios en una boleta con bandejas.
- **Tipo de impresora** (MK4S, Core One Plus, XL o Cualquiera) en la Revisión, con las
  **dimensiones de impresión** de cada tipo (ancho × fondo × alto), que se escriben en
  ⚙ Configuración → Impresoras; la
  Impresión muestra el **material y color** elegidos, dónde imprimir y solo deja elegir impresoras de ese tipo.
  Se puede desactivar desde la Configuración.
- **Herramientas ▾ → ⚙ Configuración**: edita precio, materiales, colores, resoluciones,
  rellenos, usos/prioridades, impresoras y tipos **sin recompilar**. Sin
  servidor se guarda en `configuracion.json` (junto a la base de datos). **Con
  el servidor de la Jetson, esos ajustes (marcados con 🔒) se comparten entre
  todas las PCs**: se guardan en la Jetson y para cambiarlos se pide la
  **contraseña de la configuración** (ver «Configuración compartida» más
  abajo). Lo propio de cada PC (servidor y clave, base de datos, rutas de
  PrusaSlicer, tiempos de espera) sigue en su `configuracion.json`.
  "Restaurar valores por defecto" pone en la ventana los valores de
  `config.py` (conserva el servidor y la base de datos); se aplican al pulsar
  Guardar.
- **Correos por Outlook**: en la Impresión, «✉ Solicitar autorización» (costo
  de la pieza; marca la confirmación por «Correo Institucional») y «✉ Correo de
  inicio» (marca la casilla de notificación de inicio; si no hay fecha/hora de
  Impresión pone la de ahora); en el Despegado, «✉ Correo de finalización».
  Cada botón abre en Outlook clásico un **borrador** ya lleno (para
  `<cuenta>@estudiantec.cr`, con el asunto y texto de siempre); el operador lo
  revisa y pulsa Enviar. Los textos están en `src/boletas/correos.py`.
- **Desde PrusaSlicer…** (solo en la Recepción): con el G-code llena
  material, resolución y relleno de la Recepción y, además, los gramos, el
  tiempo y el tipo de impresora de la Revisión (el precio se calcula solo). La Revisión ya no tiene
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

- Si otra PC guardó cambios en la misma boleta mientras estaba abierta, al
  guardar la app dice en qué campos y pregunta antes de reemplazarlos.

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
  guardar, queda en la fase más avanzada a la que se llegó (sin contar las que
  no tienen operador).
- **No se puede guardar con la fase actual incompleta.** Al intentarlo, la app dice
  qué falta y ofrece **Borrar la fase y guardar** (la boleta queda en la fase
  anterior) o **Seguir completando**. Los fallos y reimpresiones nunca se borran, y
  una Impresión con bandejas ya iniciadas solo se puede completar. Con varias
  bandejas basta haber iniciado una para guardar en Impresión.
- El **tiempo de impresión** se escribe en tres campos (días, horas y minutos) y se
  guarda como `H:MM` (1 d 2 h 5 min = `26:05`). Esos campos solo aceptan números.
- Los campos de **fecha** y **hora** de todas las fases solo aceptan números y
  los separadores del formato (`/` en la fecha; `:` y am/pm en la hora).
- El encabezado dice el número de boleta y si es nueva (o copia de otra).
- La barra de arriba tiene, de izquierda a derecha: **Fase actual** con
  **◀ Anterior**, el selector y **Siguiente ▶** (valida los campos
  obligatorios antes de avanzar); **Vista ▾** (expandir o contraer todas las
  fases, ir a la fase actual); y a la derecha **Cerrar** y **💾 Guardar
  cambios** (`Ctrl+S`).
- **Fecha y hora automáticas**: en las fases 2 a 6, al llenar cualquier campo se ponen
  la fecha y hora actuales si están vacías. En la Impresión se actualizan al elegir la
  impresora, que es cuando empieza (salvo que se hayan escrito a mano).
- **Ahora** (junto a la fecha y hora de cada fase) pone la fecha y hora actuales.
- Los botones de correo están junto a la casilla que marcan: en la Impresión,
  fila **AVISO DE INICIO**; en el Despegado, debajo de «Se imprimió correctamente».
- Al abrir una boleta existente se despliega directamente su fase actual.

### Las 6 fases

1. Recepción
2. Revisión y Preparación
3. Impresión
4. Despegado de Piezas
5. Entrega de Piezas
6. Cancelación

---

## 🎓 Semestres

**Herramientas ▾ → 🎓 Semestres** sirve para empezar cada semestre de cero sin
perder lo anterior.

**Cerrar el semestre** — «🔒 Guardar semestre y empezar de cero…»:

1. Cierre las boletas abiertas en todas las PCs.
2. Escriba el nombre (p. ej. «II Semestre 2026»; se sugiere uno).
3. La app dice cuántas boletas se guardan y cuántas están **sin terminar**
   (ni entregadas ni canceladas): esas también se archivan y después ya no se
   pueden cambiar de fase, así que conviene terminarlas o cancelarlas antes.
4. Escriba la **contraseña de la configuración** (la misma que protege los
   ajustes compartidos). Si todavía no hay, se define en ese momento.

La lista queda vacía en todas las PCs y la próxima boleta es la número 1. Los
ajustes (precio, colores, impresoras...) no cambian. Primero se guarda y se
comprueba la copia, y solo después se vacía la lista: si algo falla, no cambia
nada. Si en otra PC quedó abierta una boleta del semestre anterior, al guardarla
la app avisa y no la mezcla con las nuevas.

**Consultar los anteriores** — elija uno y pulse **Ver boletas**: se abre el
mismo listado (búsqueda, filtros por fase, historial) en **solo lectura**; cada
boleta se puede abrir, pero no cambiar. **Exportar a Excel…** genera el mismo
reporte de siempre con las boletas de ese semestre.

**Reabrir uno anterior** — para corregir o terminar boletas viejas, elíjalo y
pulse **🔓 Reabrir…** (pide la misma contraseña). Ese semestre pasa a ser el
actual **en todas las PCs** y la barra inferior lo indica. Si hay boletas en
curso, la app pide un nombre y las guarda antes. Para volver: cierre el
semestre reabierto (se sugiere su mismo nombre) y reabra el que guardó.
Mientras tanto, las boletas nuevas y el portal corresponden al semestre
reabierto.

Cada semestre es un archivo en la carpeta `semestres/`, junto a la base de
datos (en la Jetson, `datos/semestres/`): inclúyala en los respaldos. El portal de estudiantes muestra solo
el semestre actual.

> **Al instalar la v1.2.0:** actualice primero el servidor de la Jetson y
> después **todas** las PCs, antes de cerrar el primer semestre. Una PC con la
> versión anterior no reconoce el cambio de semestre y, si tuviera una boleta
> vieja abierta, podría guardarla encima de una nueva con el mismo número.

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
agregar a la pantalla de inicio. Un enlace `http://<servidor>:8766/#<carné>`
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
python web.py --db ../datos/control_impresiones.db --puerto 8766
python web.py --help                                 # todas las opciones
```

- Solo necesita **Python 3.8 o superior**: no usa PySide6 ni openpyxl, así que
  corre en la Jetson sin instalar nada. Si `waitress` está instalado
  (`python3 -m pip install waitress`, opcional) se usa como servidor, que es más
  robusto; si no, el de la biblioteca estándar.
- Al arrancar muestra las direcciones donde quedó (p. ej.
  `http://192.168.1.50:8766/`). `http://<servidor>:8766/api/salud` responde
  `{"ok": true}` si puede leer la base de datos.
- Debe leer **la misma base de datos** que usan las PCs del laboratorio: la del
  [servidor de boletas](#-servidor-de-boletas-en-la-jetson), que está en la
  carpeta `datos/` de la Jetson. Los dos pueden correr a la vez (puertos 8765 y
  8766): el portal solo lee. Si al arrancar no la encuentra, el portal sigue
  funcionando y responde «no disponible» hasta que se pueda leer.
- `configuracion.json` (la de ⚙ Configuración) se lee del directorio desde
  donde se ejecuta, o de la ruta de `--configuracion`. Puerto, límite de
  consultas y frecuencia de actualización: `PORTAL_*` en `config.py`.

### Dejarlo siempre encendido en la Jetson (systemd)

> El `python3` de la Jetson (JetPack 4) es 3.6, que sirve para el servidor de
> boletas pero no para el portal: use `python3.8`, que ya está instalado (si
> faltara, `sudo apt install python3.8`).

`jetson/iniciar_portal.sh` lo arranca a mano y `jetson/laimi-portal.service` lo
deja como servicio. Instalarlo (una vez, con sudo):

```bash
cd ~/Desktop/Programas/Boletas-Corte-Laser/jetson
sudo cp laimi-portal.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now laimi-portal     # arranca ahora y en cada encendido
journalctl -u laimi-portal -f                # ver la bitácora
```

### Acceso desde cualquier lugar

- **En la misma red (laboratorio / campus):** abrir `http://<IP de la
  Jetson>:8766/` desde cualquier teléfono o computadora conectada a esa red.
  Conviene fijar la IP de la Jetson en el router y, si tiene cortafuegos,
  permitir el puerto (`sudo ufw allow 8766/tcp`).
- **Desde fuera (datos móviles, casa):** las redes de la universidad no suelen
  dejar entrar conexiones. Lo más simple y seguro es un **túnel** que sale desde
  la Jetson (sin abrir puertos en el router) y da una dirección `https://`:
  - **Cloudflare Tunnel** (`cloudflared`, tiene versión ARM64):
    `cloudflared tunnel --url http://localhost:8766` da una dirección de prueba;
    con un dominio propio se configura un nombre fijo.
  - **Tailscale Funnel**: `tailscale funnel 8766`.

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
├── jetson/                    # Arranque del servidor y del portal en la Jetson (scripts + servicios systemd)
└── src/
    ├── main.py                # Punto de entrada (arranca la app)
    ├── web.py                 # Punto de entrada del portal web para estudiantes (solo lectura)
    ├── boletas/               # Paquete de la aplicación
    │   ├── __init__.py
    │   ├── config.py          # Constantes: fases, columnas, opciones, precio (valores por defecto)
    │   ├── ajustes.py         # Lee/guarda configuracion.json (opciones editables sin recompilar)
    │   ├── secretos.py        # Protege la clave del servidor (DPAPI de Windows) para no guardarla en texto plano
    │   ├── configuracion_compartida.py # Ajustes compartidos entre PCs (en la Jetson) y su contraseña (hash)
    │   ├── catalogo.py        # Consultas sobre las opciones (usos, colores, impresoras)
    │   ├── fechas.py          # Normaliza y lee fechas/horas escritas a mano
    │   ├── planificador.py    # Orden óptimo de impresión del día
    │   ├── repository.py      # Acceso a datos (SQLite)       [patrón Repository]
    │   ├── repositorio_base.py # Interfaz común de los repositorios y consultas derivadas
    │   ├── repositorio_remoto.py # Repositorio que habla con el servidor de la Jetson (HTTP)
    │   ├── repositorio_respaldado.py # Servidor + copia local: sigue funcionando sin conexión
    │   ├── respaldo_local.py  # Copia local cifrada: lo último leído y lo pendiente de enviar
    │   ├── bloqueo.py         # Archivo .lock: una sola ventana usa la copia local
    │   ├── cifrado.py         # Cifra la copia local con la clave del servidor (AES-256-GCM)
    │   ├── envio_pendientes.py # Envía al servidor lo que se hizo sin conexión
    │   ├── sincronizacion.py  # Reglas para juntar los cambios de esta PC con los del servidor
    │   ├── repositorio_archivado.py # Boletas de un semestre cerrado (solo lectura)
    │   ├── hoja_firmas.py     # Páginas de la hoja de firmas (30 boletas cada una)
    │   ├── semestres.py       # Semestres cerrados: copia verificada de las boletas en semestres/
    │   ├── conexion_http.py   # Cliente HTTP que reutiliza las conexiones con el servidor
    │   ├── conexion_segura.py # HTTPS con la Jetson: reconoce su certificado por la huella
    │   ├── certificado.py     # Crea el certificado HTTPS del servidor (en la Jetson)
    │   ├── intentos.py        # Frena a quien prueba claves o contraseñas al azar
    │   ├── servidor.py        # Servidor de boletas (corre en la Jetson; dueño de la base SQLite)
    │   ├── protocolo.py       # Rutas y versión del protocolo servidor <-> app
    │   ├── excel_antiguo.py   # Lee el Excel de versiones anteriores para importarlo (una vez)
    │   ├── metricas.py        # Métricas del servicio (totales y desgloses) para el reporte
    │   ├── reporte.py         # Reporte en Excel: resumen, gráficos y detalle
    │   ├── services.py        # Lógica de negocio (precio, fase, autocompletado de usuarios)
    │   ├── bandejas.py        # Bandejas de una boleta (varias impresiones): totales, estado y avance
    │   ├── reimpresion.py     # Regresar una pieza a Impresión: archiva el intento y su motivo
    │   ├── historial.py       # Historial de impresiones (impresora, filamento...) desde las boletas
    │   ├── demanda.py         # Demanda de filamento por material y color
    │   ├── cursos.py          # Cursos que se ofrecen según la carrera del estudiante
    │   ├── cursos_tec.py      # Datos: cursos de cada carrera (generado, no editar a mano)
    │   ├── textos.py          # Filtrar y comparar sin distinguir mayúsculas ni tildes
    │   ├── directorio_ad.py   # Consultas al Active Directory (solo lectura)
    │   ├── prusaslicer.py     # Gramos y tiempo desde G-code/3MF de PrusaSlicer
    │   ├── correos.py         # Plantillas de los correos al usuario (autorización, inicio, finalización)
    │   ├── outlook.py         # Abre los correos como borrador en Outlook (COM vía PowerShell)
    │   ├── actualizaciones.py # Busca, descarga e instala la última versión desde los releases de GitHub
    │   ├── seguimiento.py     # Lo que ve el estudiante de sus boletas (estado, fases, costo) en el portal
    │   ├── web/               # Portal web de seguimiento (sin Qt, solo biblioteca estándar)
    │   │   ├── app.py         # Aplicación WSGI: página, API JSON /api/consulta, cabeceras de seguridad
    │   │   ├── limite.py      # Límite de consultas por dirección IP
    │   │   ├── servidor.py    # Arranque (waitress o wsgiref) y opciones de la línea de comandos
    │   │   └── estatico/      # index.html, estilos.css, app.js, icono.svg, manifest.webmanifest
    │   └── ui/                # Interfaz gráfica (PySide6 / Qt)
    │       ├── __init__.py
    │       ├── theme.py       # Colores de cada fase, fuentes, hoja de estilos (QSS) e icono de la app
    │       ├── recursos/icono.ico # Icono de la app (ventanas, barra de tareas y .exe)
    │       ├── variables.py   # Variable/VariableBool: el valor de cada campo (observable, sin widgets)
    │       ├── desplegable.py # Listas desplegables: sin rueda del ratón y con filtro al escribir
    │       ├── enlaces.py     # Une widgets y variables; restricción de lo que se escribe; foco
    │       ├── segundo_plano.py # Tareas lentas (AD, Outlook, PrusaSlicer) en un hilo
    │       ├── dialogos.py    # Mensajes Sí/No/Aceptar y selectores de archivo en español
    │       ├── tabla.py       # Tabla de solo lectura (listados ordenables, aviso de tabla vacía)
    │       ├── menu_boton.py  # Botón «Texto ▾» que agrupa acciones y menús de clic derecho
    │       ├── componentes.py # Ventana secundaria, encabezado, barra de botones, botones, tamaño según la pantalla
    │       ├── dialogo_registro.py # Diálogo «operador + texto» (fallos y reimpresiones)
    │       ├── main_window.py # Ventana principal (controlador)
    │       ├── listado.py     # Listado de boletas: búsqueda, filtros, tabla y actualización automática
    │       ├── semestres_window.py # Cerrar el semestre y elegir uno anterior
    │       ├── consulta_semestre.py # Consulta de un semestre cerrado (solo lectura)
    │       ├── hoja_firmas_window.py # Elegir la primera boleta y cuántas hojas de firmas
    │       ├── hoja_firmas_pdf.py # Dibuja la hoja de firmas en PDF
    │       ├── exportar.py    # Guardar el reporte de Excel de cualquier semestre
    │       ├── boleta_form.py # Orquestador del formulario (arma secciones, navega, guarda)
    │       ├── config_window.py # Ventana de Configuración
    │       ├── plan_window.py # Ventana del orden de impresión
    │       ├── tabla_editable.py # Tabla de filas editable (usada en la Configuración)
    │       ├── bandejas_revision.py # Editor de bandejas de la Revisión (contenido, gramos y tiempo)
    │       ├── duracion.py    # Campo de días, horas y minutos guardado como "H:MM"
    │       ├── bandejas_impresion.py # Iniciar y terminar cada bandeja en la Impresión
    │       ├── colores_por_material.py # Colores por material en secciones plegables (Configuración)
    │       ├── importar_slicer.py # Botón «Desde PrusaSlicer…» (Recepción → también Revisión)
    │       ├── enviar_correo.py # Botones «✉ …» que abren los correos en Outlook (Impresión, Despegado)
    │       ├── regresar_impresion.py # Botón «↩ Volver a imprimir» (Despegado, Entrega)
    │       ├── historial_window.py # Ventana «Historial y demanda» (dos pestañas)
    │       ├── actualizar.py  # Botón «Buscar actualizaciones…» de la Configuración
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
        │      Repository (datos)       │  repository.py (SQLite local)
        │  lee/escribe las boletas      │  repositorio_remoto.py (Jetson)
        └───────────────┬──────────────┘
                        │ HTTPS (red local / Tailscale)
        ┌───────────────┴──────────────┐
        │  servidor.py en la Jetson     │  único dueño de la base SQLite
        └──────────────────────────────┘
```

| Capa / módulo        | Responsabilidad                                                                 | Patrón |
|----------------------|---------------------------------------------------------------------------------|--------|
| `config.py`          | Único lugar con las constantes del dominio (fases, columnas, opciones, precio). | Configuración centralizada |
| `repository.py`      | Lectura/escritura de la base SQLite (alta, edición; no se borran boletas). Asigna el número de la boleta nueva dentro de la transacción. `crear()` elige SQLite local o servidor. | **Repository** |
| `repositorio_base.py` · `repositorio_remoto.py` | Interfaz común y consultas derivadas (búsqueda, orden por prioridad); el remoto hace cada operación como petición HTTP al servidor. | **Repository** / Proxy |
| `servidor.py` · `protocolo.py` | Servidor HTTP (solo biblioteca estándar, Python ≥ 3.6) que corre en la Jetson y es el único que toca la base de datos. | Cliente–servidor |
| `metricas.py` · `reporte.py` | Calculan las métricas de las boletas y las escriben en el reporte de Excel (con gráficos). | Servicios |
| `services.py`        | Cálculos reutilizables sin interfaz: precio, detección de la fase actual y autocompletado de usuarios (historial → AD). | Servicios |
| `directorio_ad.py`   | Búsquedas de estudiantes en el Active Directory (solo lectura).                  | Adaptador |
| `prusaslicer.py`     | Lee gramos y tiempo del G-code de PrusaSlicer (texto o binario) o slicea un 3MF/STL con su consola. | Adaptador |
| `correos.py`         | Asunto y cuerpo HTML de los correos al usuario a partir de los datos de la boleta. | Plantillas |
| `outlook.py`         | Abre un correo como borrador en Outlook clásico (nunca lo envía solo).           | Adaptador |
| `actualizaciones.py` | Consulta el último release de GitHub, descarga el `.exe` y lo instala.           | Adaptador |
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

Sin servidor configurado, la base de datos `control_impresiones.db` se
busca/crea en el directorio desde el que se ejecuta la aplicación (la ruta se
puede cambiar en ⚙ Configuración).

### Usar el servidor de la Jetson

En cada PC: **⚙ Configuración → General → Servidor de boletas** =
`https://172.18.186.135:8765` (IP de la Jetson en la red del laboratorio; por
Tailscale, `https://100.123.115.54:8765`) y, si el servidor tiene clave, la
misma en **Clave del servidor**. Guardar y reiniciar la aplicación.

La clave **no** se guarda en texto plano: en `configuracion.json` queda
cifrada con DPAPI de Windows (`SERVIDOR_CLAVE_PROTEGIDA`), y solo la puede
leer la misma cuenta de Windows en la misma PC. Si se copia el JSON a otra PC
(u otra cuenta), la app avisa y hay que escribir la clave de nuevo. Un
`configuracion.json` de una versión anterior, con la clave en texto plano, se
reescribe protegido la primera vez que arranca la versión nueva. En lugar de
guardarla, también se puede dar con la variable de entorno `BOLETAS_CLAVE`
(tiene prioridad; es la única opción fuera de Windows).

### Conexión cifrada (HTTPS)

La app y la Jetson se comunican cifradas: ni la clave ni los datos de los
estudiantes se pueden leer en la red. La Jetson crea su propio certificado la
primera vez (en `datos/tls/`) y cada PC lo reconoce por su **huella**:

1. La primera vez, la app muestra la huella del certificado y pregunta si se
   confía en él. Compárela con la de la Jetson y responda **Sí**:

   ```bash
   journalctl -u boletas-servidor | grep Huella | tail -1
   ```

2. Desde entonces se conecta sola. Si un día el certificado es otro, avisa
   antes de enviar nada: puede ser que se reinstaló el servidor, o que otro
   equipo se hace pasar por él.

Una PC que tenía la dirección con `http://` pasa sola a `https://`.

**Orden para actualizar:** primero el servidor de la Jetson (`src/` **y**
`jetson/`) y después las PCs, sin prisa: mientras tanto el servidor acepta las
dos formas por el mismo puerto, y en su registro las PCs que faltan salen como
«(sin cifrar)». Cuando ya no quede ninguna, rechace las conexiones sin cifrar:

```bash
touch ~/Desktop/Programas/Boletas-Corte-Laser/datos/solo_https
sudo systemctl restart boletas-servidor
```

No borre `datos/tls/`: se crearía otro certificado y todas las PCs volverían a
preguntar. El portal de estudiantes no usa este certificado (sigue en HTTP).

### Trabajar sin conexión (copia local)

Si la Jetson está apagada o no hay red, la aplicación **abre igual y sigue
funcionando** con una copia local. No hay que activar nada: la primera vez que
una PC se conecta crea la copia, y la actualiza cada vez que cambian los datos
(y al menos cada 5 minutos). Una PC que nunca se conectó todavía no tiene copia: al
abrir pregunta si quiere **trabajar sin conexión** (la lista empieza vacía y lo que
registre se envía al conectarse), **cambiar la conexión** (dirección y clave) o reintentar.

- Una **franja roja** en la ventana principal dice que no hay conexión, de qué
  hora es la copia y cuántas boletas faltan por enviar. Cada 10 segundos se
  revisa si la Jetson volvió.
- Una boleta **nueva** recibe un número **provisional** desde el 90001. No la
  rotule ni imprima con ese número: al volver la conexión el servidor le da el
  definitivo (y renombra el archivo) y la app lo avisa. Si ya tenía la boleta
  abierta cuando se cayó la conexión, conserva el número que había reservado.
- Los **cambios** a boletas existentes se envían solos. Si otra PC cambió otros
  campos de la misma boleta se conservan los dos cambios; si cambió los mismos,
  sale el botón **Resolver…** para elegir con cuál quedarse. Lo mismo si
  mientras tanto se cerró el semestre. Nunca se pisa ni se descarta nada sin preguntar.
- Sin conexión **no** se puede cambiar la configuración compartida, cerrar,
  consultar o reabrir semestres, ni abrir el correo de una boleta con número provisional.
- Si cierra la app con cambios sin enviar, quedan guardados en esa PC y se
  envían la próxima vez que la abra ahí con conexión.

La copia es el archivo `respaldo/respaldo_local-….dat`, en la carpeta de
`configuracion.json`. Hay una por cada dirección de servidor que se haya usado. Las
que versiones anteriores dejaban fuera de `respaldo/` se mueven ahí solas al abrir la app.
Mientras la app está abierta hay también un `.lock` vacío, que se borra al cerrarla
(si quedó alguno por un cierre inesperado, se borra la próxima vez).
Está **cifrada con la misma clave del servidor** (AES-256): sin la clave no se
puede leer. Si la clave cambia en ⚙ Configuración, la copia se vuelve a cifrar
con la nueva. Si algún día no se puede abrir, no se borra: queda como
`….ilegible-<fecha>` y se empieza otra. Con dos ventanas de la app abiertas en
la misma PC, solo la primera usa la copia.

La Jetson no necesita ningún cambio para esto.

---

## 🖥️ Servidor de boletas en la Jetson

Está instalado en `~/Desktop/Programas/Boletas-Corte-Laser` (usuario
`laimi`). Solo usa la biblioteca estándar de Python (la Jetson trae 3.6.9):
no hay que instalar nada.

- **Datos:** `~/Desktop/Programas/Boletas-Corte-Laser/datos/control_impresiones.db`.
  Si ahí se deja un `control_impresiones.xlsx` antiguo antes del primer
  arranque, se importa solo (necesita `pip3 install openpyxl`).
- **Clave (opcional):** una línea en `datos/clave`. Las PCs deben poner la misma.
  Tras 10 claves (o contraseñas de la configuración) equivocadas en un minuto,
  esa PC queda bloqueada hasta que pase el minuto.
- **Configuración compartida:** `datos/configuracion_compartida.json` (precio,
  materiales, colores, impresoras... de todas las PCs) y
  `datos/contrasena_configuracion` (solo el hash PBKDF2 de la contraseña,
  nunca la contraseña). Ver abajo.
- **Arrancar a mano:** `~/Desktop/Programas/Boletas-Corte-Laser/jetson/iniciar_servidor.sh`
- **Arrancar con la Jetson** (una vez, con sudo):

  ```bash
  cd ~/Desktop/Programas/Boletas-Corte-Laser/jetson
  sudo cp boletas-servidor.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable --now boletas-servidor
  journalctl -u boletas-servidor -f     # ver el registro
  ```

- **Actualizar:** copiar de nuevo las carpetas `src/` y `jetson/` y reiniciar
  (`sudo systemctl restart boletas-servidor`). La app comprueba la versión del
  protocolo al arrancar y avisa si el servidor es de otra versión.
- **Semestres cerrados:** `datos/semestres/` (un archivo por semestre).
- **Respaldo:** copie también `datos/semestres/`. Para la base actual basta copiar `datos/control_impresiones.db` con el servidor
  detenido (o con `sqlite3 control_impresiones.db ".backup respaldo.db"`).

Cómo se evita que dos boletas reciban el mismo número: al pulsar **✚ Nueva
boleta** (o copiar una), la PC le pide al servidor que **reserve** un número;
el servidor abre una transacción `BEGIN IMMEDIATE` (bloquea las demás
escrituras), sube un contador (tabla `numeracion`) y responde el número. Así
la boleta tiene su número definitivo desde que se abre, aunque dos PCs creen
boletas en el mismo segundo, y al guardar se usa ese mismo número. El nombre
de archivo generado (`NNN-carné-NN`) se vuelve a calcular al
guardar; un nombre escrito a mano se respeta.

Si se cierra una boleta nueva **sin guardar**, su número se libera siempre
(tabla `numeros_libres`): la siguiente boleta nueva que se abra recibe el
menor número libre. Además, **al guardar** se revisa si hay un número anterior
libre (p. ej. la PC A abrió la 12, la PC B abrió la 13 y luego A cerró la 12
sin guardar): en ese caso la boleta se guarda con el número anterior, el que
tenía queda libre, y la app **avisa al operador** con un mensaje que el número
cambió (y el nombre de archivo nuevo), para que lo anote bien. Un número nunca
se repite. Solo queda un hueco si una PC se apaga o pierde la conexión con una
boleta nueva abierta (ese número no se llega a liberar).

Todas las PCs deben tener la versión nueva de la app: la app y el servidor
comparan la versión del protocolo al arrancar (ahora la 2) y avisan si no
coinciden.

### Configuración compartida y su contraseña

Con servidor, los ajustes marcados con 🔒 en ⚙ Configuración (precio por
gramo, gramos por rollo, dominio de correos, densidad, materiales, colores,
resoluciones, rellenos, confirmación, motivos de reimpresión, usos y prioridades, impresoras y tipos)
son los de la Jetson para **todas las PCs**. Cada PC los lee al arrancar, al
abrir una boleta y al abrir la Configuración. Mientras la Jetson no tenga
ninguno guardado, cada PC usa los suyos; la primera vez que alguien guarda un
cambio compartido, se suben todos los de esa PC.

En la pestaña **Colores**, si agrega un material y color que ya están en la
lista, sale una alerta y no se agrega (sin distinguir mayúsculas ni
tildes) y no deja guardar hasta quitar o cambiar la fila repetida.

- Para guardar un cambio compartido la app pide la **contraseña de la
  configuración** (distinta de la clave del servidor). Si se escribe mal, no
  se guarda nada (y el servidor espera 1 s antes de responder). Cambiar solo
  algo de esta PC no la pide.
- **La primera vez** (la Jetson todavía no tiene contraseña), la app pide
  definir una al guardar el primer cambio compartido.
- Se cambia con **🔒 Cambiar contraseña…** en la Configuración (pide la actual).
- **Si se olvida**, se define otra en la Jetson (por SSH):

  ```bash
  ~/Desktop/Programas/Boletas-Corte-Laser/jetson/iniciar_servidor.sh --definir-contrasena-config
  ```

  (pide la contraseña nueva dos veces y termina; no hace falta detener el servidor).

Un servidor de una versión anterior no tiene configuración compartida: la app
lo detecta y sigue usando la de cada PC. **Actualice el servidor antes de
instalar la app nueva en las PCs**: el servidor anterior tampoco guarda la
casilla nueva «Verificar la cantidad de piezas» al editar una boleta. Con un
servidor sin la identificación del autorizado, la app no guarda una boleta que
la tenga (lo explica) y los motivos de reimpresión y las dimensiones
de las impresoras quedan solo en cada PC.

---

## 📦 Empaquetar como ejecutable (.exe)

Con [PyInstaller](https://pyinstaller.org/):

```bash
cd "Boletas Corte Laser/src"
python -m PyInstaller --onefile --windowed --noupx --icon boletas/ui/recursos/icono.ico --add-data "boletas/ui/recursos/icono.ico;boletas/ui/recursos" main.py
```

El ejecutable queda en `src/dist/`. PyInstaller detecta automáticamente los
módulos del paquete `boletas/` al seguir los imports desde `main.py`, e incluye
Qt (PySide6) por su cuenta. Las únicas opciones extra son las del icono:
`--icon` le pone `boletas/ui/recursos/icono.ico` al `.exe` (y a sus accesos
directos) y `--add-data` lo mete dentro para que la app lo use en sus ventanas
y en la barra de tareas (`theme._poner_icono`). Para cambiar el icono basta con
reemplazar ese `.ico` (con varios tamaños dentro: 16 a 256 px). El `.exe` pesa
más que con CustomTkinter porque lleva Qt dentro.

> El comando regenera `main.spec`. No compiles con un `main.spec` antiguo
> (`pyinstaller main.spec`) de la versión con CustomTkinter.

### Publicar una actualización (releases de GitHub)

En **⚙ Configuración → General** hay un botón **«Buscar actualizaciones…»**.
La aplicación **nunca** busca actualizaciones por su cuenta: solo al pulsarlo.
Consulta el último *release* publicado del repositorio (`config.GITHUB_REPO`),
y si su versión es más nueva que la instalada pregunta si se quiere
actualizar. Si sí, descarga el `.exe` adjunto (comprobando tamaño y SHA-256; si
GitHub no indica el SHA-256, no se instala),
lo pone en lugar del actual y ofrece reiniciar la aplicación (antes se cierran
las boletas abiertas, que avisan si tienen cambios sin guardar).

Para publicar una versión nueva **no hay que compilar a mano**: el workflow
[`.github/workflows/release.yml`](.github/workflows/release.yml) lo hace solo
cada vez que llegan cambios a `main` (p. ej. al hacer merge de un pull request):

1. Antes del merge, suba `VERSION_APP` en `src/boletas/config.py`
   (p. ej. de `"1.0.1"` a `"1.1.0"`).
2. Haga el merge a `main`. GitHub Actions compila el `.exe` en Windows y crea
   el release `v` + la versión, apuntando al commit de `main`, con el `.exe`
   adjunto y notas generadas a partir de los cambios.

Si ya existe un release con esa versión, el workflow no publica nada (solo
deja un aviso en la pestaña Actions): se olvidó subir `VERSION_APP`. También
se puede lanzar a mano desde Actions → Release → *Run workflow*. Si hiciera
falta publicar sin el workflow:

```bash
gh release create v1.1.0 src/dist/main.exe --target main --title "v1.1.0" --notes "Qué cambió…"
```

Las notas del release se muestran al preguntar si se quiere actualizar. Los
borradores y las pre-versiones no se ofrecen. Desde el código fuente
(`python main.py`) no se reemplaza nada: solo se ofrece abrir la página del
release. La carpeta del `.exe` debe permitir escribir (allí se descarga la
versión nueva; el ejecutable anterior queda como `.old` y se borra al
siguiente arranque).

---

## 🧩 Cómo hacer cambios habituales

| Quiero…                                   | Edito…                                              |
|-------------------------------------------|-----------------------------------------------------|
| Añadir/renombrar una fase                 | `config.py` → `FASES` (y `REQUIRED_FIELDS`)         |
| Cambiar precio, materiales, colores, usos/prioridades, impresoras... | **⚙ Configuración** en la app (sin recompilar). Los valores por defecto están en `config.py` (`PRECIO_POR_GRAMO`, `MATERIAL_OPTIONS`, `COLORES_POR_MATERIAL`, `USOS`, `IMPRESORAS`, `TIPOS_IMPRESORA`...) |
| Hacer editable un valor nuevo de `config.py` | Añadirlo a `ajustes.EDITABLES` y a `ui/config_window.py` |
| Actualizar los cursos de cada carrera     | `python herramientas/actualizar_cursos.py` (los descarga de tec.ac.cr y regenera `cursos_tec.py`) |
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
- `http.server` / `urllib` — servidor de la Jetson y conexión desde las PCs (vienen con Python)
- [openpyxl](https://openpyxl.readthedocs.io/) — reporte en Excel e importación del Excel anterior
- [cryptography](https://cryptography.io/) — cifrado de la copia local (solo en las PCs)
- [PySide6](https://doc.qt.io/qtforpython-6/) — interfaz gráfica con Qt 6
  (ventanas, tablas, hoja de estilos)
- [waitress](https://docs.pylonsproject.org/projects/waitress/) — *opcional*,
  servidor del portal web para estudiantes (sin él se usa el de la biblioteca
  estándar). El portal no necesita PySide6 ni openpyxl.
