# Context.md

Contexto del proyecto para retomar el trabajo entre sesiones. Las reglas de
trabajo están en [CLAUDE.md](CLAUDE.md).

_Última revisión: 2026-12-15._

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
| 1 | Recepción | operador, fecha/hora, nombre del usuario, cuenta, carrera, carné, teléfono, uso (+detalle), pieza, **color del filamento**, observaciones, copias, material, resolución, relleno, persona autorizada a recoger (identificación y nombre) |
| 2 | Revisión y Preparación | gramos de material, tiempo de impresión, **precio** (= g de una pieza × `PRECIO_POR_GRAMO` (50 ₡) × piezas, con piezas = copias + 1), **tipo de impresora** (MK4S / Core One Plus / XL / Cualquiera) con sus dimensiones, **bandejas** (opcional; JSON en `Bandejas`) |
| 3 | Impresión | **filamento** (material y color de la Recepción, solo lectura), confirmación del usuario (botón ✉ solicitar autorización), impresora (solo del tipo pedido), envío de correo (botón ✉ inicio), **lista de fallos** con fecha/hora/operador (solo se agregan, no se eliminan; JSON en `Fallo_Lista`), **notas de impresión**, **reimpresiones** (solo lectura; JSON en `Reimpresiones`). Con bandejas, la impresora y el inicio son de cada una |
| 4 | Despegado de Piezas | observaciones, ¿imprimió bien?, **verificar la cantidad de piezas** (`F4_Piezas_Verificadas`; el texto dice cuántas: original + copias), correo (botón ✉ finalización), botón ↩ Volver a imprimir |
| 5 | Entrega de Piezas | verificación de cobro, recibido conforme, botón ↩ Volver a imprimir |
| 6 | Cancelación | motivo de cancelación |

- **La fase «Reimpresión» se eliminó.** Al importar un Excel con el formato de
  7 fases, `excel_antiguo.py` lo adapta (`config.COLUMNAS_RENOMBRADAS` y
  `FASES_RENOMBRADAS`): la Cancelación pasa de `F7_*` a `F6_*`, las boletas en
  «6. Reimpresión» pasan a «5. Entrega de Piezas» y los datos de la antigua
  Reimpresión se conservan en columnas `Reimpresion_Antigua_*` de la base de
  datos (se descartan si estaban vacías).

- **Volver a imprimir (reimpresión):** desde `config.FASES_PUEDEN_REIMPRIMIR`
  (Despegado, Entrega) el botón de `ui/regresar_impresion.py` pide motivo y
  operador, archiva el intento actual con `reimpresion.nueva_entrada` en la
  lista de la Fase 3 (columna `Reimpresiones`, solo se agregan), vacía
  `config.CAMPOS_REINICIO_REIMPRESION` (F3 operador/fecha/hora/impresora/correo
  y todo F4/F5; fallos, notas y confirmación se conservan) y llama a
  `BoletaForm.regresar_a_fase` con `config.FASE_TRAS_REIMPRESION` (Revisión). Se
  aplica al pulsar «Guardar cambios». La boleta espera en Revisión, no en una
  Impresión vacía que confundía a los operadores; el planificador la lista como
  pendiente y el portal la muestra «En cola de impresión». Con bandejas sigue en
  Impresión mientras quede alguna iniciada.

- La fase actual se guarda en `Fase Actual`; `PhaseDetector` puede deducirla
  como la fase más avanzada con operador.
- En Revisión e Impresión el listado se ordena por prioridad de uso
  (Curso/Evento → Asistencia → Personal) y luego por fecha de recepción.
- Validación de campos obligatorios al avanzar de fase y al guardar
  (`catalogo.campos_obligatorios`, basado en `config.REQUIRED_FIELDS`). La
  Recepción se valida siempre al guardar, igual que la fase que quedaría como
  `Fase Actual` (`BoletaForm._fase_a_guardar`); las demás fases, si tienen operador.
  Si está incompleta se ofrece borrarla y guardar en la anterior
  (`_resolver_fase_incompleta`, `PhaseSection.borrar`), salvo que no se deba borrar
  (`se_puede_borrar`: bandejas ya iniciadas). También se puede volver con «Anterior»:
  las fases sin operador dejan de contar como alcanzadas.
- Fecha y hora: al salir del campo (y al validar) se normalizan con
  `fechas.py` («1/2/2026» → «01/02/2026», «2:30 p.m.» o «14:30» → «02:30 PM»);
  si no se pueden leer, la validación lo indica.
- Cantidad de copias solo acepta números; teléfono, dígitos y `+ - ( )`.
- **Bloqueo de fases:** una fase se abre si las anteriores están completas (o
  si ya se llegó a ella); un clic en su barra la hace fase actual. Cancelación
  (`FASES_SIN_ORDEN`) solo exige la Recepción y **no desbloquea nada**: estando
  en ella las demás fases siguen bloqueadas, «Anterior» vuelve a la fase más
  avanzada alcanzada (`_fase_maxima`) y «Siguiente» termina en la Entrega. Al guardar, `Fase Actual` =
  máx(fase más avanzada alcanzada, fase detectada por operadores, Cancelación si es
  la actual): volver atrás no retrocede la boleta, salvo que las fases que se dejan
  no tengan operador (`_descartar_fases_sin_empezar`). Al abrir se respeta la `Fase Actual` guardada
  si las fases previas están completas.
- Tiempo de impresión (Revisión): tres campos (días/horas/minutos) que se guardan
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
- Cada alta/edición es una transacción (`BEGIN IMMEDIATE`) que toca solo
  la fila de esa boleta, y cada consulta lee la base de datos: **dos PCs con la
  misma base no se pisan** los cambios de boletas distintas. Si otro equipo
  está escribiendo se espera hasta 10 s; los errores salen como `ErrorDatos`.
- **Importación del Excel anterior:** si no existe la base de datos y sí
  `config.EXCEL_FILE`, `excel_antiguo.leer` lo lee (con openpyxl) y se importa
  en la misma transacción que crea la tabla. El Excel no se toca. Si el Excel
  o la base de datos están dañados, la app avisa y se cierra sin crear nada.
- **Número al crear (2026-12-10):** al abrir una boleta nueva (o copia),
  `BoletaForm` llama a `reservar_numero()`: bajo `BEGIN IMMEDIATE` se toma
  `max(contador, MAX(ID)) + 1` y se guarda en la tabla `numeracion` (una
  fila, `ultimo`). El formulario muestra ese número como definitivo y `add`
  guarda con él (error si ya existe una boleta con ese número; si el registro
  no trae número, se toma uno en la misma transacción). Al cerrar sin guardar,
  `liberar_numero()` lo pasa **siempre** a la tabla `numeros_libres`;
  `reservar_numero()` toma primero el menor libre. Al guardar, si hay un libre
  menor que el reservado, `add` usa ese, deja libre el reservado y devuelve el
  número nuevo; `BoletaForm` avisa al operador del cambio (pedido de Chris,
  2026-12-10). Solo queda hueco si la PC se apaga con la boleta abierta. Si `Nombre_Pieza` llega
  vacío (la Recepción lo vacía cuando era el generado), se recalcula al
  guardar (`repositorio_base.nombre_pieza`); uno escrito a mano se respeta.
- **Clave del servidor protegida (2026-12-10):** `secretos.py` la cifra con
  DPAPI de Windows (ctypes, sin dependencias); `ajustes.py` la guarda en el
  JSON como `SERVIDOR_CLAVE_PROTEGIDA`, nunca en texto plano, y migra un JSON
  antiguo al arrancar. `BOLETAS_CLAVE` (variable de entorno) tiene prioridad.
  En la Jetson sigue en texto plano en `datos/clave`.
- **Dos equipos editando la misma boleta (2026-12-15):** al guardar se envía
  `huella_boleta` de los datos al abrirla; si en la base ya no coincide,
  `BoletaCambiada` (409) y `App._confirmar_reemplazo` pregunta, con los campos
  que se perderían. Una app anterior no envía la huella: gana el último.

## Servidor en la Jetson (2026-12-09)

- Jetson Nano, JetPack 4 (L4T R32.7.6), **Python 3.6.9**, usuario `laimi`.
  IP en la red del laboratorio (eth0): `172.18.186.135`; Tailscale:
  `100.123.115.54` (solo la usa Chris, para administrarla por SSH).
- Programa en `~/Desktop/Programas/Boletas-Corte-Laser` (copia de `src/`,
  `jetson/`, README). Datos en `datos/control_impresiones.db`; clave opcional
  en `datos/clave`.
- `servidor.py`: `http.server` + `ThreadingMixIn` (stdlib), JSON, puerto 8765,
  escucha en 0.0.0.0, clave opcional en la cabecera `X-Boletas-Clave`. Las
  escrituras pasan además por un `threading.Lock`. `request_queue_size = 128`
  (con el valor por defecto, 5, se rechazaban conexiones con muchas PCs a la
  vez).
- Las PCs usan `RepositorioRemoto` si `config.SERVIDOR_URL` (⚙ Configuración)
  tiene valor; si no, SQLite local. Las consultas derivadas (orden por
  prioridad, búsqueda, datos del usuario) se hacen en la PC con su propia
  configuración; el servidor solo da filas, altas, ediciones y n.º de impresión.
- `protocolo.VERSION`: la app lo compara al arrancar (igualdad exacta), así
  que subirlo deja sin servicio a todas las PCs con la versión anterior hasta
  actualizarlas. Para añadir rutas sin romper nada se anuncian en `/salud`
  (como `"configuracion": true`) y la app usa lo de antes si no están.
- **Configuración compartida (2026-12-12, v1.1.0):** con servidor, los ajustes
  de `configuracion_compartida.COMPARTIDOS` se guardan en la Jetson
  (`datos/configuracion_compartida.json`) vía `GET/PUT /configuracion`.
  `ajustes.sincronizar(repo)` los aplica al arrancar, al abrir una boleta y al
  abrir la Configuración. Guardarlos pide la **contraseña de la
  configuración** (hash PBKDF2-SHA256 con sal en `datos/contrasena_configuracion`;
  403 + 1 s de espera si no coincide). La primera PC que guarde define la
  contraseña; si se olvida: `iniciar_servidor.sh --definir-contrasena-config`.
  La clave del servidor no sirve para esto (cada PC la tiene guardada y la
  envía sola). Probado contra un servidor local: sin contraseña, contraseña
  mala/buena, cambio de contraseña, ajuste no compartido rechazado, valores
  inválidos (la PC conserva los suyos). **Falta instalarlo en la Jetson** (la
  Jetson no usa git: se copia `src/` y se reinicia `boletas-servidor`).
- Probado: 80 altas simultáneas (4 procesos × 20 hilos) en Windows y en la
  Jetson → números 1..80 sin repetidos y nombres de archivo correctos; 15
  altas simultáneas desde Windows a la Jetson por Tailscale; dos formularios
  nuevos abiertos a la vez (mismo número provisional) → #1 y #2.
- Protocolo 2 (2026-12-10): `POST /reservas` y `DELETE /reservas/<id>`. Probado
  en Linux: 80 reservas simultáneas (4 procesos × 20 hilos) en SQLite local y
  60 contra el servidor → sin repetidos; con números libres: 80 reservas
  (40 liberadas, 40 guardadas) → 1..40 sin huecos ni repetidos. Falta probar
  en Windows y la Jetson.
- Pendiente: instalar el servicio systemd (necesita sudo) y configurar el
  servidor en cada PC.

## Reporte en Excel (implementado)

- **Herramientas ▾ → Exportar reporte a Excel…** de la ventana principal → `reporte.generar`.
- `metricas.py` calcula los totales y desgloses; `reporte.py` solo les da
  forma con openpyxl. Hojas: **Resumen** (8 indicadores + gráficos de barras),
  una hoja por tabla de estadísticas (**Por fase**, **Por uso**, **Por
  material**, **Por color**, **Por mes**, **Por impresora**, **Por carrera**,
  **Por operador**; antes estaban todas en «Estadísticas»), **Boletas** (detalle completo como tabla de Excel, con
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

1. ~~Base de datos en una **Jetson Nano** en red local~~ ✅ Hecho: servidor
   de boletas (ver "Servidor en la Jetson"); falta activar el servicio y
   configurar las PCs. El portal web de estudiantes está listo para correr
   ahí (ver "Portal web de seguimiento"); falta instalarlo.
2. ~~Que **dos PCs** puedan escribir sin conflictos~~ ✅ Hecho con SQLite
   (ver "Persistencia actual" y sus limitaciones).
3. Apartado para **notas tipo post-it**.
4. ~~Autollenar datos a partir del carné~~ ✅ Hecho (ver "Active Directory").
5. ~~Lista de **cursos por carrera** con desplegable y buscador~~ ✅ Hecho (ver
   "Cursos por carrera y listas con filtro").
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
  más los gramos, el tiempo y el tipo de impresora (`printer_model`) de la Revisión (variables compartidas del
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
- La boleta va siempre maximizada (`Ventana.siempre_maximizada`). No quitarle el
  botón de maximizar: sin él, Windows la extiende sobre la barra de tareas.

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

## Actualizaciones desde GitHub (2026-12-10)

- Botón «Buscar actualizaciones…» en Configuración → General (junto a la
  versión instalada, `config.VERSION_APP`). No hay búsqueda automática: solo
  al pulsarlo, y siempre se pregunta antes de descargar e instalar.
- Fuente: el último release publicado de `config.GITHUB_REPO` (API pública,
  sin token; el repositorio es público). Etiqueta `vX.Y.Z` con el `.exe`
  adjunto. Un 404 significa «no hay releases todavía».
- Instalación (`actualizaciones.py`): descarga a `<exe>.nuevo` junto al
  ejecutable, verifica tamaño y SHA-256 (`digest` del asset), renombra el
  actual a `.old` (Windows permite renombrar un .exe en uso, no
  sobrescribirlo), mueve el nuevo a su lugar y relanza con
  `PYINSTALLER_RESET_ENVIRONMENT=1`. `limpiar_restos()` borra `.old`/`.nuevo`
  al arrancar.
- Desde el código fuente no se instala nada: se ofrece abrir el release.
- Publicación automática: `.github/workflows/release.yml` corre en cada push a
  `main` (merge), compila el `.exe` en `windows-latest` con Python 3.14 y crea
  el release `v` + `VERSION_APP` apuntando a ese commit de `main`. Si la
  etiqueta ya existe no publica nada: hay que subir `VERSION_APP` antes del
  merge. v1.0.0 y v1.0.1 se publicaron a mano desde `Chris-Development`.

## Portal web de seguimiento para estudiantes (2026-12-02)

- **Qué es:** página web (teléfono o computadora) donde el estudiante escribe su
  carné y ve un resumen (en curso, listas para retirar, entregadas, canceladas)
  y una tarjeta por boleta con el estado en palabras, una barra de avance por
  fases y, desplegable, las fechas de cada fase, filamento, material y tiempo
  estimados, costo, impresora, fin estimado y reimpresiones con su motivo.
- **Arranque:** `cd src && python web.py [--db …] [--puerto 8766]
  [--detras-de-proxy]`. Solo biblioteca estándar y **Python ≥ 3.8** (probado
  con 3.8 y 3.13): no importa `ui/` ni openpyxl, así que corre en la Jetson sin
  PySide6 (con `python3.8`, ya instalado allí: su `python3` es 3.6.9). Usa
  `waitress` si está instalado; si no, `wsgiref` con un hilo por petición.
  Instrucciones de systemd y de acceso externo en el README. En la Jetson:
  `jetson/iniciar_portal.sh` y el servicio `laimi-portal`, puerto **8766** (allí
  5000, 8080 —panel LAIMI Admin— y 8090 están ocupados).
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

## Semestres y actualización automática (2026-12-15, v1.2.0)

- **Pedido de Chris:** las boletas se manejan por semestre. Herramientas ▾ →
  🎓 Semestres guarda las actuales con un nombre, empieza de cero (numeración
  desde 1) y permite consultar y exportar las anteriores. Pide la contraseña
  de la configuración (la misma; sin servidor, su hash queda junto a la base).
- **Cierre** (`BoletaRepository.cerrar_semestre`): bajo `BEGIN IMMEDIATE`,
  `semestres.ArchivoSemestres.guardar` copia la tabla a
  `semestres/semestre-<fecha>-<hora>.db`, la relee y compara; solo entonces se
  vacían `boletas` y `numeros_libres`, `numeracion` vuelve a 0 y cambia la clave
  de la tabla `semestre`. Si algo falla: ROLLBACK y se descarta la copia. El
  nombre va dentro del archivo (en la Jetson, Python 3.6 bajo systemd no
  acepta tildes en nombres de archivo).
- **Boletas abiertas durante un cierre:** como los números se repiten, una
  boleta 5 vieja podría pisar la 5 nueva. `BoletaForm` guarda la clave del
  semestre al abrirse y la envía (`?semestre=`); si cambió, no se guarda.
  La v1.1.0 no la envía: a esa solo la frena `add` (número reservado mayor que
  el contador), así que **todas las PCs deben tener la v1.2.0 antes del primer
  cierre**.
- **Servidor:** `/estado` y `/semestres` sin subir `protocolo.VERSION`;
  `/salud` trae `"semestres": true`. Con un servidor anterior la app funciona
  y la ventana de semestres pide actualizarlo.
- **Consulta:** `RepositorioArchivado` + `ConsultaSemestre` (mismo listado,
  `BoletaForm(solo_lectura=True)`, historial y reporte).
- **Actualización automática** (`ui/listado.py`): cada
  `config.SEGUNDOS_ACTUALIZACION` (10) compara `repo.huella()` (fecha y tamaño
  del archivo) en segundo plano y solo relee si cambió; conserva filtro,
  búsqueda, selección y desplazamiento. Sin conexión lo dice en la barra
  inferior, sin diálogos.
- **Probado** (scripts temporales, en Windows y en la Jetson con 3.6.9):
  contraseña mala, nombre repetido, fallo simulado al vaciar, base anterior sin
  tabla `semestre`, 150 altas simultáneas durante un cierre (ninguna perdida ni
  repetida), boleta vieja rechazada, consulta, exportación y caída de conexión.
- **A tener en cuenta:** las boletas sin terminar también se archivan (se avisa
  cuántas son) y ya no se pueden avanzar; el portal de estudiantes solo muestra
  el semestre actual; el autocompletado con boletas anteriores empieza vacío
  cada semestre (queda el AD).
- **Reabrir** (`reabrir_semestre`, pedido de Chris): un semestre cerrado vuelve a
  ser el actual de todas las PCs. En la misma transacción se archiva lo que haya
  en curso (con nombre) y se recuperan sus boletas; la numeración sigue desde la
  mayor y cambia la clave. Su archivo se renombra a `.db.reabierto-<fecha>`
  (respaldo, fuera de la lista). La columna `nombre` de la tabla `semestre`
  guarda cuál es, para mostrarlo en la barra inferior y sugerirlo al cerrarlo.

## Hoja de firmas en PDF (2026-12-15, v1.2.0)

- **Pedido de Chris:** Herramientas ▾ → 📄 Hoja de firmas. Tres columnas (n.º
  de boleta, «Firma de autorización (correo)» porque también puede darse por
  correo, y recibido). Al principio, 50 boletas por página y rango libre; desde el
  2026-12-15 (pedido de Chris) **30 por página** (`config.BOLETAS_POR_HOJA_FIRMAS`),
  filas de ~8 mm y solo páginas completas: se elige la primera boleta y cuántas hojas.
- **Código NNN-carné-NN** (pedido de Chris, 2026-12-15): `repositorio_base.nombre_pieza`
  da el nombre del archivo. La hoja de firmas lleva solo el número (`061`). Al crear una boleta lo genera el
  servidor, así que la Jetson también debe tener esta versión. Las boletas ya
  guardadas conservan su nombre de archivo.
- `hoja_firmas.py` reparte los números; `ui/hoja_firmas_pdf.py` dibuja con
  `QPdfWriter` (sin dependencias nuevas). No lee boletas: solo sugiere la
  página de la próxima. Máximo 20 hojas por PDF (`hoja_firmas.MAXIMO_HOJAS`).

## Velocidad con el servidor de la Jetson (2026-12-15, v1.2.1)

- **Problema (Chris):** lento al crear y editar. Medido: la app tarda ~60 ms y
  el disco de la Jetson ~10 ms; el resto era red. Por Tailscale sin conexión
  directa (relevo DERP) cada ida y vuelta son ~150 ms y se abría una conexión
  por petición (2 idas y vueltas), con 3 a 5 peticiones seguidas por acción.
- **Solución:** conexiones reutilizadas (`conexion_http.py`; servidor en
  HTTP/1.1, respuestas en un solo envío y gzip), `POST /apertura` (todo para
  abrir una boleta en una petición), filtros, búsqueda, autocompletado y n.º de
  impresión provisional sobre la última lista leída, y refresco en segundo
  plano tras guardar. Abrir/guardar: de ~930 ms a ~200 ms con 300 boletas y
  150 ms de ida y vuelta; filtrar: de ~920 ms a ~16 ms.
- **Al añadir pantallas:** no encadenar peticiones al abrir o guardar; si hace
  falta otro dato, incluirlo en `abrir_boleta`.
- Compatible en los dos sentidos con la versión anterior (probado), pero la
  mejora completa necesita el servidor y la app nuevos. Si se repite una
  petición por una conexión cortada es solo en lecturas y ediciones, nunca en
  altas (podrían duplicarse).

## Revisión de seguridad (2026-12-15)

Chris eligió qué corregir de la lista de hallazgos. **Hecho:**

- **HTTPS app ↔ Jetson:** certificado propio (`certificado.py`, `openssl`) y
  huella confirmada en cada PC como en SSH (`conexion_segura.py`,
  `ui/conexion_servidor.py`, `SERVIDOR_HUELLA` local). El servidor distingue
  TLS de HTTP por el primer byte, en el mismo puerto, para no dejar fuera a
  las PCs sin actualizar; `datos/solo_https` cierra el HTTP. Confirmada la
  huella, la app nunca vuelve a HTTP. Límite: en la primera conexión la
  seguridad depende de que se compare la huella.
- **Freno de intentos** (`intentos.py`): 10 fallos por IP y minuto, aparte para
  la clave y para la contraseña de la configuración; responde 429.
- **Portal:** espera máxima de 10 s por petición, `Content-Length` negativo
  rechazado y cola de 128 conexiones.
- **`add` ignora campos que no son columnas.** Antes los creaba. Si una versión
  nueva añade columnas, hay que actualizar primero el servidor.
- **.3mf con scripts de posproceso:** se rechazan antes de llamar a PrusaSlicer.
- Textos con `=` en el reporte ya no son fórmulas; el actualizador exige
  SHA-256; «Orden de impresión» avisa si no puede leer los datos.

**Pendiente (Chris decidió no tocarlo por ahora):** el portal de la Jetson
arranca con `--detras-de-proxy` sin tener proxy, así que el límite de consultas
se evita falseando `X-Forwarded-For`; permisos de `datos/`; SSH con contraseña;
registro de cada `/estado`; aislamiento en systemd; respaldos fuera de la Jetson.

## Cambios pedidos por audio (2026-12-15)

- **Autorizado a recoger:** `Autoriza_Recoger` es ahora solo el nombre y la columna
  nueva `Autoriza_Identificacion` guarda el carné o la cédula. No se migraron las
  boletas viejas (tienen los dos datos juntos): la búsqueda «Autorizado»
  (`config.COLUMNAS_AUTORIZADO`) mira las dos columnas e ignora guiones. La
  identificación es opcional. El autocompletado nunca pisa un nombre escrito a mano.
- **Motivos de reimpresión:** `config.MOTIVOS_REIMPRESION` (compartido, editable) +
  `MOTIVO_OTRO`; se guardan como texto («motivo: detalle») en el mismo JSON.
- **Servidor anterior:** `/salud` trae `"autorizado"`. Sin él, `RepositorioRemoto`
  no guarda una boleta con identificación (el servidor la descartaría sin avisar)
  y no envía los motivos ni las dimensiones. **Actualizar primero la Jetson.**
- **Dimensiones de impresión:** `config.DIMENSIONES_IMPRESORA` (tipo → [X, Y, Z] en mm,
  compartido), por tipo y no por máquina. Se editan junto a los tipos y se muestran
  en la Revisión (`catalogo.dimensiones_texto`). Solo informan: no se comprueba que
  la pieza quepa.
- **Tipo de impresora desde PrusaSlicer:** `catalogo.tipo_desde_slicer(printer_model)`.
  La Core One y la Core One+ son ambas `COREONE`; las XL (`XL5IS`, `XLP2T`...) van a
  «XL»; `COREONEL` e INDX no corresponden a ningún tipo. No cuentan «Prusa» ni lo
  escrito entre paréntesis en el nombre del tipo.

## Cursos por carrera y listas con filtro (2026-12-15)

- **Pedido de Chris:** al marcar «Curso», ofrecer los cursos de la carrera de la
  persona, con filtro al escribir y aceptando uno que no esté; igual en el color.
- **El AD no tiene cursos** (revisado: atributos del estudiante, grupos y la OU
  `Cursos`, que está vacía). Del AD sale solo la carrera (`description`); los
  cursos salen de los planes públicos de tec.ac.cr, descargados con
  `herramientas/actualizar_cursos.py` a `cursos_tec.py`. La app no los consulta por
  internet: hay que regenerarlos y publicar una versión cuando cambien los planes.
- `cursos.carreras_de` empareja la carrera del AD con la del sitio por palabras, sin
  tildes ni «Ingeniería en». Mantenimiento Industrial incluye también los cursos de
  Ingeniería Electromecánica (el AD solo usa el nombre anterior).
- `ui/desplegable.py`: todas las listas usan `Desplegable` (ignora la rueda) o
  `DesplegableFiltrable`. No usar `QComboBox` directamente.

## Boletas con varias bandejas (2026-12-15)

- **Qué es:** piezas que comparten material, color, resolución y relleno pero no
  caben en una sola impresión. Es una sola boleta con una lista de bandejas (una por
  G-code) en la columna `Bandejas` (JSON, `boletas/bandejas.py`). Se descartó un «modo
  múltiple» que hubiera que activar y enlazar varias boletas (varios cobros y firmas).
- **Precio:** lista no vacía = suma de las bandejas, sin multiplicar por las copias
  (aunque quede una sola); lista vacía = gramos de una pieza × piezas, como siempre.
  Al dividir a mano una boleta con copias, los gramos quedan en blanco porque eran de
  una pieza.
- **Columnas deducidas:** `Uso_Material_g` y `Tiempo_Impresion_HHMM` son los totales
  (vacíos si a una bandeja le falta el dato, lo que bloquea la fase). `F3_Operador`,
  `F3_Fecha` y `F3_Hora` son los de la primera iniciada e `Impresora_Num` la de la última.
- **Numeración:** el número es la posición. No se puede quitar una bandeja si ella o
  una posterior ya se puso a imprimir, para que los números usados no cambien.
- **Reimpresión:** solo se reinicia la bandeja elegida; su intento se archiva en
  `Reimpresiones` con `bandeja` y `contenido`. Un fallo durante la impresión usa lo
  mismo («Falló: volver a imprimirla…»); la lista de fallos sigue siendo aparte.
- **Versiones:** `/salud` indica `"bandejas": true`; la app no guarda bandejas en un
  servidor sin eso, y `BoletaRepository.update` rechaza a una app anterior (no envía la
  columna y multiplicaría el precio por las copias). **Actualizar primero la Jetson.**

## Trabajo sin conexión (2026-12-16)

- **Antes** la app no abría sin la Jetson. Ahora `repository.crear()` devuelve
  `RepositorioRespaldado` (servidor + `RespaldoLocal`). Todo es del lado de la PC: el
  protocolo y el servidor no cambiaron.
- **Cuándo:** solo con `SinConexion` (red, tiempo agotado). Una clave mala (401), otro
  certificado u otra versión **no** activan la copia: se muestran como siempre. Ya sin
  conexión, la UI no vuelve a esperar a la red; solo `sincronizar()` la prueba en un hilo.
- **Sin servidor ni copia** (primera vez, o dirección mal escrita): `ui/arranque.py` deja empezar con la
  lista vacía, corregir la conexión o reintentar. Lo registrado antes de la primera conexión pasa a la
  dirección nueva si se corrige (`RespaldoLocal.mudar`).
- **Cifrado:** «la misma contraseña» (pedido de Chris) se entendió como la **clave del
  servidor**: de ella sale la llave (scrypt + AES-256-GCM). La contraseña de la
  configuración no sirve para esto porque la PC nunca la conoce; lo que ella protege
  queda bloqueado sin conexión. Sin clave del servidor, la llave va con DPAPI.
- **Números provisionales** desde `PRIMER_NUMERO_PROVISIONAL` (90001), a propósito
  imposibles de confundir con uno real: dos PCs sin conexión adivinarían el mismo «siguiente».
  No se repiten nunca en una PC (el contador va en la copia), porque una ventana abierta con uno lo
  usa para encontrar la boleta definitiva (`_registradas`).
- **Altas sin duplicados:** un POST no se puede repetir. Antes de enviarlo se guarda
  `enviado` (contenido y números que ya existían); si se pierde la respuesta,
  `sincronizacion.buscar_enviada` busca esa boleta en el servidor.
- **Cambios:** se guarda la boleta original (`base`) y los campos cambiados; al volver se
  comparan los tres (`fusionar`). El PUT lleva la huella: si otra PC guarda justo en ese momento, se
  compara de nuevo. Los conflictos esperan a `ui/conflictos.py`.
- **Semestre cerrado mientras tanto:** no se envía nada sin preguntar; si se reabrió y es la misma
  boleta (`es_misma_boleta`), se aplica normal.
- Un archivo por servidor (`respaldo_local-<resumen>.dat`), para no enviar a uno lo de otro;
  `.lock` evita que dos ventanas de la app se pisen.
- Desde el 2026-12-17 todo eso va en `respaldo/`. Al abrir se traen las copias que estaban junto a
  la app (nunca encima de una que ya exista) y, si la del servidor actual no se puede traer, se avisa
  en lugar de empezar otra. Los `.lock` se borran al cerrar, y los sueltos al abrir (`bloqueo.py`).

## Notas de diseño para lo que viene

- **Repositorios:** la interfaz pública está en `repositorio_base.RepositorioBase`
  (`load`, `all`, `search`, `filter_by_phase`, `get_next_id`, `get_by_id`,
  `numero_impresion`, `buscar_datos_usuario`, `reservar_numero`,
  `liberar_numero`, `add` → ID, `update`, `huella`, `semestre_actual`,
  `semestres`, `boletas_de_semestre`, `cerrar_semestre`, `reabrir_semestre`,
  `abrir_boleta`).
  Una operación nueva hay que añadirla al SQLite, al servidor, al remoto y al respaldado
  (que decide qué pasa con ella sin conexión).
  `por_carne` es la excepción: solo existe en el SQLite, porque el portal corre
  en la Jetson y lee el archivo directamente (en modo de solo lectura).
- **Opciones editables:** `config.py` tiene los valores por defecto;
  `ajustes.cargar()` (al arrancar `App`) aplica `configuracion.json` encima y,
  con servidor, `ajustes.sincronizar` aplica encima los compartidos de la Jetson.
  Nada debe capturar valores de `config` al importar (p. ej. como valor por
  defecto de un parámetro): leerlos en tiempo de ejecución.
- **Precio y copias:** `PricingService.calcular(gramos, copias)` multiplica por
  las piezas. Las métricas, la demanda y el planificador siguen contando los
  gramos de `Uso_Material_g` tal cual (una pieza): falta decidir si deben
  multiplicarse también por las piezas. Con bandejas no hay duda: son los totales.
- **Colores por defecto (v1.1.0):** solo los de la lista del proveedor, con su
  nombre en inglés (pedido de Chris, 2026-12-12); ASA queda sin colores
  (se escribe a mano). `ajustes.VERSION_COLORES` (en el JSON,
  `_VERSION_COLORES`): un `configuracion.json` con una versión anterior recibe
  una vez la lista por defecto **en lugar de** la suya; al guardarlo queda con
  la versión actual y los colores borrados a propósito no vuelven. Subir
  `VERSION_COLORES` al cambiar la lista por defecto. Las boletas viejas
  conservan su color en español (p. ej. «Rojo»), así que el historial y la
  demanda pueden mostrar el mismo color con dos nombres.
- **Pestaña Colores:** una sección plegable por material (`ui/colores_por_material.py`),
  en el orden de `MATERIAL_OPTIONS`. Dentro de cada una se conserva el orden guardado
  (es el de la lista de la Recepción) y un color nuevo va al final: no reordenar al
  abrir o guardar, porque cambiaría los ajustes compartidos y pediría la contraseña.
  Por lo mismo, `valores()` omite los materiales sin colores.
- **Colores repetidos:** al agregar un color que ya está en ese material sale una
  alerta, y no se puede guardar con filas repetidas (`textos.repetido`). La
  comparación sin mayúsculas ni tildes no está en `ajustes.validar` a propósito:
  esa también revisa el JSON al arrancar y, si falla, se pierden todos los
  ajustes. No detecta traducciones («Rojo» y «Red»).
