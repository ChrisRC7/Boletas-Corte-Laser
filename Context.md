# Context.md

Contexto del proyecto para retomar el trabajo entre sesiones. Las reglas de
trabajo están en [CLAUDE.md](CLAUDE.md).

_Última revisión: 2026-12-02._

---

## Qué es y para quién

- **Usuario final:** operadores del LAIMI que reciben solicitudes de impresión
  3D / corte láser de estudiantes y las siguen hasta la entrega.
- **Responsable / quien pide cambios:** Aguirre ("el jefe"). Sus peticiones
  están en [Cambios que quiere Aguirre.md](Cambios%20que%20quiere%20Aguirre.md).
- **Referencia visual:** `Foto de Referencia.jpg` es la boleta en papel; el
  formulario digital la imita (barras de color por fase, casillas).
- Se usa en computadoras Windows del laboratorio, distribuido como `.exe`
  (PyInstaller).

## Flujo de una boleta

| # | Fase | Campos clave |
|---|------|--------------|
| 1 | Recepción | operador, fecha/hora, nombre del usuario, cuenta, carrera, carné, teléfono, uso (+detalle), pieza, **color del filamento**, observaciones, copias, material, resolución, relleno |
| 2 | Revisión y Preparación | gramos de material, tiempo de impresión, **precio** (= g × `PRECIO_POR_GRAMO`, 50 ₡), **tipo de impresora** (MK4S / Core One Plus / Cualquiera) |
| 3 | Impresión | confirmación del usuario (botón ✉ solicitar autorización), impresora (solo del tipo pedido), envío de correo (botón ✉ inicio), **lista de fallos** con fecha/hora/operador (solo se agregan, no se eliminan; JSON en `Fallo_Lista`), **notas de impresión**, **reimpresiones** (solo lectura; JSON en `Reimpresiones`) |
| 4 | Despegado de Piezas | observaciones, ¿imprimió bien?, correo (botón ✉ finalización), botón ↩ Regresar a Impresión |
| 5 | Entrega de Piezas | verificación de cobro, recibido conforme, botón ↩ Regresar a Impresión |
| 6 | Cancelación | motivo de cancelación |

- **La fase «Reimpresión» se eliminó.** Al importar un Excel con el formato de
  7 fases, `excel_antiguo.py` lo adapta (`config.COLUMNAS_RENOMBRADAS` y
  `FASES_RENOMBRADAS`): la Cancelación pasa de `F7_*` a `F6_*`, las boletas en
  «6. Reimpresión» pasan a «5. Entrega de Piezas» y los datos de la antigua
  Reimpresión se conservan en columnas `Reimpresion_Antigua_*` de la base de
  datos (se descartan si estaban vacías).

- **Regresar a Impresión (reimpresión):** desde `config.FASES_PUEDEN_REIMPRIMIR`
  (Despegado, Entrega) el botón de `ui/regresar_impresion.py` pide motivo y
  operador, archiva el intento actual con `reimpresion.nueva_entrada` en la
  lista de la Fase 3 (columna `Reimpresiones`, solo se agregan), vacía
  `config.CAMPOS_REINICIO_REIMPRESION` (F3 operador/fecha/hora/impresora/correo
  y todo F4/F5; fallos, notas y confirmación se conservan) y llama a
  `BoletaForm.regresar_a_fase(2)`, el único caso en que una boleta retrocede
  (`_fase_maxima` baja). Se aplica al pulsar «Guardar cambios». Como F3 queda
  sin operador, `PhaseDetector` da Revisión, pero `Fase Actual` se guarda
  como Impresión y el planificador la vuelve a listar como pendiente.

- La fase actual se guarda en `Fase Actual`; `PhaseDetector` puede deducirla
  como la fase más avanzada con operador.
- En Revisión e Impresión el listado se ordena por prioridad de uso
  (Curso/Evento → Asistencia → Personal) y luego por fecha de recepción.
- Validación de campos obligatorios al avanzar de fase y al guardar
  (`catalogo.campos_obligatorios`, basado en `config.REQUIRED_FIELDS`). La
  Recepción se valida siempre al guardar; las demás fases, si tienen operador.
- Fecha y hora: al salir del campo (y al validar) se normalizan con
  `fechas.py` («1/2/2026» → «01/02/2026», «2:30 p.m.» o «14:30» → «02:30 PM»);
  si no se pueden leer, la validación lo indica.
- Cantidad de copias solo acepta números; teléfono, dígitos y `+ - ( )`.
- **Bloqueo de fases:** una fase se abre si las anteriores están completas (o
  si ya se llegó a ella); un clic en su barra la hace fase actual. Cancelación
  (`FASES_SIN_ORDEN`) solo exige la Recepción y **no desbloquea nada**: estando
  en ella las demás fases siguen bloqueadas, «Anterior» vuelve a la fase más
  avanzada alcanzada (`_fase_maxima`) y «Siguiente» termina en la Entrega. Al guardar, `Fase Actual` =
  máx(fase más avanzada alcanzada, fase detectada por operadores), así volver
  atrás no retrocede la boleta. Al abrir se respeta la `Fase Actual` guardada
  si las fases previas están completas.
- Tiempo de impresión (Revisión): dos campos (horas/minutos) que se guardan
  juntos en `Tiempo_Impresion_HHMM` como `H:MM` (`PhaseSection.duration_field`).
- Columnas nuevas de `config.COLUMNAS`: el repositorio las añade a la tabla al
  arrancar (`ALTER TABLE`), así una base de datos vieja sigue sirviendo.
- La restricción de teclado (`PhaseSection.restringir`) solo revisa lo que se
  inserta tecleando: los valores cargados por el programa y los borrados
  siempre se aceptan (si no, Tk apagaba la validación del campo).
- El nombre del archivo (`Nombre_Pieza`) solo se regenera cuando cambia el
  carné; un nombre escrito a mano se respeta.

## Persistencia actual

- Base de datos **SQLite** `control_impresiones.db` (`config.DB_FILE`, editable
  en ⚙ Configuración) con una sola tabla `boletas`: `ID Boleta` es la clave
  (entero) y el resto de `config.COLUMNAS` son texto, igual que en el Excel
  original (True → 'True').
- `BoletaRepository` abre una conexión por operación y devuelve **listas de
  diccionarios** (vacíos como ''). Ya no se usa pandas.
- Cada alta/edición/borrado es una transacción (`BEGIN IMMEDIATE`) que toca solo
  la fila de esa boleta, y cada consulta lee la base de datos: **dos PCs con la
  misma base no se pisan** los cambios de boletas distintas. Si otro equipo
  está escribiendo se espera hasta 10 s; los errores salen como `ErrorDatos`.
- **Importación del Excel anterior:** si no existe la base de datos y sí
  `config.EXCEL_FILE`, `excel_antiguo.leer` lo lee (con openpyxl) y se importa
  en la misma transacción que crea la tabla. El Excel no se toca. Si el Excel
  o la base de datos están dañados, la app avisa y se cierra sin crear nada.
- El ID nuevo es `max(ID) + 1` (si se borra la última boleta, su número se
  reutiliza). Si dos equipos crean la misma a la vez, el segundo recibe un
  aviso y vuelve a guardar.
- **Limitaciones:** dos equipos editando *la misma* boleta a la vez: gana el
  último que guarda. SQLite en una carpeta compartida de red depende de que el
  servidor de archivos respete los bloqueos; para muchas PCs convendría un
  servidor (la idea de la Jetson Nano).

## Reporte en Excel (implementado)

- **Herramientas ▾ → Exportar reporte a Excel…** de la ventana principal → `reporte.generar`.
- `metricas.py` calcula los totales y desgloses; `reporte.py` solo les da
  forma con openpyxl. Hojas: **Resumen** (8 indicadores + gráficos de barras),
  **Estadísticas** (tablas por fase, uso, material, color, mes, impresora,
  carrera, operador), **Boletas** (detalle completo como tabla de Excel, con
  números y fechas reales), **Usuarios** y **Fallos**.
- Criterios: estado = Cancelada / Entregada / En proceso; material, horas y
  monto **no** suman las boletas canceladas; «cobro verificado» = entregadas
  con la casilla de cobro marcada.
- Las métricas las elegí yo como punto de partida: **falta confirmar con
  Aguirre** cuáles quiere (y si quiere filtrar por rango de fechas).

## Estado del repositorio

- Rama de trabajo: `Chris-Development`; rama principal: `main` (PRs en GitHub,
  `ChrisRC7`).
- `build/`, `dist/`, `*.spec`, los `.xlsx`, los `.db` y `configuracion.json` están
  ignorados: el `.exe` se distribuye fuera del repositorio y los datos tienen
  información personal de los usuarios. (Antes de esto, `main.exe` y un Excel
  de ejemplo estaban versionados y siguen en el historial de git).
- No hay tests automáticos. Lo probado a mano en esta revisión (scripts
  temporales, no versionados): importación del Excel viejo, CRUD y búsquedas,
  escrituras simultáneas, archivos dañados, navegación de fases del formulario
  y el reporte abierto en Excel.

## Peticiones pendientes (de "Cambios que quiere Aguirre.md")

1. Base de datos en una **Jetson Nano** en red local (falta router). El portal
   web de estudiantes ya está listo para correr ahí (ver "Portal web de
   seguimiento").
2. ~~Que **dos PCs** puedan escribir sin conflictos~~ ✅ Hecho con SQLite
   (ver "Persistencia actual" y sus limitaciones).
3. Apartado para **notas tipo post-it**.
4. ~~Autollenar datos a partir del carné~~ ✅ Hecho (ver "Active Directory").
5. Lista de **cursos por carrera** con desplegable y buscador.
6. ~~Migrar a **SQLite** y añadir **export de resumen con métricas**~~ ✅ Hecho
   (falta confirmar con Aguirre qué métricas quiere en el reporte).
7. ~~Quitar la opción de eliminar fallos~~ ✅ Hecho.
8. ~~Renombrar Fase 7 "Cancelada" → "Cancelación"~~ ✅ Hecho (el repositorio
   migra los valores viejos al cargar, vía `config.FASES_RENOMBRADAS`).
9. ~~Editor de valores configurables~~ ✅ Hecho: ventana ⚙ Configuración
   dentro de la app, guarda en `configuracion.json` (`ajustes.py`). Al cargar se
   revisa la estructura y la coherencia; si no es válido se usan los valores
   por defecto y se avisa.

Otras funciones (2026-11-09): **orden de impresión del día** (`planificador.py`,
un rollo abierto por material+color salvo demanda > `GRAMOS_POR_ROLLO`),
colores por material, tipo de impresora, bloqueo de fases, autocompletado
desde el campo Nombre y reemplazo de datos al cambiar de persona.

## Active Directory (implementado)

- Módulo `src/boletas/directorio_ad.py` (`DirectorioAD`), solo lectura. Usa
  `DirectorySearcher` de Windows vía PowerShell con las credenciales de la
  sesión: no hay contraseñas ni librerías extra. Dominio `ESTUDIANTES.TEC.CR`.
- Atributos: `sAMAccountName` = cuenta (usuario del correo; los correos siempre
  son `@estudiantec.cr`), `employeeID` = carné, `name` = nombre completo,
  `mail` = correo, `description` = "SEDE - CARRERA".
- **Operador** (todas las fases): si se escribe una cuenta (con o sin
  `@estudiantec.cr`) o un carné, se sustituye por el nombre completo. Un texto
  con espacios (un nombre) se deja tal cual; una sola palabra que no exista en
  el AD también.
- **Cuenta / Carné** (Fase 1): llenan nombre del usuario (`Nombre_Usuario`),
  cuenta, carrera, carné y teléfono. Primero se buscan boletas anteriores del usuario
  (`BoletaRepository.buscar_datos_usuario`); si no hay, se consulta el AD. Solo
  se busca si el valor cambió; los datos encontrados **reemplazan** a los
  anteriores y se borran los autocompletados que el usuario nuevo no tenga
  (lo escrito a mano se conserva). En **Nombre del usuario** también se acepta
  correo o carné. Los estudiantes no suelen tener teléfono en el AD.
- Las consultas al AD corren en segundo plano (`BoletaForm.en_segundo_plano`).
  Si la PC no está en el dominio, simplemente no se autocompleta nada.

## Correos por Outlook (implementado)

- Plantillas en `src/boletas/correos.py` (sin UI), copiadas de los correos que
  el LAIMI enviaba a mano: autorización (costo), inicio y finalización. El
  asunto lleva `<Nombre_Pieza> (BOLETA <ID>)`; el destinatario es
  `Cuenta + AD_DOMINIO_CORREO`.
- `src/boletas/outlook.py` crea el correo con COM (`Outlook.Application`) vía
  PowerShell y lo **muestra** (`Display`), nunca lo envía: el operador revisa
  y pulsa Enviar. Solo funciona con Outlook clásico (el "Outlook nuevo" no
  tiene COM). La primera vez Outlook puede tardar en abrir (timeout 120 s).
- Botones en `ui/enviar_correo.py`: al abrir el borrador marcan la casilla
  correspondiente (autorización → `Confirmacion_Usuario` = «Correo
  Institucional»; inicio → `F3_Envio_Correo`; finalización → `F4_Envio_Correo`).
- Los emojis de los textos son aproximados a los de la plantilla original.

## PrusaSlicer (implementado)

- Módulo `src/boletas/prusaslicer.py` (sin UI) y botón en
  `ui/importar_slicer.py`. El botón solo está en la Recepción y llena material
  (`filament_type`), resolución (`layer_height`) y relleno (`fill_density`),
  más los gramos y el tiempo de la Revisión (variables compartidas del
  formulario). La Revisión ya no tiene botón propio.
- La conversión a opciones de la boleta está en `catalogo.material_desde_slicer`
  (FLEX → «Flex (TPU)» por coincidir con una palabra; desconocido → «Otro» con
  el tipo en el detalle) y `catalogo.opcion_cercana` (capa 0.3 → 0.28).
- Tras llenar valores se llama `PhaseSection.on_valores_externos(claves)` en
  cada fase; la Recepción lo usa para refrescar colores y el campo «Otro».
- G-code de texto: busca `; estimated printing time (normal mode) = …` y
  `; total filament used [g] = …` al final del archivo. `.bgcode` (MK4/Core
  One): lee los bloques de metadatos `clave=valor` (sin comprimir o deflate).
- `.3mf`: se slicea con la configuración del propio proyecto. `.stl`/`.obj`:
  necesita `PRUSASLICER_PERFIL` (un `.ini` exportado). Se ejecuta
  `prusa-slicer-console.exe --export-gcode` en una carpeta temporal.
- Si el perfil tiene densidad 0, PrusaSlicer da 0 g: se usa
  `cm³ × filament_density` (o `config.DENSIDAD_FILAMENTO`) y se avisa.
- El tiempo se redondea hacia arriba al minuto.
- Probado con PrusaSlicer 2.9.6.

## Historial de impresiones y demanda (implementado)

- **No hay opción de borrar boletas** (se quitó el botón 🗑 Borrar y
  `BoletaRepository.delete`): como el historial se deriva de las boletas,
  borrar una borraba sus impresiones. Lo que no sigue se cancela (Fase 6).
- `historial.py` (sin UI) arma el historial **a partir de las boletas**, sin
  tabla aparte: el intento actual (si tiene `Impresora_Num`) más los intentos
  archivados en `Reimpresiones`. Así las boletas viejas ya aparecen y no hay
  nada que sincronizar entre PCs. El resultado del intento actual sale de los
  operadores (F6 → Cancelada, F5 → Entregada, F4 → Despegada, si no En
  impresión).
- `demanda.py` (sin UI) agrupa por `catalogo.filamento_de` (material, o el
  detalle de «Otro», y color). Pendiente = fase < Impresión o Impresión sin
  impresora, sin canceladas; En impresión = Impresión con impresora;
  Consumido = gramos del historial (total y `DIAS_RECIENTES` = 30 días).
  Rollos = `ceil(gramos pendientes / GRAMOS_POR_ROLLO)`.
- Ventana `ui/historial_window.py`, en **Herramientas ▾ → Historial y demanda
  de material** de la ventana principal.

## Interfaz: jerarquía de botones (2026-11-29)

- Revisión de usabilidad: la ventana principal tenía 7 botones de colores
  compitiendo (Añadir, Copiar, Configuración, Orden, Historial, Exportar...).
  Ahora hay **un botón primario por zona** (`theme.boton_primario`: relleno de
  color) y el resto son secundarios (`theme.boton_secundario`: blanco con
  borde); las acciones que deshacen trabajo usan `theme.boton_delicado` (rojo
  sin relleno).
- Lo de uso ocasional se agrupa en menús `ui/menu_boton.py` (`MenuBoton`):
  **Herramientas ▾** en la ventana principal y **Vista ▾** (expandir/contraer)
  en el formulario. El mismo módulo arma el menú de clic derecho de la tabla.
- Ventana principal: barra inferior con la boleta seleccionada y sus acciones
  (Abrir, Nueva boleta con estos datos), columna **Usuario**, conteo por fase
  en los filtros y mensaje cuando la lista queda vacía. El ID sigue siendo la
  primera columna de la tabla (las acciones leen `values[0]`).
- Formulario: el selector de fase quedó entre Anterior y Siguiente (sigue
  siendo la única forma de pasar a Cancelación); botones Cerrar y Guardar
  cambios a la derecha; «Hoy» pasó a «Ahora»; los correos quedan junto a su
  casilla (fila AVISO DE INICIO en la Impresión).
- Se mantuvieron a propósito los colores de fase y las etiquetas en mayúsculas
  porque copian la boleta en papel.
- Ventanas de Herramientas con el mismo esquema (`ui/componentes.py`):
  encabezado de color, barra inferior con la acción principal en la esquina
  derecha (Guardar configuración, Imprimir orden, Abrir boleta) y
  `theme.activar_primario` para atenuarla cuando no aplica. El Historial ganó
  «Abrir boleta» (antes solo doble clic); Restaurar valores por defecto es
  `boton_delicado`. Avisos de tabla vacía (`AvisoVacio`) en la principal, el
  orden de impresión y el historial.
- Pantallas pequeñas: `ajustar_a_pantalla` recorta el tamaño inicial a la
  pantalla (en 1366×768 el formulario abre a 678 px de alto en vez de 860) y
  las tablas anchas (orden, historial) muestran una barra horizontal solo
  cuando no caben. Revisado con capturas de cada ventana a su tamaño mínimo.

## Interfaz en PySide6 / Qt (2026-12-01)

- La interfaz pasó de CustomTkinter a **PySide6 (Qt 6)** para que sea más
  fluida y se vea más moderna. Las capas de datos y servicios no cambiaron.
  Antes de migrar se guardó en un commit el último ajuste de rendimiento de
  CustomTkinter (`rendimiento.py`), que ya no hace falta y se eliminó.
- **Por qué es más fluida:** las tablas son `QTableView` con modelo (se llenan
  de una vez, sin crear un widget por celda) y Qt dibuja de forma nativa, sin
  un canvas por widget. Abrir una boleta, redimensionar y desplazarse ya no se
  traba; ir a una fase desplaza la vista con una animación corta.
- **Aspecto:** una sola hoja de estilos en `theme.py` (botones primario,
  secundario y delicado; pastillas de filtro; barras de fase con insignias
  «✓ Completa» y «● Fase actual»; barras de desplazamiento finas). Se
  conservan los colores de fase y las etiquetas en mayúsculas de la boleta.
- **Modelo de los formularios:** `ui/variables.py` reemplaza a
  `tk.StringVar`/`BooleanVar` con la misma idea (`get`, `set`, `observar`; los
  observadores se llaman en cada `set`) y `ui/enlaces.py` las une a los
  widgets. La lógica de las fases casi no cambió.
- Novedades pequeñas: columnas ordenables con clic en el título (ventana
  principal e historial; el orden de impresión no, porque va agrupado por
  impresora), botón para borrar el texto de búsqueda, Ctrl+S para guardar la
  boleta, diálogos con botones en español.
- La boleta se arma completa antes de mostrarse; si no existe, no se abre la
  ventana. Al guardar se cierra sin preguntar; con «Cerrar» o la X se pide
  confirmación si hay cambios sin guardar.
- Las ventanas secundarias (boletas y Herramientas) son independientes: cada
  una tiene su botón en la barra de tareas y la principal puede quedar
  delante. Al cerrar la principal se cierran todas; si una boleta tiene
  cambios sin guardar y el operador elige no descartarlos, la aplicación
  sigue abierta.
- Campos con formato (teléfono, carné, fechas, horas): no se puede escribir
  ni pegar texto que no cumpla el formato (tampoco reemplazando una
  selección); borrar sí se permite, para corregir un valor viejo.
- Tiempos medidos (equipo de desarrollo): abrir una boleta ≈ 60 ms y llenar
  la tabla principal con 5000 boletas ≈ 25 ms.
- El `.exe` ya no necesita `--collect-data customtkinter`, pero pesa más
  porque incluye Qt.

## Portal web de seguimiento para estudiantes (2026-12-02)

- **Qué es:** página web (teléfono o computadora) donde el estudiante escribe su
  carné y ve un resumen (en curso, listas para retirar, entregadas, canceladas)
  y una tarjeta por boleta con el estado en palabras, una barra de avance por
  fases y, desplegable, las fechas de cada fase, filamento, material y tiempo
  estimados, costo, impresora, fin estimado y reimpresiones con su motivo.
- **Arranque:** `cd src && python web.py [--db …] [--puerto 8080]
  [--detras-de-proxy]`. Solo biblioteca estándar y **Python ≥ 3.8** (probado
  con 3.8 y 3.13): no importa `ui/` ni openpyxl, así que corre en la Jetson sin
  PySide6. Usa `waitress` si está instalado; si no, `wsgiref` con un hilo por
  petición. Instrucciones de systemd y de acceso externo en el README.
- **Capas:** `seguimiento.py` (sin UI) decide qué se muestra y redacta los
  textos; `web/app.py` (WSGI) sirve la página y la API; `web/limite.py` limita
  las consultas; `web/estatico/` es la página (HTML/CSS/JS sin librerías).
- **Interpretación de las fases** (`seguimiento._estado`): el operador/fecha de
  una fase se llenan al terminarla, salvo en la Impresión, donde marcan el
  inicio. Por eso Revisión con operador = «Revisada» (espera impresión),
  Despegado con operador = «Lista para retirar» (ahí se manda el correo de
  finalización) y Entrega con operador = «Entregada».
- **Datos que NO se muestran:** nombre, cuenta, teléfono, carrera, operadores,
  notas, observaciones, fallos. Basta el carné para consultar, así que conocer
  un carné ajeno no revela de quién es.
- **Seguridad:** la base de datos se abre en modo `?mode=ro`
  (`BoletaRepository(solo_lectura=True)`): no se puede escribir ni crear el
  archivo. Carné por POST JSON (no queda en la bitácora). Límite de
  `PORTAL_CONSULTAS_POR_MINUTO` por IP (con `--detras-de-proxy` se toma la IP
  que agregó el proxy, la última de `X-Forwarded-For`). CSP estricta, sin HTML
  armado con datos (todo con `textContent`).
- **Probado** (scripts temporales, no versionados): base de prueba con una
  boleta en cada estado, API y errores (400/405/413/415/429/503), límite de
  consultas con y sin proxy, capturas en teléfono (claro/oscuro) y computadora,
  recordar carné, enlace `/#carné`, actualización automática y caída del
  servidor.
- **Pendiente / por confirmar con Aguirre:**
  - ¿Basta el carné o se quiere algo más (p. ej. carné + número de boleta)?
  - ¿Qué datos mostrar? (se eligió un mínimo; el costo sí se muestra).
  - Poner el enlace del portal en los correos (`correos.py`), p. ej.
    `http://<servidor>/#<carné>`, cuando tenga dirección fija.
  - Dónde se publica: solo en la red del laboratorio, o con un túnel
    (Cloudflare Tunnel / Tailscale Funnel) para verlo desde fuera; consultar
    con TI de la universidad.

## Notas de diseño para lo que viene

- **SQLite / Jetson:** reemplazar solo `repository.py` manteniendo la misma
  interfaz pública (`load`, `all`, `search`, `filter_by_phase`, `por_carne`,
  `get_next_id`, `get_by_id`, `add`, `update`). Así ni la UI ni el portal
  cambian.
- **Opciones editables:** `config.py` tiene los valores por defecto;
  `ajustes.cargar()` (al arrancar `App`) aplica `configuracion.json` encima.
  Nada debe capturar valores de `config` al importar (p. ej. como valor por
  defecto de un parámetro): leerlos en tiempo de ejecución.
