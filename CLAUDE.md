# CLAUDE.md

Guía para Claude Code (y cualquier asistente) al trabajar en este repositorio.
Para el contexto del dominio, el estado actual y las decisiones pendientes, lee
también [Context.md](Context.md). La documentación de usuario está en
[README.md](README.md).

---

## ⚠️ Reglas obligatorias (aplican en TODAS las sesiones)

1. **Código modular.** Todo cambio debe mantener (o mejorar) la separación por
   capas y la regla "una responsabilidad por archivo":
   - Constantes del dominio → `src/boletas/config.py`.
   - Acceso a datos → `src/boletas/repository.py` (la UI nunca toca SQLite
     directamente).
   - Lógica de negocio sin interfaz → `src/boletas/services.py` (o un módulo
     nuevo dentro de `src/boletas/` si crece).
   - Apariencia (colores, fuentes) → `src/boletas/ui/theme.py`.
   - Cada fase del formulario → su propio archivo en `src/boletas/ui/phases/`.
   - Integraciones externas nuevas (p. ej. Active Directory, SQLite, red local)
     → en su propio módulo/paquete, detrás de una interfaz clara, nunca
     mezcladas con widgets.
   - Si un archivo empieza a mezclar responsabilidades, sepáralo.

2. **Git: nunca `pull` ni `push`.** Claude no ejecuta `git pull`, `git push`,
   `git fetch` + merge ni nada que traiga o envíe cambios del remoto. Claude
   **solo hace commits** locales (en una rama que no sea `main`). Al terminar la
   respuesta, **recordar al usuario que haga el `push`**.

3. **Active Directory (AD) = SOLO LECTURA.** Cualquier operación contra el AD,
   ya sea hecha por Claude (comandos, scripts, pruebas) o por la aplicación,
   debe ser exclusivamente de lectura (búsquedas/consultas `search`/`Get-AD*`).
   Prohibido: crear, modificar, mover, renombrar, deshabilitar o borrar
   objetos, cambiar contraseñas, atributos o membresías de grupos
   (`Set-AD*`, `New-AD*`, `Remove-AD*`, `Add-ADGroupMember`, `ldap modify/add/
   delete`, etc.). El código que acceda al AD debe exponer únicamente métodos
   de lectura y, cuando la librería lo permita, abrir la conexión en modo
   solo lectura.

4. **TODO.md.** Si existe un `TODO.md` en la raíz, mantenerlo actualizado en
   cada sesión: marcar las tareas hechas, listar las que faltan y añadir las
   nuevas que surjan.

---

## Resumen del proyecto

App de escritorio en **Python + PySide6 (Qt 6)** para gestionar las boletas de
impresión 3D / corte láser del LAIMI. Cada boleta avanza por 6 fases y se
guarda en la base de datos SQLite `control_impresiones.db`. El reporte en
Excel se genera con openpyxl. Además, un **portal web de solo lectura**
(`src/web.py`, solo biblioteca estándar) deja que cada estudiante consulte con
su carné el estado y el historial de sus impresiones (pensado para la Jetson).

## Comandos

```bash
pip install -r requirements.txt          # dependencias (PySide6, openpyxl, cryptography)
cd src && python main.py                 # ejecutar (la base de datos se crea en el cwd)
cd src && python web.py                  # portal web de estudiantes (solo lectura; --help para opciones)

# Empaquetar (.exe en src/dist/). PyInstaller incluye Qt por su cuenta; no
# compilar con un main.spec viejo de la versión con CustomTkinter.
cd src && python -m PyInstaller --onefile --windowed --noupx --icon boletas/ui/recursos/icono.ico --add-data "boletas/ui/recursos/icono.ico;boletas/ui/recursos" main.py

# Publicar una actualización: subir config.VERSION_APP y hacer merge a main;
# .github/workflows/release.yml compila y crea el release vX.Y.Z (ver README)

# Servidor de boletas (en la Jetson, Python 3.6.9): ver README, «Servidor de boletas en la Jetson»
~/Desktop/Programas/Boletas-Corte-Laser/jetson/iniciar_servidor.sh
# Portal de estudiantes (en la Jetson, python3.8): mismo directorio, iniciar_portal.sh
```

No hay suite de tests ni linter configurado. `services.py`, `repository.py` y
`seguimiento.py` se pueden probar sin abrir ventanas; el portal, arrancando
`web.py --db <prueba.db>` y consultando `POST /api/consulta` (o con Playwright).
El portal debe seguir funcionando con Python 3.8 (en la Jetson, `python3.8`; su
`python3` es 3.6.9). La interfaz también se puede probar, sin mostrar ventanas
(`QT_QPA_PLATFORM=offscreen`, o `WA_DontShowOnScreen` para capturas con las
fuentes reales), ejecutando desde otra carpeta: la base de datos y
`configuracion.json` se crean en el cwd.

## Arquitectura (resumen)

```
src/main.py                 → boletas.ui.main_window.ejecutar(): QApplication + tema + App
src/boletas/config.py       → FASES, COLUMNAS, REQUIRED_FIELDS, opciones, precio (valores por defecto)
src/boletas/ajustes.py      → configuracion.json: opciones editables desde la UI, sin recompilar (la clave del servidor va protegida)
src/boletas/secretos.py     → protege la clave del servidor con DPAPI de Windows (ctypes, sin UI)
src/boletas/configuracion_compartida.py → ajustes compartidos entre PCs (en la Jetson, `/configuracion`) y hash de su contraseña
src/boletas/catalogo.py     → consultas sobre opciones (usos/prioridad, colores, impresoras, obligatorios)
src/boletas/fechas.py       → normaliza y lee fechas/horas escritas a mano (sin UI)
src/boletas/planificador.py → orden óptimo de impresión del día (sin UI)
src/boletas/repository.py   → BoletaRepository (alta/edición sobre SQLite, sin borrado; el número se reserva al abrir la boleta nueva, tabla `numeracion`); crear() elige local o servidor; `solo_lectura=True` y `por_carne()` para el portal
src/boletas/repositorio_base.py → RepositorioBase (interfaz común) + consultas derivadas (búsqueda, orden por prioridad), ErrorDatos
src/boletas/repositorio_remoto.py → RepositorioRemoto: misma interfaz vía HTTP al servidor de la Jetson (urllib)
src/boletas/repositorio_respaldado.py → RepositorioRespaldado: remoto + copia local; sin conexión lee de la copia y anota lo pendiente
src/boletas/respaldo_local.py → RespaldoLocal: archivo cifrado por servidor (lo último leído + altas/cambios por enviar), con bloqueo
src/boletas/bloqueo.py      → Bloqueo: archivo `.lock` de la copia local (una sola ventana la usa); se borra al soltarlo
src/boletas/cifrado.py      → Cofre: AES-256-GCM con la clave del servidor (`cryptography`; solo en las PCs, nunca en la Jetson)
src/boletas/envio_pendientes.py → EnvioPendientes: envía lo hecho sin conexión, sin duplicar ni pisar
src/boletas/sincronizacion.py → reglas puras: fusión de tres vías, altas ya enviadas, nombres con el número definitivo
src/boletas/repositorio_archivado.py → RepositorioArchivado: boletas de un semestre cerrado, solo lectura (en memoria)
src/boletas/semestres.py    → semestres cerrados: copia verificada de las boletas en `semestres/` junto a la base (sin UI, Python 3.6)
src/boletas/conexion_http.py → ClienteHTTP: peticiones que reutilizan las conexiones (gzip, reintento solo si es seguro)
src/boletas/conexion_segura.py → HTTPS con la Jetson: certificado reconocido por su huella (ConexionFijada)
src/boletas/certificado.py  → crea el certificado HTTPS del servidor con openssl (en la Jetson, Python 3.6)
src/boletas/intentos.py     → FrenoIntentos: bloquea por IP tras varias claves o contraseñas equivocadas
src/boletas/servidor.py     → servidor HTTP(S) de boletas para la Jetson (solo stdlib, Python 3.6), dueño único de la base SQLite
src/boletas/protocolo.py    → rutas, cabecera de clave y versión compartidas por servidor y cliente
jetson/                     → iniciar_servidor.sh / boletas-servidor.service (boletas, 8765) e iniciar_portal.sh / laimi-portal.service (portal, 8766)
src/boletas/excel_antiguo.py → lee el Excel de versiones anteriores para importarlo una vez (sin UI)
src/boletas/metricas.py     → totales y desgloses de las boletas para el reporte (sin UI)
src/boletas/reporte.py      → reporte en Excel con resumen, gráficos y detalle (openpyxl, sin UI)
src/boletas/services.py     → PricingService, PhaseDetector, UsuarioService (historial → AD)
src/boletas/reimpresion.py  → regresar una pieza a Impresión: archiva el intento + motivo (JSON `Reimpresiones`)
src/boletas/bandejas.py     → bandejas de una boleta (JSON `Bandejas`): totales, estado de cada una y avance (sin UI)
src/boletas/historial.py    → historial de impresiones derivado de las boletas + Reimpresiones (sin UI)
src/boletas/demanda.py      → demanda de filamento por material y color (pendiente, en impresión, consumido)
src/boletas/cursos.py       → cursos que se ofrecen en INDICAR según la carrera (sin UI); datos en cursos_tec.py (generado por herramientas/actualizar_cursos.py, no editar a mano)
src/boletas/textos.py       → filtrar y comparar textos sin mayúsculas ni tildes (sin UI)
src/boletas/directorio_ad.py → DirectorioAD: consultas al AD (solo lectura, vía PowerShell)
src/boletas/prusaslicer.py  → gramos y tiempo desde G-code/.bgcode/3MF de PrusaSlicer (sin UI)
src/boletas/correos.py      → plantillas de los correos al usuario (autorización, inicio, finalización)
src/boletas/outlook.py      → abre un correo como borrador en Outlook (COM vía PowerShell, nunca envía solo)
src/boletas/actualizaciones.py → busca/descarga/instala el último release de GitHub (urllib, sin UI); solo al pulsar el botón
src/boletas/seguimiento.py  → lo que ve el estudiante de sus boletas en el portal (estado, pasos, detalles; sin datos privados)
src/web.py                  → boletas.web.servidor.ejecutar(): arranca el portal web (sin Qt)
src/boletas/web/app.py      → PortalApp (WSGI): página, POST /api/consulta, GET /api/salud, cabeceras de seguridad
src/boletas/web/limite.py   → LimiteConsultas: consultas por IP y minuto (frena la prueba de carnés al azar)
src/boletas/web/servidor.py → opciones de línea de comandos; waitress si está instalado, si no wsgiref con hilos
src/boletas/web/estatico/   → index.html, estilos.css, app.js (vanilla, todo con textContent), icono y manifiesto
src/boletas/ui/main_window.py → App: ventana principal (controlador)
src/boletas/ui/listado.py   → ListadoBoletas: búsqueda, filtro por fase, tabla y actualización automática (semestre actual o cerrado)
src/boletas/ui/semestres_window.py · consulta_semestre.py → cerrar y reabrir semestres (con contraseña) y consultar los anteriores
src/boletas/hoja_firmas.py  → números de cada página de la hoja de firmas, siempre completas (sin UI)
src/boletas/ui/hoja_firmas_window.py · hoja_firmas_pdf.py → elegir la primera boleta y las hojas, y dibujar el PDF (QPdfWriter)
src/boletas/ui/exportar.py  → exportar_reporte(): guardar como + reporte.generar, para cualquier repositorio
src/boletas/ui/menu_boton.py → botón «Texto ▾» que agrupa acciones (Herramientas, Vista) y menús de clic derecho
src/boletas/ui/componentes.py → piezas comunes: Ventana (secundaria, no modal), encabezado, barra de botones, boton(), texto(), tamaño según la pantalla
src/boletas/ui/variables.py → Variable/VariableBool: valor observable de cada campo (sin widgets)
src/boletas/ui/desplegable.py → Desplegable (ignora la rueda del ratón), DesplegableFiltrable (se escribe y filtra) y DesplegableColores (cada opción con su color); usarlas siempre en lugar de QComboBox
src/boletas/ui/enlaces.py   → enlaza widgets <-> variables, GrupoOpciones (radios), restringir (patrón), al_perder_foco
src/boletas/ui/segundo_plano.py → en_segundo_plano(dueño, tarea, al_terminar): hilo + resultado en la UI
src/boletas/ui/dialogos.py  → info/aviso/error/confirmar y selectores de archivo (textos en español)
src/boletas/ui/tabla.py     → Tabla (QTableView + modelo): listados ordenables, fondo/color por fila, aviso de tabla vacía
src/boletas/ui/dialogo_registro.py → diálogo «operador + texto» (fallos de impresión y reimpresiones)
src/boletas/ui/boleta_form.py → BoletaForm: orquesta las secciones, navega (bloqueo de fases), valida, guarda
src/boletas/ui/arranque.py  → abrir_repositorio(): abre los datos o pregunta (sin conexión, cambiar la conexión, reintentar)
src/boletas/ui/conexion_servidor.py → al arrancar: pasa a HTTPS y confirma la huella del servidor
src/boletas/ui/sincronizador.py · conflictos.py → franja «sin conexión», sincronización periódica y preguntas por los conflictos
src/boletas/ui/config_window.py · plan_window.py · tabla_editable.py · colores_por_material.py → Configuración (colores en secciones por material) y Orden de impresión
src/boletas/ui/importar_slicer.py → botón «Desde PrusaSlicer…» (Recepción; llena también gramos y tiempo de la Revisión)
src/boletas/ui/enviar_correo.py → botones «✉ …» de correo (Impresión y Despegado)
src/boletas/ui/bandejas_revision.py · bandejas_impresion.py → editar las bandejas (Revisión) e iniciarlas/terminarlas (Impresión)
src/boletas/ui/duracion.py  → CampoDuracion: días, horas y minutos guardados como "H:MM"
src/boletas/ui/regresar_impresion.py → botón «↩ Volver a imprimir» (Despegado y Entrega)
src/boletas/ui/actualizar.py → botón «Buscar actualizaciones…» de la Configuración (pregunta antes de instalar)
src/boletas/ui/historial_window.py → ventana «🕘 Historial y demanda» (dos pestañas, solo consulta)
src/boletas/ui/phases/      → una PhaseSection por fase + registro PHASE_CLASSES
src/boletas/ui/theme.py     → colores de cada fase, fuentes y la hoja de estilos (QSS) única de la app
```

Dependencias apuntan hacia adentro: UI → services/config → repository. La capa
de datos no importa nada de la UI. El portal web (`boletas/web/`) es otra capa de
presentación: usa `seguimiento.py` y el repositorio, y **nunca** importa `ui/`
(en la Jetson no hay PySide6) ni escribe en la base de datos.

### Añadir o cambiar una fase

1. `ui/phases/faseN_nombre.py`: subclase de `PhaseSection` con
   `build_widgets(frame)` y, si hace falta, `on_populate(data)` /
   `on_collect(form_data)`.
2. Registrarla en `ui/phases/__init__.py` (`PHASE_CLASSES`).
3. Añadirla a `config.FASES`, sus columnas a `config.COLUMNAS`, etiquetas en
   `config.FIELD_NAMES` y obligatorios en `config.REQUIRED_FIELDS`.
4. Color en `theme.PHASE_COLORS`.

`boleta_form.py` no debe contener lógica específica de ninguna fase.

## Convenciones

- Idioma: código, comentarios, docstrings, mensajes de UI y commits en
  **español**.
- Cada módulo empieza con un docstring explicando su responsabilidad; las
  secciones dentro de una clase se separan con comentarios `# --- Sección ---`.
- Los valores editables de `config.py` (`ajustes.EDITABLES`) se pueden
  sobrescribir en tiempo de ejecución: léelos siempre como `config.X` al
  usarlos, nunca como valor por defecto de un parámetro ni con
  `from config import X`. Para preguntas derivadas usa `catalogo.py`.
- Los nombres de fase (`config.FASES`) se guardan tal cual en la columna
  `Fase Actual` de la base de datos: renombrar una fase implica migrar los datos
  existentes.
- Los módulos que importa el servidor (`servidor`, `protocolo`, `repository`,
  `repositorio_base`, `config`, `catalogo`, `fechas`, `excel_antiguo`,
  `configuracion_compartida`, `semestres`, `certificado`, `intentos`) deben
  seguir funcionando en **Python 3.6** (la Jetson): nada de `:=`,
  `dataclasses`, `ThreadingHTTPServer`, `removeprefix`, `dict | dict`...
- Bandejas: para saber dónde o qué se imprime de una boleta, mira `bandejas.de(registro)`
  antes que `Impresora_Num` (que solo es la última iniciada). Lo que falta para
  pasar de fase pero no impide guardar va en `PhaseSection.falta_para_avanzar()`,
  no en `problemas()`.
- Sin conexión: solo `SinConexion` activa la copia local. Un número puede ser provisional
  (`es_provisional`): no usarlo en correos, rótulos ni nada que salga de la app.
- Errores de datos: el repositorio lanza `ErrorDatos` (mensaje legible), la UI
  lo muestra con `ui/dialogos.py`.
- Interfaz (Qt): los widgets no llevan `setStyleSheet` propio; se marcan con
  propiedades (`theme.marcar(w, variante=..., color=...)`) y la hoja de estilos
  de `theme.py` decide el aspecto. La lógica de las fases lee y escribe
  `form.vars` (`Variable`), nunca los widgets. Lo que debe pasar solo cuando el
  operador hace clic va en `clicked`/`activated`/`textEdited`, no en señales
  que también dispara el programa (`toggled`, `currentIndexChanged`).
- Al cambiar estructura o comportamiento, actualizar `README.md` y
  `Context.md` si corresponde.
