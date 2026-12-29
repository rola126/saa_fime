# Sistema FIME

El sistema de la facultad, con un solo usuario y contraseña. Cada proceso es un módulo que el administrador enciende o
apaga (ver [Módulos y permisos](#módulos-y-permisos)):

- **Trámites**: constancias y otros documentos **100 % digitales** (PDF sin firma ni impresión) que cualquiera
  puede verificar en un portal público, con control de pago (pagado / no pagado / beca) y sincronización con la
  web de la FIME.
- **Mantenimiento**: fallas de las instalaciones y la limpieza que se pide, hasta que se terminan, las rutinas para que no fallen (TPM), el equipo de cada taller y los insumos.
- **Pagos**: fichas de pago, validar que se pagaron, conciliarlas con el banco y carpeta de auditoría en ZIP.
- **Solicitudes en línea**: la página donde los alumnos entran con su cuenta y piden sus documentos (con pestañas y manifest para celular).
- **Productos y compras**: solicitudes de compra, órdenes, recepciones, facturas XML/PDF y pagos a proveedores.
- **Materias y horarios**: las materias de cada plan y cuáles son la misma en otro, los grupos del semestre, quién da cada una y su horario: qué día, a qué hora y en qué salón. Se pone a mano o lo arma el sistema. Y las materias con costo, intrasemestrales e intersemestrales: la encuesta de cuáles abrir, que el alumno se apunte y pague, y su docente, salón y hora.
- **Docentes**: qué da cada uno y a qué horas puede, su horario, y la carta descriptiva y la planeación, hora por hora, que escribe de sus materias. Las academias: convocar, saber quién va, pasar lista y sacar la minuta. Y la asistencia de los docentes, con un checador de red que manda solo cada registro.
- **Protección de datos**: el aviso de privacidad, quién lo leyó y lo que cada persona pide sobre sus datos.
- **Laboratorios**: préstamos de herramienta y equipo de talleres, con bloqueo para no adeudo.
- **Calendario y avisos**: calendario interno (incluyendo días inhábiles y vacaciones) y avisos oficiales segmentados.
- **Capacitación**: cursos, certificaciones, PRODEP/SNI y constancias PDF del personal.
- **Atención**: dudas, quejas y sugerencias con folio `AT-XXXX` y seguimiento (acoso y violencia se canalizan a la UAdeC).
- **Tablero**: indicadores ejecutivos consolidados con comparativo vs. periodo previo e informe en PDF.
- **Extracurriculares**: actividades en las 6 áreas oficiales (tope 40 h c/u), acumulación combinada AE1–AE6 (aviso sin bloqueo al cubrir área), hasta 2 liberaciones por semestre, constancias PDF, avance/rezago en Excel y portal del alumno.
- **Oficios y minutas**: redactor tipo Word con hoja membretada oficial, borradores sin folio, machotes reutilizables, múltiples firmantes / Vo. Bo. / comisiones, firma digital PNG opcional, código QR verificable, PDF oficial, Word (`.docx`), acuses PDF, juntas que se convocan y se contestan, minutas por punto y seguimiento de acuerdos.
- **Reservas de espacios y recursos**: apartado de salones/auditorio y préstamo de equipo evitando empalmes con clases del horario, con entrega, devolución, comprobante PDF y Excel.
- **Evidencias de PTC**: lo que cada profesor de tiempo completo junta para Perfil Deseable (PRODEP), SNII y estímulo docente, qué le falta y su carpeta en ZIP.
- **Contabilidad de la FIME**: rubros y centros de costo, clasificación de ingresos/compras, gastos directos y comisiones bancarias (sin efectivo, con conciliación de salidas), cierres mensuales, PDF y Excel.
- **Badges (Open Badges 3.0)**: insignias digitales verificables con catálogo inicial limpio, firma Ed25519 (`did:web` en `/.well-known/did.json`), JSON-LD + VC-JWT, PNG horneado, verificación pública (`/insignia/:codigo`), botón «Agregar a LinkedIn», PDF con QR y lista de revocaciones. Para producción genera la llave con `python manage.py generar_llave_badges` y guárdala en `BADGES_LLAVE_PRIVADA`.
- **Cursos y diplomados (LMS ligero)**: catálogo inicial limpio, acceso para alumnos (`/alumnos`) y externos (`/cursos`) con recuperación y cambio de contraseña, tarifas diferenciadas alumno/externo integradas con fichas de `pagos` (regeneración y liberación automática/manual de vencidas), inscripción masiva, estante «Mis cursos», aula enfocada con Markdown seguro y navegación lineal, múltiples materiales por lección (PDF con visor integrado, galería de imágenes, Office, ZIP y texto), guía «Contenido y lecciones» y vista previa como alumno, avisos del curso, foro de dudas por curso y lección, sesiones con pase de lista y recálculo automático de asistencia, estadísticas por curso, edición completa de temario (con vista previa Markdown), exámenes autocalificados con historial y explicación al aprobar o agotar intentos, entregas de proyecto con nota, seguimiento paginado y Excel filtrado, permisos por curso para instructores asignados, duplicado como borrador, constancias PDF con QR (`/constancia-curso/:codigo`) e insignias Open Badges 3.0.

**Personas** (padrón de estudiantes y empleados) y **Configuración** (módulos, usuarios, grupos de permisos y bitácora) son
la base y no se apagan.

**Inicio** junta lo pendiente de los módulos de cada quien: documentos sin pagar, fallas abiertas, solicitudes en línea,
fichas por pagar, compras por autorizar, lista de arranque, préstamos vencidos, capacitaciones por vencer, casos de atención, actividades extracurriculares por aprobar, acuerdos de minutas pendientes y avisos vigentes.
El buscador universal (`Ctrl+K`) y el expediente 360° del alumno (`/expediente/<matrícula>`) solo muestran módulos encendidos y permitidos.

**Manual** (`/manual`, arriba a la derecha) dice qué hace cada sección y cómo se usa. A cada quien le salen solo las suyas; al
administrador, además, qué dejar listo antes de un ciclo y qué permisos darle a cada persona. Se puede imprimir o guardar en PDF. Sus
textos están en `frontend/src/manual.ts`, uno por cada pantalla del menú: una prueba exige que no falte ninguno.

**Hacia dónde va.** Todo lo de la facultad que la UAdeC no tiene ya en sus sistemas. Lo que hay, lo que falta, lo que se propone y en
qué orden está en [docs/plan-de-modulos.md](docs/plan-de-modulos.md): **ahí se ve dónde continuar**.

```
backend/    API REST (Django + Django REST Framework + JWT)
  constancias/     Trámites (con sello HMAC opcional SELLO_CLAVE), personas, configuración, buscador y expediente 360°
  mantenimiento/   Fallas (también QR/fotos de alumnos), limpieza, rutinas (hoja PDF), equipo e insumos (Excel)
  pagos/           Fichas de pago, validarlas, conciliarlas, precios y carpeta de auditoría ZIP
  solicitudes/     La página de los alumnos y lo que piden en ella
  compras/         Órdenes de compra, proveedores y el catálogo completo
  horarios/        Materias de cada plan, grupos del semestre, quién da cada una, salones, horario, planeación, academias y asistencia
  privacidad/      Aviso de privacidad y peticiones sobre datos personales
  laboratorios/    Material prestable y préstamos de talleres y laboratorios
  comunicacion/    Calendario interno (días inhábiles) y avisos oficiales segmentados
  capacitacion/    Cursos, certificaciones, PRODEP/SNI y constancias PDF del personal
  atencion/        Dudas, quejas y sugerencias con folio AT-XXXX y plazo de respuesta
  tablero/         BI consolidado de módulos encendidos e informe ejecutivo en PDF
  extracurriculares/ Actividades AE1-AE6, 6 áreas con tope 40 h, asistencia y liberación
  oficios/         Redactor tipo Word, firmantes múltiples, QR, DOCX, PDF, minutas y acuerdos
  reservas/        Apartado de espacios y recursos sin empalmes con clases (PDF y Excel)
  evidencias/      Evidencias de los PTC y qué les falta en cada convocatoria (convocatorias.py)
  contabilidad/    Rubros, centros de costo, gastos directos, comisiones y cierres mensuales
  badges/          Insignias Open Badges 3.0 (did:web, Ed25519, PNG horneado y verificación pública)
  cursos/          Cursos y diplomados (LMS ligero, acceso externo, pagos, exámenes, entregas y QR)
  acceso/          Entrada en dos pasos, bitácora y módulos
frontend/   SPA responsiva (React + TypeScript + Vite)
Dockerfile, railway.json   Despliegue en Railway (con Postgres); docker-compose.yml, docker/: VPS propio con Docker
```

**Para instalar en el servidor (internet) ve a [Instalación en el servidor (Docker, en internet)](#instalación-en-el-servidor-docker-en-internet).**
Lo siguiente es para desarrollar en una computadora Windows.

## Puesta en marcha (desarrollo, Windows)

### Backend

La base de datos es **Postgres**; en desarrollo corre en Docker (abre Docker Desktop):

```powershell
docker compose -f docker-compose.local.yml up -d db
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
$env:DJANGO_DEBUG = "1"
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py cargar_inicial
.\.venv\Scripts\python manage.py createsuperuser      # primer administrador (ver «Entrar al sistema»)
.\.venv\Scripts\python manage.py runserver 8000
```

### Frontend

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173  (redirige /api al backend)
```

### Todo en Docker (prueba local)

Para probar el sistema completo (API, frontend y base de datos) sin instalar Python ni Node, solo con Docker, en
`http://localhost:8010`, sin dominio ni HTTPS:

```powershell
docker compose -f docker-compose.local.yml up -d --build --wait
docker compose -f docker-compose.local.yml exec web python manage.py createsuperuser   # primer administrador
```

Solo escucha en `127.0.0.1`. Su base de datos es un Postgres propio (volumen `pgdatos`), que empieza **vacío**: el
padrón se sube desde Administración → Alumnos. Detener: `docker compose -f docker-compose.local.yml stop`; borrar todo y
empezar de cero: `docker compose -f docker-compose.local.yml down -v`. Tras cambiar código: repetir el `up -d --build`.
(El `docker-compose.yml` sin sufijo es el del servidor en internet; ver «Instalación en el servidor».)

## Entrar al sistema: el administrador y los demás usuarios

El sistema **siempre pide usuario y contraseña**: no existe ningún modo para entrar sin ellas (ni en
desarrollo, ni desde la misma computadora, ni en `/admin/`). Una cuenta nueva no entra hasta que tiene contraseña.

1. **Primer administrador** (una sola vez, desde la terminal; la contraseña se escribe sin mostrarse, de 10 o
   más caracteres y no común):

   ```powershell
   $env:DJANGO_DEBUG = "1"
   .\backend\.venv\Scripts\python.exe backend\manage.py createsuperuser      # desarrollo (Windows)
   ```

   ```bash
   docker compose exec web python manage.py createsuperuser                     # servidor
   ```

   `.\dev.ps1` lo pide solo cuando todavía no hay ningún administrador que pueda entrar.
2. **Los demás usuarios** (secretarias y otros administradores) los crea ese administrador dentro del
   sistema: **Configuración → Usuarios → Nuevo usuario** (nombre de usuario, rol, grupos y contraseña inicial). Ahí
   mismo cambia roles, restablece contraseñas y desactiva cuentas. También se puede en `/admin/`.
3. **Se olvidó la contraseña del administrador** (o hay que ponérsela a una cuenta que no tiene):
   `python manage.py changepassword <usuario>` (en Docker: `docker compose exec web python manage.py changepassword <usuario>`).

### El código del celular (segundo paso)

Además de la contraseña, **todos** escriben un código de 6 dígitos de una app (Google Authenticator, Microsoft
Authenticator u otra). La primera vez el sistema muestra un QR para configurarla; el panel `/admin/` pide el
mismo código, así que hay que haber entrado antes al sistema.

- **Alguien cambió o perdió su celular**: Administración → Usuarios → Editar → «Quitar su app de códigos». La
  configura otra vez al entrar.
- **Lo perdió el único administrador**: `python manage.py quitar_segundo_paso <usuario>` en el servidor.
- Los códigos dependen de la hora: el servidor y el celular deben tenerla en automático.

> Si tu base viene de una versión anterior con el «modo sin login», tiene un usuario `administrador` **sin
> contraseña** (a su nombre están los documentos de esas pruebas). Ponle una con
> `changepassword administrador`, o crea otro administrador y desactiva ese desde Administración → Usuarios.
> Si todavía quedara `AUTH_DISABLED` en algún script o `.env`, ya no hace nada: se ignora.

## Instalación en el servidor (en internet)

**El orden, paso a paso (laptop, Railway si hace falta y Hostinger): [docs/plan-de-despliegue.md](docs/plan-de-despliegue.md).**

Hay dos formas, las dos con la verificación de documentos en el mismo sitio (`/verificar/CÓDIGO`, la dirección del QR):

- **Railway con Postgres** (para enseñarlo): [docs/despliegue-railway.md](docs/despliegue-railway.md). Railway pone el HTTPS
  y el proxy, y la base de datos es un servicio Postgres suyo (en su red privada, sin acceso público). Se despliega de la
  rama que elijas. Respaldos: `python manage.py respaldar`.
- **VPS propio con Docker y Caddy**, por ejemplo de Hostinger (la definitiva; descrito abajo y en [docs/despliegue-vps.md](docs/despliegue-vps.md)).

### VPS propio con Docker

El sistema corre en un **VPS** con Docker, en un subdominio de la Facultad (p. ej. `tramites.fimemonclova.edu.mx`),
y **la verificación de documentos vive en el mismo sitio** (`/verificar/CÓDIGO`, la dirección del QR). Son dos
contenedores: **Caddy** (el único que escucha en internet, puertos 80 y 443, con HTTPS automático) y la aplicación
(API + frontend, sin puerto público). La base de datos Postgres (con todos los PDF emitidos) es un tercer contenedor con su volumen (`pgdatos`), así
que se puede recrear el contenedor sin perder nada.

**Guía completa, paso a paso (DNS, firewall, arranque, respaldos, actualización): [docs/despliegue-vps.md](docs/despliegue-vps.md).**

Resumen, en el servidor (Docker Engine con Docker Compose **2.24 o más nuevo**):

```bash
cp .env.example .env        # edita DJANGO_SECRET_KEY y DOMINIO; luego: chmod 600 .env
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_urlsafe(50))"   # para la clave

docker compose up -d --build --wait
docker compose exec web python manage.py createsuperuser     # primer administrador
```

Abre `https://<DOMINIO>` y entra con ese administrador (el DNS del subdominio debe apuntar ya al servidor). Las
secretarias y demás usuarios se crean en **Administración → Usuarios** (o en `/admin/`; las secretarias **sin** la
casilla «Administrador»). Los contenedores arrancan solos con el servidor (`restart: unless-stopped`) y Docker vigila
la aplicación con `GET /salud/`.

| Tarea | Comando |
|---|---|
| Estado / bitácora | `docker compose ps` · `docker compose logs -f web` (o `caddy`) |
| Actualizar a una versión nueva | `sh docker/respaldar.sh && git pull && docker compose up -d --build` (las migraciones corren al arrancar) |
| Restaurar el texto de las plantillas | poner `ACTUALIZAR_PLANTILLAS=1` en `.env` y `docker compose up -d` (pierde ediciones; quítalo después) |
| Detener / volver a arrancar | `docker compose stop` · `docker compose start` |

**Respaldo** (todo —documentos, PDF emitidos y usuarios— está en la base de datos). El contenedor lo hace **solo**
(`docker/entrypoint.sh`): uno cada día y otro antes de cada versión que cambie la base, en el volumen `respaldos`; comprueba que no
esté dañado y borra los de más de 14 días. Queda en la Bitácora, y en Inicio el administrador ve los días que van sin respaldo.
`sh docker/respaldar.sh` saca uno en ese momento a la carpeta `respaldo`, para llevárselo (cómo copiarlo fuera del servidor y
**restaurarlo**: ver [Respaldos](docs/despliegue-vps.md#respaldos-obligatorio) en la guía).

Notas: `DOMINIO` es lo único que hay que poner para la red: de ahí salen el certificado, `DJANGO_ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS` y `VERIFY_BASE_URL`. Si el nombre con que se entra no es `DOMINIO`, Django responde
«400 Bad Request». Para probar el conjunto en tu computadora: `DOMINIO=localhost` en `.env` (el navegador avisa del
certificado de prueba) y entra a `https://localhost`.

## La base de datos: dónde está y cómo no exponerla

La web no entrega archivos del servidor (solo el frontend compilado y la API), así que no hay una ruta que descargue la
base, y a la aplicación solo se entra con usuario y contraseña.

| Dónde está | Quién llega a ella |
|---|---|
| Desarrollo: Postgres en Docker, solo en `127.0.0.1:55434` | Quien use esa computadora |
| VPS propio: Postgres en Docker (volumen `pgdatos`, sin puerto público) | Quien administre el servidor (cuentas del sistema y grupo `docker`) |
| **Railway: servicio Postgres** (`DATABASE_URL`) | Solo el servicio «web», por la red privada de Railway. **Quita su acceso público** (TCP Proxy / `DATABASE_PUBLIC_URL`) y no la uses en ninguna variable (ver [docs/despliegue-railway.md](docs/despliegue-railway.md)) |

- **No se sube por error**: `.gitignore` excluye `*.sqlite3*`, `*.db`, `respaldo/`, `.env` y los `.xls/.xlsx`
  (los padrones reales; solo se versiona el de ejemplo de pruebas), y `.dockerignore` los deja fuera de la imagen.
- **Los respaldos contienen todo** (alumnos, documentos, PDF y usuarios): guárdalos en un disco o USB fuera de línea
  (ver «Contra ransomware»), nunca en una carpeta compartida o sincronizada ni en git. Un archivo
  `.dump` suelto vale lo mismo que la base. Se hacen con `python manage.py respaldar`.
- **Lo que sí hay que cuidar** es quién administra el lugar donde corre: en un VPS propio, quién tiene cuenta en él
  (SSH por llave, firewall con solo los puertos 22, 80 y 443; ver [docs/despliegue-vps.md](docs/despliegue-vps.md)); en
  Railway, quién tiene acceso al proyecto (activa la verificación en dos pasos). En ambos, que los respaldos no se
  pierdan. En el VPS lo único expuesto es Caddy con HTTPS: el servicio `web` del `docker-compose.yml` **no publica
  ningún puerto** (no le agregues `ports:`) y todo pasa por el login.

## Dejar la base en cero (pasar de las pruebas al uso real)

`python manage.py vaciar_documentos` borra **lo emitido** y conserva **la configuración**:

| Se borra | Se conserva |
|---|---|
| Documentos emitidos, sus PDF y sus fotografías | Carreras y planes de estudio, con sus materias |
| Fichas de pago, sus validaciones, las fotos de los tickets, los recibos oficiales, los depósitos del banco, las órdenes de compra, los clientes sin matrícula y los proveedores | Productos y servicios, con sus precios |
| Alumnos capturados (se crean solos al emitir), sus cuentas y lo que pidieron en línea | Tipos de documento (texto, campos, prefijo de folio) y puestos y firmas |
| Los grupos de cada semestre, quién da cada materia, los horarios, las encuestas de materias, las planeaciones de los docentes, las reuniones de academia y la asistencia de los docentes | Empleados |
| Los préstamos de laboratorio, los casos de atención, los oficios, las minutas, las reservas, las evidencias de PTC, los gastos y los cierres contables | El material de los laboratorios, el calendario y los avisos, los registros de capacitación, las series de oficios, los espacios y recursos, los rubros y los centros de costo |
| Las actividades extracurriculares con sus inscripciones y liberaciones, las inscripciones a cursos con lo que cada quien hizo, los avisos, dudas y sesiones de cada curso, las cuentas de externos y las insignias dadas | Las áreas de extracurriculares, los cursos y el catálogo de insignias |
| Los folios vuelven a empezar en `00001` (se cuentan con los documentos que existen) | Usuarios y contraseñas (también el administrador) |

Sin `--confirmar` solo **muestra** lo que borraría; con `--confirmar` lo borra en una sola operación (todo o nada),
reinicia los id y compacta el archivo. Antes de borrar: haz un respaldo y recuerda que **los códigos QR de esos
documentos dejan de validar** y que, si ya corriste `sincronizar_web`, la web de la FIME conservará su copia.

```powershell
# Desarrollo (Windows), desde la carpeta del proyecto:
$env:DJANGO_DEBUG = "1"
.\backend\.venv\Scripts\python.exe backend\manage.py vaciar_documentos              # solo muestra
.\backend\.venv\Scripts\python.exe backend\manage.py vaciar_documentos --confirmar   # borra
```

```bash
# Docker (servidor):
docker compose exec web python manage.py vaciar_documentos --confirmar
```

Empezar **totalmente** de cero (borrar también usuarios y lo editado en el panel) es borrar el volumen
de la base (`docker compose down -v`; en desarrollo, con `-f docker-compose.local.yml`); al arrancar se recrean las
carreras y plantillas iniciales, pero hay que volver a crear al administrador y reescribir cualquier cambio
hecho en `/admin/` (prefijos). Para casi todos los casos conviene `vaciar_documentos`.

## Carreras, documentos y campos (se administran en `/admin/`)

- **Carreras y planes de estudios**: la secretaria elige la carrera (se muestra con sus siglas) y su
  **plan**; la duración en semestres sale del plan (p. ej. IME: plan 966 de 10 semestres, plan A05 de 9) y
  el campo de semestre ofrece «1 de N … N de N». Un plan que ya no recibe alumnos nuevos se deja
  **activo mientras haya alumnos en curso**; cuando ya no tenga, se marca **inactivo** en
  `/admin/` → Planes de estudios (casilla «Activo» o la acción «Marcar como inactivos»). Un plan inactivo
  deja de ofrecerse, pero los documentos ya emitidos no cambian. **Excepción:** los tipos de documento con
  la opción «Acepta egresados» o «Para quien causó baja» (que pudieron estar en
  planes ya cerrados) sí permiten elegir carreras y planes inactivos, que se muestran marcados como
  «(inactivo)». Se configura por tipo en `/admin/` → Tipos de documento.
- **Tipos de documento**: cada uno tiene su texto y sus **campos propios** (texto, párrafo, fecha, mes y año, ciclo escolar, número,
  promedio, año, lista de opciones, semestre, periodo escolar, periodo vacacional), con clave, etiqueta y si es obligatorio. Las
  constancias tienen el mismo diseño. Constancia de Estudios: «Dirigida a» opcional (por defecto «A quien
  corresponda»), periodo, semestre, regular/irregular y periodo vacacional. El vacacional lo registra y **valida** el
  administrador (Administración → Vacaciones); salen **todos** los validados del semestre de la fecha de
  expedición (p. ej. los dos de enero – junio), según el día en que empiezan y, sin ninguno, la constancia
  va sin ese párrafo. Terminación:
  **sin destinatario**; mes y año de egreso (solo mes y año, p. ej. «junio de 2026») y promedio. Promedio (03):
  periodo, semestre y promedio general. El campo **Promedio** solo acepta de 0 a 100 con máximo dos
  decimales y siempre se imprime con dos (88.1 → 88.10).
- **Periodo escolar** (campo de tipo «Periodo escolar»; lo usan las constancias de Estudios y de Promedio):
  **no se escribe, lo pone el sistema** con la fecha de expedición. De enero a junio es «Enero – junio»
  y de agosto a diciembre «Agosto – diciembre», siempre del año de expedición. Julio (vacaciones) cuenta con
  «Enero – junio». Si el administrador cambia la fecha de expedición, el periodo la sigue. Lo que llegue del
  navegador para ese campo se ignora: el servidor lo calcula. Los documentos ya emitidos conservan lo que
  decían. Un campo propio puede usar este tipo desde «Texto y campos»; con documentos emitidos solo se
  puede alternar entre «Texto corto» y «Periodo escolar».
- **Justificante de Faltas (04)**, en **formato sencillo** (pensado para mandarse por correo y
  validarse desde el celular): letra más grande, sin «A quien corresponda», un recuadro con las fechas y el
  motivo, el cierre «ATENTAMENTE · En el bien fincamos el saber» con **Control Escolar** como firmante (no el
  Director) y, justo debajo, la tarjeta «Valida este documento» con el QR grande y el código. Campos: primer día, último día (opcional: vacío = un solo día), motivo de una lista cerrada (Salud,
  Familiar, Actividad académica o institucional, Trámite oficial, Causa de fuerza mayor) y documento
  presentado (opcional). Solo imprime la **categoría** del motivo, no detalles médicos ni personales. El
  periodo sale como se escribe en español (`10 de diciembre de 2026`, `del 7 al 11 de diciembre de 2026`) con
  la variable `{rango_fechas}`, que existe en cualquier tipo que tenga un campo `fecha_inicio` (y, opcional,
  `fecha_fin`); el sistema exige que `fecha_fin` no sea anterior a `fecha_inicio`. Las fechas no pueden ser
  futuras. En el detalle y en el portal las etiquetas salen sin la instrucción entre paréntesis del formulario.
- **Folio por área**: cada tipo de documento puede llevar su prefijo de folio (`/admin/` → Tipos de
  documento → «Prefijo del folio»; solo letras, números y guiones, se guarda en mayúsculas). Cada prefijo lleva
  **su propio consecutivo** que reinicia cada año: p. ej. las constancias con `SACAD` van `SACAD-2026-00001, 00002…` y el
  Justificante de Faltas (Control Escolar) lleva `CE-2026-00001, 00002…` aparte. Los tipos con el mismo prefijo
  comparten consecutivo; sin prefijo, sus documentos salen sin folio. Cambiar el prefijo de un tipo solo afecta a los
  documentos que se emitan después. `cargar_inicial --actualizar` restaura `CE` en el justificante.
- **Puestos y firmas** (Administración → Puestos y firmas): catálogo de puestos con el nombre de quien los
  ocupa. Vienen Director, Secretario Académico, Secretario Administrativo y Control Escolar, y se pueden agregar
  más. Cada documento elige quién firma (Tipos de documento → «Configurar»); si no se elige, firma el Director.
  Sin nombre, la hoja imprime solo el puesto. Los cambios salen en los documentos que se emitan después; los ya
  emitidos conservan su PDF. Para el Justificante firma Control Escolar y **falta capturar el nombre**.
- **Formato de la hoja** (campo «Formato» de cada tipo, en `/admin/`): *Oficial* (las constancias) o
  *Sencillo*. Solo cambia el aspecto de los documentos que se emitan después; los ya emitidos conservan su
  PDF. En la plantilla, un bloque cuyas líneas empiezan con `! Etiqueta | valor` dibuja el recuadro de datos
  grandes (el primero es el principal).
- **Fotografía del alumno (opcional, en cualquier constancia)**: la secretaria elige un archivo o **toma la foto con
  la cámara web** (botón «Usar cámara»: se ve en un marco 5:6, que es justo lo que se recorta). El navegador solo
  da acceso a la cámara en **HTTPS o en `localhost`**: por `http://` desde otra computadora el botón no aparece
  y queda la opción de elegir archivo (en el servidor en internet siempre hay HTTPS). El navegador la reduce y el servidor la valida (solo JPG/PNG, mínimo
  240 px por lado, máximo 2 MB), la recorta a **tamaño infantil 5:6 (2.5 × 3 cm)**, la recodifica a JPEG y le
  quita los metadatos (p. ej. ubicación GPS). Va en la hoja junto al nombre y queda **sellada** con el
  documento (su huella entra en la del documento: si alguien cambia la foto guardada, el portal lo marca
  «alterado»). **No se guarda como expediente del alumno**: solo existe ligada a cada documento. En el
  portal público, quien verifica el código ve esa foto para compararla con quien presenta el documento (solo
  si el documento está vigente e intacto); la web de la FIME que recibe `sincronizar_web` **no** la recibe.
- **Número de tipo**: cada tipo de documento tiene un número de dos dígitos (01 Constancia de Estudios, 02
  Constancia de Terminación, 03 Constancia de Estudios con Promedio, 04 Justificante de Faltas…) que se asigna solo, se ve junto al nombre en la lista y el detalle y sirve para
  filtrar la lista por tipo. **No va en el folio** (que es un solo consecutivo por año). Una vez que hay
  documentos de ese tipo, su número ya no se puede cambiar.
- **Texto de la plantilla**: variables `{nombre} {matricula} {carrera} {duracion} {fecha} {folio} {institucion}
  {dependencia}` y la clave de cada campo (`{semestre}`); un fragmento opcional se escribe
  `[si:clave] … {clave} … [/si]`. Un bloque (separado por una línea en blanco) que empieza con `# ` es un
  subtítulo, uno cuyas líneas empiezan con `>` es el destacado del interesado (primera línea = nombre) y uno
  cuyas líneas empiezan con `|` es la ficha de datos (`| etiqueta | valor |`).
- **Valor inicial de un campo**: sale ya escrito en el formulario; si el campo no es obligatorio la secretaria
  puede borrarlo para omitirlo (p. ej. «A quien corresponda»). También se usa en los documentos emitidos antes
  de que existiera el campo, que así no cambian.
- **Ajuste a una hoja**: el texto se compone con el interlineado del Word y, solo si no cabe, se aprieta por
  pasos; si ni así cabe, el documento no se emite.
- **Validación documental** (ver [Validación digital](#validación-digital)): el PDF no lleva firma; una tarjeta con
  QR, código de verificación, folio y portal permite comprobar su autenticidad.
- **Membrete y pie**: igual que el Word oficial (medidas tomadas del encabezado/pie del `.docx`): logo UAdeC
  y logo FIME, franja azul `#3251AC` bajo el encabezado y, en el pie, franja azul + franja dorada `#BF9B4C`
  con la dirección (`PIE_DIRECCION`) en Arial 10 pt.
- **Cuerpo (diseño premium)**: fecha a la derecha, título en Times con el folio al costado y filete dorado,
  nombre del interesado destacado, ficha de datos académicos, receso vacacional opcional y, tras
  «ATENTAMENTE», el lema «En el bien fincamos el saber» (variable `LEMA`; vacía = sin lema). Los documentos son
  **digitales: no llevan renglón ni espacio de firma**; bajo el lema solo van el nombre y puesto de quien firma
  (ver «Puestos y firmas»).
- **Validación al emitir**: el nombre y los campos solo admiten caracteres que el PDF dibuja (letras con
  acentos, ñ, ü… pero no `Ł`, `Ő`, etc.; se avisa en lugar de imprimir un recuadro negro). Si el texto no cabe
  en una hoja, el documento **no se emite** ni gasta folio. El folio usa el año de la hora local.
- **Fecha de expedición**: es la de hoy; solo el administrador puede cambiarla (nunca a una fecha futura).
- `python manage.py cargar_inicial --actualizar` restaura las plantillas iniciales (**pierde las ediciones**, también las hechas en Administración → Tipos de documento); con
  `.\dev.ps1 -ActualizarPlantillas` se hace al arrancar. El PDF se dibuja **una sola vez, al emitir**, y
  se guarda; editar una plantilla después no cambia los documentos ya emitidos.

## Enviar el documento (correo y WhatsApp)

En el detalle de un documento que ya puede entregarse (Pagado, Beca o Sin costo) aparece **«Enviar el documento»**:

- **Por correo**: solo a direcciones **@uadec.edu.mx**. En la pantalla **solo se escribe lo que va antes del @** (el
  dominio ya está puesto y se muestra a quién se enviará, para evitar errores de dedo); el servidor vuelve a exigir
  el dominio exacto y rechaza cualquier otro o un subdominio. El servidor manda el PDF **adjunto**, con el enlace de verificación en el texto. Hay que dar de alta
  una cuenta de correo de la Facultad en `.env` (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`; ejemplo en `.env.example`) y reiniciar con `docker compose up -d --build`. Sin
  `EMAIL_HOST` la pantalla avisa que no está configurado. La dirección **no se guarda** en ningún lado; el
  sistema solo registra en su bitácora qué folio envió qué usuario. El envío funciona aunque se entre por `http`,
  porque lo hace el servidor.
- **Por WhatsApp**: solo **abre la conversación** (`wa.me`) con el número que se capture (10 dígitos = México) y un
  mensaje ya escrito; la persona **descarga el PDF y lo adjunta** ella misma. WhatsApp no permite adjuntar un archivo
  desde un enlace, y enviarlo de forma automática exige la API de pago de Meta.

Un documento «No pagado» o cancelado no se puede enviar por ningún medio.

## Roles

- **Administrador** (`is_staff`): ve todos los documentos, cancela, y crea usuarios y plantillas en
  `/admin/`. En el panel es la casilla «Administrador» del usuario (al guardar se sincroniza con
  `is_superuser`, así que quien es administrador también puede usar `/admin/`).
- **Personal** (usuario sin `is_staff`): puede lo que le dan sus grupos, más o menos lo que se le marque o se le quite a
  esa persona.
- Los documentos emitidos **no se editan ni se borran**: se cancelan. Solo el control de pago es editable.

### Módulos y permisos

- **Configuración → Módulos**: el catálogo, con un interruptor por módulo. Apagado desaparece del menú y el servidor lo
  niega a todos, también al administrador, pero **no borra nada**: al encenderlo vuelve como estaba. Con Trámites apagado,
  la verificación pública de lo ya emitido sigue funcionando.
- **Configuración → Grupos de permisos**: lo que puede hacer en cada módulo todo un grupo. Vienen tres para empezar,
  **Secretarias**, **Mantenimiento**, **Docentes** (solo reportar fallas y pedir limpieza), y **Control Escolar** y **Secretaría Académica** (solo la carrera y el estado de los alumnos); se cambian o se borran (solo si ya no tienen personas).
- **Configuración → Usuarios → Editar**: en qué grupos está la persona, y qué se le da o se le quita a ella sola: cualquier
  permiso o formato que dé su grupo se le puede desmarcar sin cambiar a los demás. Lo quitado gana siempre. Al quitarle un
  formato a quien emite «todos», los que se creen después ya no le llegan solos: se le marcan.
- **Configurar Trámites** (`configura_tramites`): abre Tipos de documento, Vacaciones y Puestos y firmas a quien no es
  administrador, y nada más. Es delicado: ahí se cambia lo que dicen los documentos y quién los firma.
- **Caja** (`registra_pagos`): ve los documentos de todos y registra su pago, sin poder emitir ni cancelar. Los de
  empleados siguen necesitando su propio permiso. Quién registró cada pago queda en la bitácora.
- El panel `/admin/` no depende de los módulos: ahí el administrador siempre ve los datos.

**Agregar un módulo** (programación): su app de Django en `INSTALLED_APPS`; su renglón en `backend/acceso/modulos.py`
(nombre, rutas de la API y permisos); un campo por permiso en `PermisosBase` (el primero `usa_<clave>`, con
`default=False`) y su migración; sus pantallas en `frontend/src/modulos.ts` y `App.tsx`, y su guía en `frontend/src/manual.ts`. El candado de la API, el menú y
las pantallas de Módulos, Grupos y Usuarios lo toman de ahí. Llega apagado.

### Panel `/admin/`

Tiene la identidad del sistema (colores de la FIME y botón «← Volver al sistema»). Usuarios se lista con
su **rol** (Administrador / Personal) y un filtro por rol; los «Grupos» de Django no se usan y están
ocultos. Los documentos se pueden filtrar por fecha, tipo, estado de pago y quien los emitió; los
tipos de documento agrupan sus opciones en «Documento», «Texto de la hoja», «Folio y firma» y «Reglas».
La plantilla propia está en `backend/templates/admin/base_site.html`.

### Administración (en el sistema)

El administrador ve en el menú, además, **Personas** y **Configuración**. Todo se actualiza solo
(cada 30–60 s y al volver a la pestaña) y los cambios sencillos se guardan **al instante**, sin recargar.

- **Reportes**: documentos emitidos por periodo (atajos «Este mes», «Mes anterior», «Este año», «Todo», o
  fechas a mano; incluyen el primer y el último día) y, opcionalmente, de un solo tipo. Gráfica por día
  (por mes si el periodo es largo), reparto del pago de los vigentes (los «No pagado» resaltados para
  cobrarlos) y barras por tipo, por quien emitió y por carrera. **Nunca hay montos.** «Descargar Excel» baja
  un `.xlsx` con la hoja «Resumen» y la hoja «Documentos» (una fila por documento); lo que alguien escribió
  (observaciones, recibo…) se guarda como texto, nunca como fórmula.
- **Usuarios**: búsqueda en vivo y filtros (administradores, personal, inactivos). El personal nace
  sin nada: se le agrega a un grupo o se le marca lo suyo (qué documentos emite, cancelar, ver los documentos de
  todos o solo los suyos, ver reportes, atender mantenimiento). El pago lo registra quien emitió el documento, el administrador o quien
  tenga el permiso de caja.
  Una cuenta creada en `/admin/` tampoco puede nada hasta que se le dé. El **interruptor**
  activa o desactiva la cuenta al instante; «Editar» abre un panel lateral (nombre, correo, rol y contraseña
  nueva opcional). Nadie se borra: sus documentos quedan a su nombre. Uno no puede quitarse su propio rol ni
  desactivarse. Las contraseñas pasan por las mismas reglas que en `/admin/` (mínimo 10, no comunes…).
- **Alumnos**: el **padrón de estudiantes** (la lista de alumnos activos que exporta el sistema escolar,
  `.xls` o `.xlsx`). Ver «Padrón de estudiantes» más abajo.
- **Empleados**: «Descargar machote» baja un Excel con Expediente, Nombre, Fecha de ingreso, Fecha de inicio
  de relación laboral y Puesto; lleno, se sube ahí mismo. Agrega y actualiza por expediente; no borra, una
  celda vacía no borra lo que había y, si una fila está mal, no se carga ninguna. Para corregir o borrar
  uno: panel avanzado.
  La **Constancia Laboral** se emite en «Nuevo documento» con el expediente. Salen solo los datos que haya
  (puesto, fechas, antigüedad calculada desde el inicio de la relación laboral) y los que se escriban
  (dirigida a, contratación, horario, sueldo). Nace **sin recuadro de validación** (se firma a mano; se
  puede encender en Tipos de documento) y solo la emite y ve quien tenga «documentos de empleados».
  El **Oficio de Comisión** funciona igual: comisión, lugar y fechas (pueden ser futuras); hora,
  apoyos y copias («c.c.p.», debajo de la firma) son opcionales.
- **Carreras y planes**: alta de carreras y planes; interruptores para activar o apagar una carrera o un
  plan (ya no se ofrece al emitir, salvo en los tipos para egresados o bajas); duración del plan. La clave de
  un plan no cambia; renombrar una carrera actualiza a los alumnos ya registrados.
- **Tipos de documento**: interruptores de «Disponible para emitir», «Lleva control de pago», «Acepta
  egresados», «Para quien causó baja» y «Solo si no debe nada» (no deja quitar el pago si hay documentos de ese tipo sin pagar); «Configurar» abre el nombre,
  el prefijo del folio, quién firma y el formato de la hoja. **«Texto y campos»** abre el editor del
  documento:
  - **Texto de la hoja** con las variables como botones (tocar una la escribe donde está el cursor),
    Negrita/Cursiva, una guía de la sintaxis y **vista previa en vivo** (con datos de ejemplo) más «Ver PDF de
    ejemplo», que dibuja el PDF real sin crear ningún documento ni gastar folio. Si el texto tiene un
    problema (variable que no existe, llave sin cerrar, `[si:…]` mal cerrado, caracteres que el PDF no dibuja,
    no cabe en una hoja…) se listan todos y no deja guardar: lo que se guarda siempre se puede imprimir.
  - **Campos que se capturan al emitir**: agregar, editar, reordenar (↑/↓) y quitar. La clave de un campo no
    cambia, y mientras haya documentos emitidos de ese tipo tampoco su tipo de dato ni se puede quitar el
    campo; tampoco se quita un campo que el texto todavía usa.
  - **Nuevo documento**: en blanco o copiando otro (texto, campos y reglas). Nace **apagado**: las
    secretarias no lo ven hasta que se enciende «Disponible para emitir». Los documentos de fábrica
    conservan su nombre (el arranque los busca por él); los propios sí se pueden renombrar.
  - Los cambios solo aplican a los documentos que se emitan después: el PDF ya emitido no se toca.
- **Vacaciones**: alta y **validación** de los periodos vacacionales; los documentos solo muestran los
  validados.
- **Puestos y firmas**: puesto y nombre de quienes firman; se pueden agregar puestos.
- **Bitácora**: quién entró, quién se equivocó de contraseña o de código, y qué cambió cada quien (emitir,
  registrar un pago, cancelar, usuarios, configuración, `/admin/` y bajar el Excel), con fecha e IP; y, aparte, quién vio los
  datos de alguien. No se edita ni
  se borra desde el sistema, y las contraseñas nunca se guardan ahí.

De fábrica viene también la **Constancia de Pago**, **apagada**: revisa su texto en Tipos de documento y enciéndela
cuando la quieras usar.

El enlace **Panel avanzado** lleva a `/admin/` para la edición completa de los datos del sistema.

### Mantenimiento

Quien entra al módulo **reporta una falla** (qué, dónde, tipo y si es urgente) o **pide limpieza** (qué, dónde y, si importa, para
cuándo), y sigue lo suyo. Los docentes entran con el grupo «Docentes», que no les da nada más. En la lista se puede ver solo la limpieza o
solo las fallas. Quien tenga el permiso
«atender mantenimiento» (o el administrador) las ve todas y las mueve: nueva → en proceso → terminada o descartada, con
responsable y nota; para cerrarla hay que escribir qué se hizo. Cada movimiento queda en su historial. En la lista
sale primero lo urgente y lo más antiguo.

En **Equipo y talleres** se ve qué equipo sirve y cuál falta reparar en cada taller y laboratorio, y las materias que lo usan. No
es el inventario oficial: qué hay y quién es el responsable lo lleva Activo Fijo, y de ahí sale su número.
Todos los del módulo lo consultan y reportan una falla desde el equipo; quien atiende lo agrega, lo corrige y lo da de baja
con su motivo (no se borra). **Está por reparar mientras tenga una falla abierta**: no se anota aparte. En cada avance se
puede poner cuánto costó, y arriba sale, por taller, cuánto equipo hay, cuánto falta reparar y lo gastado. Los costos solo los
ve quien atiende.

**Rutinas (TPM)**: lo que se limpia y se revisa cada tanto, antes de que falle. Quien atiende la programa (qué se hace, dónde o en qué
equipo, los puntos que se revisan, cada cuánto y quién la hace), en blanco o a partir de cinco propuestas: aula, taller (5S), máquina,
clima y extintores. A quien le toca le sale en su Inicio y marca cada punto, bien o mal; **lo que está mal queda reportado como falla**
y no se repite mientras no se arregle. La siguiente se cuenta desde el día en que se hizo y, si cae en fin de semana, pasa al lunes.
Quien no atiende solo ve las suyas. Por lugar sale cuántas van atrasadas y qué tanto se hicieron a tiempo en 30 días. Una rutina no se
borra: se pausa. Las de un equipo de baja dejan de tocar.

**Insumos**, como las existencias de Dolibarr (solo quien atiende). Un insumo es un producto del catálogo de Compras con su unidad, su
almacén, el límite para avisar y cuánto debe haber. **Lo que hay es la suma de sus movimientos**, por almacén: entró, salió (con para qué
o quién se lo llevó), se cambió de almacén o se contó. No se borran: se corrigen contando. No sale más de lo que hay. Lo que se confirma en
Compras entra solo, y si esa entrega se deshace, sale; si se compró en otra unidad (por caja), no se suma y queda anotado para hacerlo a
mano. Al llegar al límite, contando lo que ya se pidió y viene en camino, avisa en Inicio y propone cuánto pedir; con «Pedir lo que falta»
sale la solicitud de compra ya llena. «Hacer inventario» es el conteo de todo un almacén.

### Pagos

Llega apagado: se enciende en Módulos. El banco no avisa nada, así que **siempre valida una persona**:

1. El administrador, o quien tenga el permiso `pone_precios`, captura en **Conceptos y precios** lo que se cobra.
2. Con la matrícula y el concepto se hace la **ficha de pago** y se imprime. Lleva un número de 15 dígitos que
   nunca se repite; es solo de la facultad, porque Banorte no lo captura. Vence a las 72 horas (la de la cuota interna, al acabarse su plazo; las inscripciones, a los 5 días
   hábiles; no se descuentan los festivos).
3. El alumno paga y avisa desde su celular, **sin cuenta**: escanea el código QR de su ficha o entra a `/avisar` y escribe el
   código de 12 letras y números que viene junto. Dice qué día pagó y, si fue por SPEI, escribe su clave de rastreo; si no, sube
   la foto de su ticket con el folio. El ticket lleva atrás su nombre y matrícula, o su firma por enfrente. Ahí mismo ve si su pago ya
   quedó. Con ese código no se ve su nombre ni sus fotos, y nada se da por pagado. También puede ir a la ventanilla de su
   secretaria, que anota el aviso (con la clave, si la trae) o sube las fotos (hasta 4 por ficha; solo las ve quien entra a
   Pagos). La ficha queda **por validar**, aunque venza mientras tanto.
4. Quien tenga el permiso de caja (`confirma_pagos`) **valida** que se pagó: escribe el folio del ticket o la clave de rastreo, la fecha y el
   monto. El folio y la fecha que dio el alumno ya vienen puestos, para compararlos. Si pagó tarde u otra
   cantidad, hay que decir por qué se acepta.
   Cuando son muchos, en «Por validar» está **«Validar varios»**: 25 por página, primero quien avisó antes, cada uno con su
   ticket a la vista. Se marcan los que cuadran y se validan juntos; si alguno no se puede (pagó tarde, o ese depósito ya se usó),
   se queda en la lista con su motivo y no detiene a los demás. No hay «marcar todos»: cada uno lo compara una persona.
   Si el aviso no se puede validar, lo **rechaza** con un motivo de la lista o escrito a mano: el alumno lo lee en la misma
   página y puede avisar otra vez. Sus fotos nuevas reemplazan a las rechazadas.
5. **La constancia se entrega sola.** La secretaria la hace en Trámites como «No pagado» y ahí mismo usa «Hacer su ficha de
   pago», que ya trae al alumno y el documento (o, si la ficha ya existía, elige en ella «Entregar…»). Mientras tenga ficha
   vigente, quien usa Pagos no marca el pago en Trámites: lo valida en la ficha. Al validar el pago, el documento queda
   «Pagado» con el número de ficha como recibo, y el alumno lo descarga en la misma página donde avisó. Si se anula la
   validación, vuelve a «No pagado»; lo que ya se descargó se invalida cancelándolo en Trámites.

6. **El recibo oficial** se hace en el sistema de la Universidad. Quien valida pagos guarda en la ficha su número y su PDF
   (el PDF puede llegar después), como evidencia para las auditorías. Un mismo número no sirve para dos pagos. La lista
   **«Sin recibo»** dice a qué pagos les falta, y quien pagó descarga el PDF con el código de su ficha. Si se anula la
   validación, el recibo queda en el registro de la ficha y hay que cancelarlo también en el sistema de la Universidad.

**Qué se cobra y a quién.** Los servicios se cargan en **Conceptos y precios**: nombre, precio y a quién se le
cobra (alumnos, exalumnos, externos). Uno nuevo nace solo para alumnos: así una constancia nunca se le cobra a alguien de
fuera. Si el precio cambia según quién paga, se agrega uno para cada quien. La ficha se arma como un pedido: uno o varios
servicios, cada uno con su cantidad, y el sistema suma el total.

**Quién paga.** Cada ficha dice si es de un **alumno**, un **exalumno** o un **externo**, y con eso se filtra la lista y se
separa el corte. El alumno va con su matrícula; si el padrón dice que ya egresó o está de baja, sale como exalumno. Un exalumno que no está
en el sistema y un externo (persona o empresa) van con su nombre: la primera vez se registra y después sale en la lista para
no repetirlo. Lo demás es igual para todos (avisar, validar, conciliar, recibo e historial). Quien va por su nombre puede
tener varias fichas por pagar del mismo servicio. Un nombre mal escrito se corrige en `/admin/`.

**Validar por enlace.** Cada ficha tiene su enlace (el mismo del código QR). En su panel, «Mandarle su enlace» lo envía por
WhatsApp, lo pone en un correo o lo copia; el celular no se guarda. Quien paga, sea alumno, exalumno o externo, lo abre sin
cuenta: primero **valida lo que otra persona le cargó** («Sí, está bien» o «Algo está mal» y por qué), luego baja su ficha,
paga y avisa. Lo que dice que está mal sale en «Por aclarar». Esa respuesta no da nada por pagado, ni impide pagar en
ventanilla.

**Adeudos** (`/adeudos`) es lo que debe cada alumno de cada ciclo: cuota interna, extraordinario, examen especial (la quinta
oportunidad), reingreso, baja. Una ficha vence; lo que se debe, no. Se cobra por **ciclo** (enero – junio 2027) y no por el semestre en que va cada quien:
a quien repite o lleva más semestres que su plan también le toca, una vez por ciclo.

1. En **Conceptos y precios** el administrador o el secretario administrativo (permiso `pone_precios`) pone cuánto cuesta
   cada uno, y lo cambia cuando haga falta. Ahí se proponen los que faltan (cuota interna, extraordinario, examen
   especial, reingreso y baja) y solo escribe el precio; para otro, se marca «Se carga en la cuenta del alumno». Eso ya no se
   cobra con una ficha suelta, para no cobrarlo dos veces. Ahí mismo se dice si **se puede pagar en parcialidades**; la cuota
   interna, nunca: siempre se paga completa.
2. Se carga de cuatro maneras: con «Cobrar a varios», a **todos los activos** o a **los de una lista** (se pegan las matrículas de
   quienes presentaron el examen especial de una materia, con o sin nombres; antes de guardar dice a quiénes y cuánto suma), a **uno** desde su cuenta, o en **Excel**, con su machote (para lo que deben de antes). Lo que ya se cargó, se pagó o se
   canceló no se repite, aunque se suba el mismo archivo otra vez; si un renglón está mal, no se carga ninguno.
   Si se equivocaron de lista o de precio, **«Deshacer algo que se cargó mal»** lo quita a todos de una vez, durante una semana: cada quien
   lo suyo, y el administrador lo de todos. Se conserva, pero ya no cuenta, y se puede volver a cargar bien. A quien ya tiene su ficha
   no se le quita, porque puede ir a pagarla.
3. Se copia el precio del día: si la cuota sube, lo que ya se debía vale igual. Al cargarlo a uno o en Excel se puede poner otro monto.
4. La secretaria le hace la **ficha** con lo que va a pagar hoy, o se la hace el alumno en su página. Desde ahí es una ficha como
   todas; al validarse el pago, lo que cobra queda pagado solo, y si el pago se anula, lo vuelve a deber.
   Si acepta **parcialidades**, al hacer la ficha se escribe cuánto se paga hoy. Como en Dolibarr, cada pago se registra aparte (su
   ficha, su recibo y su conciliación) y se descuenta hasta cubrir lo que debe; en la cuenta se ve cuánto lleva pagado, qué días y
   cuánto le falta. Va una ficha a la vez. Si depositó otra cantidad, se le descuenta lo que de verdad pagó.
   El **estado de cuenta** de cada quien, en PDF, dice lo que debe y lo que ha pagado: se abre desde su cuenta, y el alumno desde su
   página. Es informativo y sale con lo de ese día; para algo oficial está la constancia de no adeudo.
   A quien pagó **por el camino de siempre**, sin ficha ni aviso, caja lo anota en Pagos → «Los que ya pagaron sin avisar aquí»: el
   machote ya trae a todos los que deben, y a quien pagó se le pone la fecha del depósito y su folio. Al subirlo se le hace su ficha (o
   se usa la que ya tenía) y queda validada; si un mismo depósito pagó varias cosas, van en una sola. Subirlo otra vez no repite nada.
5. Lo que no debía se le **quita** (ya no es alumno, pidió su baja o se cargó por error). Lo que sí debe pero se le perdona se
   **condona**, y eso solo lo hace el administrador. Nada se borra: queda quién fue y por qué. Lo pagado o en revisión no se toca.

La **cuota interna** es el concepto marcado «Todos la pagan cada ciclo»:

- **Se carga sola** a todos los activos al empezar enero y agosto. El contenedor corre `python manage.py cobrar_ciclo` cada hora (no
  hace falta `cron`), así que también le llega a quien se agrega al padrón en los primeros tres meses; repetirlo no cobra dos veces.
- **Tienen unos días para pagarla**, desde que se le carga a cada quien. Los pone el secretario administrativo en Adeudos (permiso
  `pone_plazo`) y puede cambiarlos cuando quiera: vale también para la ya cargada. Mientras nadie los ponga, la del ciclo en curso no
  estorba; la de ciclos pasados, siempre. El alumno ve en su página hasta qué día puede pagarla, y su ficha sirve todo ese plazo.
  Si se dan más días, también dura más la ficha que ya tiene, aunque hubiera vencido.
- **Las fichas de toda una carrera**, para no hacerlas de una en una: «Imprimir las fichas de una carrera» da un PDF con la de cada
  alumno que falta de pagar, por semestre y ocho por hoja, con la cuenta, su último día y el código para avisar. Sale cuando ya hay
  plazo. A nadie se le hace otra: quien ya tiene la suya no sale, a menos que se pida, y entonces es la misma.
- **Pasado el plazo no se les da otro servicio** hasta que caja valide el pago, igual que con una constancia: ni un documento en Trámites, ni una ficha suelta, ni pedir en su página. Pagar lo
  que deben sí pueden, y también lo que ya se les había hecho. Con el módulo de Pagos apagado no estorba.
- Si al actualizar el padrón alguien deja de estar activo, Adeudos avisa y con un botón se les quita la cuota del ciclo que ya no
  van a cursar; la de los que sí cursaron la siguen debiendo.
- **Bajas y reingresos:** el sistema anota qué día cambió de estado cada alumno (al subir el padrón, al clasificarlo o a mano). A quien
  causó baja o reingresó en el último medio año y no se le ha cobrado, Adeudos lo avisa a quien carga: «Cobrar la baja» abre «Cobrar a
  varios» con esos alumnos y su precio ya puestos, para revisarlos antes, y «No les toca» quita el aviso. El concepto se reconoce por su
  nombre (que diga «baja» o «reingreso»). No se cobra solo, porque salir del padrón no siempre es un trámite de baja.
- **Histórico:** la cuenta de cada alumno dice qué día pagó cada ciclo, y «Descargar qué ciclos ha pagado cada quien» da un Excel con
  un renglón por alumno y una columna por ciclo (pagada, debe, condonada o por qué se le quitó).

Cada alumno **debe**, va **al corriente** o está **sin revisar**: mientras no se diga que ya se cargó lo que debía de ciclos
anteriores, el sistema no afirma que no debe nada. Al terminar de cargar a los que deben, «Ya cargué a todos los que deben» pone
al corriente a los demás. Todo el que usa Pagos ve quién debe y hace fichas; cargar, quitar y poner al corriente es de
`carga_adeudos`.

El **historial de cada alumno** se abre desde su ficha («Ver todo lo que ha pagado») o en Alumnos («Pagos»): fecha, qué pagó,
monto, folio o clave, si ya está en el banco, y los totales. Se arma solo con cada pago validado; lo anulado no cuenta. Lo que se marcó «Pagado» a mano
en Trámites sale aparte, sin monto, y cada quien ve ahí los mismos documentos que en Trámites.

**Validar y conciliar son dos cosas**, y nunca se suman juntas:

- **Validado:** una persona revisó que se pagó, con el ticket o el comprobante. Con eso se libera la constancia.
- **Conciliado:** su depósito ya aparece en la cuenta del banco.

**Lo pagado que falta entregar** (`estado=por_entregar`): las fichas pagadas de conceptos con `se_entrega` que tienen menos documentos
que piezas; primero la que se validó antes. Cuenta el documento de la ficha y los del mismo alumno con su número de ficha como `recibo`,
sin contar los cancelados. Al hacer un documento con ese número, o al registrárselo después, queda ligado a la ficha
(`enlazar_con_su_ficha`) y el alumno lo descarga con su código; si se había pedido en línea, su solicitud apunta al nuevo. Con el código
solo se descarga uno: si la ficha lleva dos, el otro se le da en ventanilla. Lo que no sale de Trámites se cierra a mano (`entregada`).

La **conciliación** (`/conciliacion`) es de contabilidad (`concilia_pagos`), un permiso aparte del de caja: quien recibe el dinero no
es quien lo coteja con el banco. Lo ya conciliado, caja no lo puede anular: antes lo deshace quien concilia. Se bajan del banco los movimientos en Excel (`.csv`, `.xlsx`,
`.xls`) o texto y se suben ahí; el PDF no sirve. Busca las columnas por su título: una que empiece con «Fecha» y una de
depósitos, abonos o créditos; si trae una de cargos o retiros, también guarda lo que salió. El saldo no se guarda, y el mismo
periodo se puede subir muchas veces sin repetir nada. De cada ingreso **propone** de quién es, por el folio o la clave que dio el alumno, su número de
ficha, su matrícula, su nombre o, si no hay otro igual, el día y el monto; si le queda a varios, no escoge. La persona lo
concilia con un clic; si la ficha no estaba validada, también queda validada. Si el ingreso no tiene ficha, escribe qué fue.
Lo ya validado se concilia solo cuando coinciden día, monto y folio. Lo que sigue solo validado sale en una lista aparte, y una
conciliación equivocada se puede deshacer: la ficha sigue validada. También es posible **conciliar manualmente** sin subir archivo
del banco: registrando un depósito o salida manual (etiquetados como «Manual» y eliminables mientras no estén conciliados) o usando
«Conciliar manual» en «Solo validados», «Pagos que no han salido» y «Gastos y comisiones». Cada pago guarda como evidencia el
renglón del banco, el origen (archivo o registro manual), quién lo registró y quién lo concilió.

Un depósito que ya se buscó y no aparece se **aparta** (`Deposito.apartado`): «sin identificar» se ve siempre, sea de la fecha que sea,
y se sigue comparando con las fichas y avisos que lleguen; «por devolver» dice a quién y por qué, no se le acredita a nadie, y se cierra
con la salida del banco del mismo monto con la que se regresó (`Salida.devuelve`), lo único que sale sin factura. Si el depósito trae la
matrícula de un alumno sin ficha por ese monto, dice quién es. Lo devuelto no cuenta como ingreso.

**Lo que salió** se ve ahí mismo, con el módulo de Compras encendido. De la cuenta no sale efectivo: solo pagos, y cada uno lleva
su factura. Por eso una salida solo se concilia con un pago registrado en la factura de una orden, del mismo monto; si no lo hay,
dice «Falta su factura» y se queda por conciliar. El pago se propone por su clave o número, por el nombre del proveedor o, si no hay
otro igual, por el monto; si coinciden el día, el monto y la clave, se concilia solo. Si con una transferencia se pagaron varias
facturas del mismo proveedor, cada una lleva su pago con la misma clave y se concilian juntos. Aparte salen los pagos registrados que
no han salido del banco. Un pago ya conciliado no se anula: antes se deshace.

El **corte de caja** (`/corte`) es de quien valida y de quien concilia: cuánto se cobró en un periodo, por concepto, por quién pagó, y por mes con sus días,
con lo conciliado en una columna y lo solo validado en otra. Va por la fecha del depósito, para compararlo con el estado de
cuenta, y no cuenta lo anulado ni lo marcado a mano en Trámites.

**Entradas y salidas** (`/entradas-y-salidas`) es del secretario administrativo, con su permiso (`ve_cuentas`), y solo se consulta: las
compras que esperan su autorización, cuánto entró al banco y de qué, cuánto salió y a quién, y lo que no cuadra, de cualquier fecha:
depósitos y salidas por conciliar, pagos que ya debían verse en el banco, y los que siguen sin recibo, factura, vigencia o complemento. Un
pago «ya debía verse» si es de un día anterior al último que se subió, porque ese puede venir a medias. No dice qué alumno pagó.

Una ficha no se paga dos veces y un depósito no paga dos fichas. Una validación equivocada se **anula** con su motivo: no se
borra, y el depósito queda libre para la ficha correcta. Quien solo hace fichas no puede validarlas. Para que la ficha se
imprima debe estar la cuenta donde pagan los alumnos: el administrador la pone en Pagos, «Cuenta de banco»
(`/administracion/cuenta-de-banco`). Para guardarla escribe el código de su app, porque con una sesión abierta alguien podría
cambiar la CLABE y quedarse con los pagos; y en la bitácora queda quién la cambió, la nueva y la anterior. Mientras nadie la ponga
ahí vale la de `.env` (`CUENTA_BENEFICIARIO`, `CUENTA_NUMERO`, `CUENTA_CLABE`).

### Solicitudes en línea (la página de los alumnos)

En `/alumnos` cada alumno entra con su propia cuenta y pide sus documentos. Es una entrada aparte de la del personal: su
sesión no abre ninguna pantalla interna, ni la del personal abre la suya.

1. En **Trámites → Tipos de documento** se enciende «Se pide en línea» en cada documento que se pueda pedir así. Ninguno lo
   trae encendido.
2. **Su cuenta.** La primera vez, o si olvidó su contraseña, la crea con un código de 8 números que dura 30 minutos y sirve
   una vez. Se lo da una persona en ventanilla, viendo su credencial (**Solicitudes → Dar su código a un alumno**), o le
   llega al correo que tiene en el padrón, si el servidor manda correos (`EMAIL_HOST`). Para no hacer filas al empezar el
   ciclo, **Solicitudes → Hojas de códigos** saca los de toda una carrera: un papelito para recortar por cada alumno activo que
   no ha creado su contraseña, por semestre, que sirve 15 días. Los códigos no se guardan: si se sacan otra vez, los papelitos de
   antes dejan de servir (el sistema lo avisa). Quien tenga el papelito entra a esa cuenta: se entregan en mano, y si se guardó el
   archivo, se borra después de imprimir.
   **La cuenta se conserva** aunque egrese o cause baja: entra con la misma contraseña y ve lo que ya tenía (sus documentos, sus
   pagos y lo que quedó a deber), pero en adelante se le ofrece y se le cobra como exalumno. De baja solo puede pedir la constancia de estudios parciales.
3. **Pide.** Solo se le ofrecen los documentos que le corresponden según el padrón, y solo se le pregunta lo que el sistema
   no sabe. No puede pedir dos veces el mismo mientras no se lo hayan hecho.
4. **La secretaria lo hace**, como siempre: su solicitud abre «Nuevo documento» ya lleno, comprueba lo que escribió el
   alumno, revisa la hoja y la genera. Si no se puede, la rechaza con un motivo que él lee. Cada quien ve solo las de los
   documentos que puede emitir, y para hacerlos también necesita entrar a Trámites.
5. **Paga y descarga.** Su ficha sale en su página: valida que esté bien, paga y avisa como siempre. Al validarse el pago, lo
   descarga ahí mismo. También ve los demás pagos que la Facultad le haya cargado.
6. **Lo que debe** (cuotas, exámenes…) sale hasta arriba: elige qué va a pagar y se hace su ficha. Si ya se revisó y no debe nada,
   se lo dice. Ahí mismo abre su **estado de cuenta** en PDF.

**Para una beca** no se pide ni se paga aquí: su página, su ficha y el enlace de su pago le dicen que acuda con su secretaria
para solicitarla como tal y lleve la convocatoria. Ella la registra como «Beca» en Trámites; si el documento ya tenía ficha,
primero lo quita de ahí.

**Qué ve cada perfil** lo elige el administrador, y todo nace apagado:

| Quién | Qué ve | Dónde se elige |
|---|---|---|
| Alumno | Los documentos que puede pedir | Trámites → Tipos de documento: «Se pide en línea» |
| Egresado, con su cuenta | Los documentos de egresados | Lo mismo, en los que tienen «Acepta egresados» |
| Quien causó baja, con su cuenta | La de estudios parciales | Lo mismo, en los que tienen «Para quien causó baja» |
| Alumno, exalumno o externo | Los servicios que se le cobran, con su precio | Pagos → Conceptos y precios: a quién se le cobra y «Se ve en la página de alumnos y externos» |

Los externos y los exalumnos sin cuenta ven sus servicios en `/servicios`; los documentos, como una constancia, nunca salen ahí.

**Su propia dirección** (opcional): con `DOMINIO_ALUMNOS` en `.env`, alumnos y externos entran en otro subdominio del mismo
servidor. Ahí solo se abren `/alumnos`, `/servicios`, `/avisar`, `/privacidad` y `/verificar`: ni la entrada del personal ni `/admin/` existen.
Los enlaces y los QR de las fichas salen con esa dirección, y los que ya se habían entregado con la otra mandan a ella.

Si se cancela el documento que se le hizo, su solicitud vuelve a la lista. Su sesión dura una hora y termina también al cambiar
su contraseña. Para quitarle la cuenta a alguien: `/admin/`, Cuentas.

### Productos y compras

Llega apagado: se enciende en Módulos. Sirve para lo que se compra y para tener en una sola lista lo que se vende.

| Quién | Permiso | Qué hace |
|---|---|---|
| Las áreas | `usa_compras` | Piden lo que necesitan, ven en qué va lo suyo y confirman que llegó. No ven costos ni lo de otros |
| Quien compra | `maneja_compras` | Hace las órdenes, las manda al proveedor, guarda su factura y registra el pago; recibe lo que nadie pidió con solicitud |
| Quien autoriza | `autoriza_compras` | Autoriza lo que hicieron otros; ve las facturas y los pagos, pero no paga. Lo que uno mismo pidió, hizo o cambió lo autoriza otra persona, o el administrador |

1. **El área lo pide** (`/requisiciones`): para qué lo necesita, qué y cuánto. Queda con su folio (`SC-0001`) y ahí mismo se ve en qué va
   cada cosa. Si no se va a comprar, o ya no hace falta, se cierra con su motivo.
2. **Se hace la orden**, desde la solicitud y sin volver a capturar, o directo: el proveedor, qué se pide, cuánto y su costo sin IVA. El
   proveedor o el producto que se escribe por primera vez se registra solo; después se elige de la lista. Cada renglón lleva dos **números de parte**, opcionales: el nuestro, que
   queda en el catálogo y no se repite, y el del proveedor. Al volver a comprarle lo mismo salen los dos, con el último costo.
3. **Otra persona, con permiso, la autoriza.** Mientras tanto se puede cambiar; autorizada, ya no. Esa única autorización vale para
   pedirla y para pagarla, hasta el total de la orden.
4. **Se le pide al proveedor:** sale su hoja en PDF, con su folio (`OC-0001`), y se marca como pedida: qué día, cómo (correo, WhatsApp,
   teléfono, en persona o en su página) y el número de pedido que le puso él, aunque lo dé después.
5. **Se confirma la recepción**, producto por producto: lo que salió de una solicitud lo confirma quien lo pidió (o quien autoriza, si
   no está), y lo demás, quien compra. Se anota cuánto llegó, qué día, con qué remisión o factura, y si algo venía mal. Si llega
   en partes, la orden sigue abierta hasta que llegue lo demás, o hasta que se marque que ya no va a llegar y por qué. Queda
   quién recibió cada entrega. Si fue un servicio, se le pueden poner hasta 5 fotos como evidencia de que se hizo: cómo quedó y,
   solo si lo había, el antes. Las ve en la orden quien paga y quien autoriza. Si se anotó mal, quien autoriza quita la última, con sus fotos.
6. **Se guarda la factura del proveedor**, con su XML y su PDF (hasta 7 MB). El folio, la fecha y el total salen del XML: no se
   capturan. La misma factura (su folio fiscal) no entra dos veces, ni en otra orden. Tiene que ser del proveedor de la orden: con la
   primera se guarda su RFC, y la de otro RFC no entra. Tampoco una nota de crédito ni una en otra moneda.
   El XML también dice cómo se paga: **de contado (PUE)** o **después o en parcialidades (PPD)**. Si pasa de lo autorizado por más de un peso, la guarda quien autoriza.
   La orden enseña juntos lo autorizado, lo que vale lo que llegó, lo facturado y lo pagado.
   **Cada factura lleva su comprobante de vigencia:** «Verificar en el SAT» abre la página del SAT con los datos de la factura ya
   puestos; una persona copia el código que pide, guarda el resultado como PDF y lo sube ahí. Mientras falta, la orden sale en «Sin
   vigencia». No detiene el pago, pero conviene sacarlo antes. Se puede volver a verificar: queda el último.
7. **Se registra el pago**, completo o en partes: día, cuánto, cómo (transferencia, cheque o tarjeta; de la cuenta no sale
   efectivo), su clave de rastreo o número y su comprobante. Nunca más de lo que falta de esa factura, ni el mismo pago dos veces.
   Si se paga más de lo que ha llegado, como un anticipo, hay que decir por qué. Una factura o un pago equivocado se **anula** con su motivo: no se borra.
   **Si se paga antes de que manden la factura**, con «Pagar antes de la factura» se anota igual, hasta lo autorizado, y la orden sale en
   «Sin factura» hasta que llegue. Al guardarla se liga sola con lo pagado (primero, lo del mismo monto); si se pagó más de lo que dice, lo demás
   espera otra factura. Si se anula una factura ya pagada, porque el proveedor la cambió, su pago también espera la otra.
8. **Si la factura es PPD, se guarda el complemento de cada pago**, que manda el proveedor cuando lo recibe, con su XML y su PDF. El
   sistema lo liga solo, por el folio fiscal de la factura y el monto; si es de varias facturas, las liga todas. Mientras no llega, la
   orden sale en «Sin complemento». Las de contado no lo piden.
9. **Si ya no se va a comprar**, la orden se cancela con su motivo, siempre que no haya llegado nada ni tenga factura; lo ya autorizado solo lo cancela
   quien autoriza. Lo que venía de una solicitud vuelve a quedar por atender.

En **Productos y servicios** (solo el administrador) está todo el catálogo: cada cosa dice si se vende, si se compra o las dos, y a
quién se le ha comprado, con qué número de parte y a cuánto. Lo que
se vende es lo mismo que en Conceptos y precios, y es lo único que sale en las fichas de pago. En **Proveedores** van su RFC, teléfono
y correo; si alguien ya era cliente, es el mismo registro. Con una orden ya autorizada, sus datos los cambia quien autoriza, porque salen
en la hoja.

### Materias y horarios, y Docentes

Son **dos módulos**, que llegan apagados y se encienden por separado en Módulos, con las mismas tablas (`backend/horarios/`):

- **Materias y horarios** (`/api/horarios/`): con entrar (`usa_horarios`) se ve todo; cambiarlo pide `arma_horarios`.
- **Docentes** (`/api/docentes/`, en `urls_docentes.py`): con entrar (`usa_docentes`), cada docente ve **lo suyo**. Ver lo de todos pide
  `ve_docentes`; anotar qué dan, pedir planeaciones y armar academias, `coordina_docentes`; y la asistencia, `lleva_asistencia`. Son los
  puntos 3, 8 (Mi horario) y 10 a 12. Cada docente ve su horario aunque Materias esté apagado.

1. **Materias**: se elige un plan y se cargan desde Excel o a mano, con su clave, sus horas a la semana (HT de teoría, HP de
   práctica) y su semestre. Sirve el «Formato de plan de estudios» de la Facultad o el machote. La que ya está se actualiza por
   su clave; si un renglón está mal no se carga ninguno, y no deja subir el de otro plan. Las optativas se marcan a mano o
   escribiendo «Optativa» en la columna Observaciones.
2. **Grupos**: se elige la carrera y se escribe qué grupos hay en cada semestre («A, B»). Se abren todos de una vez, con sus
   materias, y donde hay optativas pregunta cuáles llevan. Después se elige quién da cada una y se guarda solo; también se le
   pueden cambiar las materias a un grupo.
3. **Docentes**: qué da cada quien en el semestre y cuántas horas suma. En cada uno se anota qué materias da, de cuántas horas
   seguidas quiere cada una, lo más que da a la semana y a qué horas no puede o prefiere (se vale turno partido). Los docentes son los de Personas →
   Empleados.
4. **Equivalentes**: la misma materia en los planes de varias carreras (`backend/horarios/equivalentes.py`). Propone las que se
   llaman igual en otro plan en curso («FISICA 2» y «Física II»), y una persona dice cuáles son la misma; lo que dijo que no, no se
   vuelve a preguntar. Las que no se llaman igual se juntan a mano. Las juntas comparten `Materia.equivalencia`, una de cada plan.
   Al abrir un grupo, cada materia dice qué otros grupos la llevan ese semestre, con quién y si se empalma con lo demás del grupo.
5. **Salones**: aulas, laboratorios y salas de cómputo. El que ya tuvo clases no se borra: se marca que ya no se usa.
6. **Horario** (`backend/horarios/horario.py`): se elige un grupo, una materia y un salón, y se tocan las horas; cada una se guarda
   sola. Donde no cabe dice por qué. No deja que coincidan el grupo, el docente ni el salón, ni poner más horas de las que lleva la
   materia; tampoco dar una materia a quien ya está ocupado a esa hora. Dos grupos sí pueden tomar juntos una clase: la misma materia o
   una equivalente, a la misma hora, en el mismo salón y con el mismo docente (a él se le cuentan una vez). El de un docente y el de un
   salón salen de ahí. Cada clase es de 50 minutos; van seguidas desde las 7:00 (`MINUTOS`, `ENTRADA` y `tramo` en `models.py`).
7. **Armar el horario** (`backend/horarios/armar.py`): el sistema pone turno, día, hora y salón a las materias de todos los grupos del semestre
   con CP-SAT, de OR-Tools. No elige docente: es el que se dijo en el grupo o, si nadie, el único que la tiene anotada. Nunca choca nada, y
   nunca pone a un docente a una hora en que no puede. Después, lo que más pesa es que no falte ninguna hora: por eso un grupo puede salirse
   de su turno hasta dos clases (`CERCA`). Al final, lo que se prefiere: las horas del docente, una libre para comer, y que cada materia se
   pueda llevar con otro docente sin empalmarse. Junta solo a grupos de varias carreras en una equivalente, si la da el mismo docente y
   caben. Lo puesto a mano se respeta: lo del sistema va marcado (`Hora.automatica`, `Clase.docente_automatico`) y se puede quitar todo de
   una vez. Al terminar dice qué falta y por qué, qué materias van juntas, quién se sale de su turno y cuánto se usan las aulas. Tarda unos
   dos minutos y usa unos 450 MB de memoria mientras tanto: por eso va en un proceso aparte (`manage.py armar_horario 2027-2`), con menos
   prioridad y dos hilos.
8. **Publicarlo**: cada docente ve el suyo en **Mi horario** y baja su PDF; ahí mismo dice a qué horas puede y qué prefiere. Su cuenta es su
   número de expediente. Para que entren, al grupo «Docentes» se le da `usa_docentes`. También salen las hojas de todos, por docente, grupo
   o salón; antes de publicar dicen «borrador».
9. **Intrasemestrales e intersemestrales** (`backend/horarios/encuestas.py`): las materias con costo que se abren aparte. Quien arma
   los horarios abre la encuesta de un semestre (`Encuesta`: intrasemestral, o intersemestral para verano o invierno, hasta qué día y con
   qué concepto de Pagos se cobra) y al alumno activo le sale en su página, con el precio, para marcar cuáles de su plan llevaría. De
   intrasemestrales salen las que ningún grupo lleva, ni una equivalente; de intersemestrales, todas. Se ve cuántos y quiénes, sumando las
   equivalentes, y se marca cuál es seguro que se abre: también lo ven ellos. Contestar no inscribe ni cobra. A la que ya es seguro que se
   abre, el alumno **se apunta**: se le carga un `Adeudo` (`Respuesta.adeudo`) con ese concepto, que tiene que ser de los que se cargan en
   la cuenta, y lo paga con su ficha como los demás; cómo va su lugar no se guarda, sale de su pago (`Respuesta.situacion`). No se apunta
   quien debe la cuota vencida, y se quita mientras no tenga ficha. Si la materia ya no se abre se cancelan esos adeudos, y no se puede si
   alguien ya pagó o tiene su ficha. Deja de salir al terminar el semestre.

   Al decir que se abre nace su `Grupo` (`Grupo.encuesta`), uno solo para todas las equivalentes, y su docente, salón y horas se ponen en
   Grupos y Horario, como los demás. El de una intrasemestral va en el semestre y choca con todo; el de una intersemestral, en un periodo
   aparte (`2027-1V` es verano de 2027; `2027-2V`, invierno), donde no hay tope de horas a la semana. Ese grupo se quita solo desde la
   encuesta. Alumnos y docentes ven las horas en cuanto una persona las pone; las que puso el sistema, al publicarse
   (`horario.a_la_vista`).
10. **Planeaciones** (`backend/horarios/planeaciones.py`): la carta descriptiva de cada materia y lo que se hará en cada hora de clase, con lo que
   pide el syllabus de PRODEP. Es una por docente, semestre y materia (`Planeacion`), no por grupo, y las equivalentes cuentan como la misma; cada
   hora escrita es una `HoraPlaneada`. Las horas son las de la semana por las semanas de clase, que se dicen al pedirlas (`PlazoDePlaneacion`, con
   su último día; 16 si no se dice otra cosa). Está completa cuando la carta no tiene huecos, la evaluación suma 100 y todas las horas tienen todo.
   Qué falta no se guarda: sale de quién da cada materia, así que si cambia de docente se le pide al nuevo y el otro conserva lo suyo. Lo que
   asignó el sistema no se pide mientras no se publique el horario. Se llena en pantalla o en Excel, y el PDF (`syllabus.py`) lleva el membrete y
   el renglón para su firma. No se suben archivos ni se piden exámenes: así lo decidió la persona, para que no se filtren.
11. **Academias** (`backend/horarios/academias.py`): una por semestre (`Academia.periodo`), porque sus miembros cambian; `traer` copia las del
   semestre anterior con su gente. Las arma quien coordina a los docentes (`coordina_docentes`); convoca, cambia, cancela y pasa lista quien la coordina
   (`Academia.coordina`) o quien coordina a los docentes. Cada docente contesta por sí mismo mientras la reunión no pase; si cambia el día o la hora,
   se borra lo contestado. Al pasar lista nace la `Minuta` de Oficios y minutas, con su folio, y se corrige mientras no la aprueben; si ahí la
   cancelan, se puede hacer otra. Los choques con clases y los días inhábiles solo se avisan. Cada quien ve sus academias; con `ve_docentes`, todas.
   Haber ido cuenta en Evidencias de PTC, con su hoja (`academias.constancia`).
12. **Asistencia de los docentes** (`backend/horarios/asistencia.py`): la lleva quien tiene `lleva_asistencia`. Se cuenta desde que dice los días de
   clase del periodo y la tolerancia (`DiasDeClase`; 10 minutos si no se cambia). Las faltas no se guardan: se comparan las clases que tocaban con
   los registros (`Registro`), que manda solo el checador de red, o entran por una tableta, por el archivo de otro reloj o porque los anota una persona.
   - **Un registro al llegar** vale para las clases seguidas, hasta con una hora libre en medio; con un hueco mayor se registra otra vez. Cuenta
     desde dos horas antes. Pasada la tolerancia es tarde; si la clase ya terminó, sin registro. La salida no se revisa.
   - **Lo que pasó no se mueve:** cada día que termina se guarda qué clases tocaban (`ClaseDelDia`), así que cambiar el horario o el docente no
     cambia lo de antes. Lo hace `python manage.py tomar_asistencia`, que el contenedor corre cada hora. Los días inhábiles y las vacaciones de
     «Calendario y avisos» no cuentan, aunque se agreguen después; con ese módulo apagado, sí cuentan.
   - **El checador de red** (`/checadores`, `ChecadorDeRedView` y `backend/horarios/reloj.py`) habla el protocolo ADMS (PUSH) de ZKTeco, el de
     muchos aparatos que se venden en México. Se da de alta por su número de serie y él llama al sistema (`/iclock/…`), así que no hay que abrir
     nada en la red de la Facultad ni instalar un programa. Manda cada registro en el momento; sin red los guarda y los manda después, y repetirlos
     no duplica. Se le pide solo la asistencia: si manda huellas, rostros o fotos, no se leen ni se guardan. Su número de cada quien es el
     expediente; los que no son de nadie y la hora adelantada se avisan en `/checadores`, y si deja de responder 15 minutos, en `/asistencia`.
     **Solo por HTTPS** y con nombre de dominio: Caddy manda el HTTP a HTTPS y un aparato que no lo tenga no se conecta. **Límite:** el protocolo
     solo identifica al aparato por su serie; quien la lea podría mandar registros falsos, que no estarían en la memoria del aparato.
     **No se ha probado con uno de verdad**, solo con lo que dice el protocolo.
   - **Una tableta de repuesto** (`/checador`) es cualquier tableta o computadora con internet. Se abre una vez con su enlace, sin cuenta: la clave queda en una
     cookie `HttpOnly` y en la base solo su huella. Muestra un QR firmado que cambia cada 15 segundos y sirve 45. El docente enlaza **un** celular
     con su sesión (`/mi-asistencia`), también con una cookie `HttpOnly`; esa cookie solo sirve para registrarse, y deja de servir si enlaza otro
     o se cierra su cuenta. No usa huella, rostro ni ubicación. **Límite:** quien reciba una foto del código en esos segundos podría registrarse sin
     estar ahí, y alguien puede prestar su celular.
   - **Un reloj sin red** (`backend/horarios/reloj.py`): se sube su archivo, en Excel o en texto, de cualquier marca. Busca en cada renglón la
     fecha (día antes que mes, o año primero) y la hora, y toma como número la columna que más coincide con los expedientes. Repetirlo no duplica.
   - **Justificaciones** (`Justificacion`): las pide el docente o se las pone quien lleva la asistencia. Nadie anota ni justifica lo suyo, salvo el
     administrador. No se piden datos de salud.

Cambiar el plan no cambia los grupos ya abiertos. No se puede quitar una materia que ya lleva un grupo, ni un grupo con docentes.
### Protección de datos

Llega apagado: se enciende en Módulos. Lo atiende quien tiene `usa_privacidad`, en Privacidad → Datos personales.

1. **Aviso de privacidad**: lo publica el administrador. La pantalla trae una propuesta que dice lo que el sistema de verdad hace; **la
   tiene que revisar la Unidad de Transparencia de la Universidad**. Se lee en `/privacidad`. El alumno lo lee al entrar a su página
   antes de seguir, y quien no tiene cuenta, desde el enlace de su ficha: contestarla o avisar su pago dice que lo leyó. Queda quién,
   cuándo y qué versión. Un aviso no se edita: se publica otro, y todos lo leen otra vez.
2. **Peticiones** (derechos ARCO: acceso, rectificación, cancelación y oposición): el alumno las hace en «Tus datos», en su página, y ahí
   lee la respuesta. Las de quien viene en persona se anotan con su matrícula o su nombre. Cada una trae su día límite, 20 días hábiles
   (`DIAS_PARA_CONTESTAR`; no conoce los festivos), y las que faltan salen en Inicio. Contestar no cambia ningún dato: eso se hace en Alumnos.
3. **Todo lo que hay de una persona**, en un Excel: el alumno baja el suyo cuando quiera; quien atiende, el de quien lo pidió. Las fotos
   solo se cuentan.
4. **Quién vio los datos de quién**: la bitácora anota quién abrió la ficha, los adeudos, los pagos o un documento de alguien, una vez por
   hora. Se busca por matrícula en Bitácora, «También quién vio datos». Las listas y las búsquedas no se anotan.

Falta decidir cuánto tiempo se guarda cada cosa, quién resguarda la clave y adónde sale la copia cifrada (`docs/plan-de-modulos.md`, sección 11).

### Padrón de estudiantes (pestaña Alumnos)

Sirve para tener a los alumnos en el sistema sin capturarlos uno por uno y para saber quién sigue activo.
El archivo es el «Padrón de Estudiantes» del sistema escolar (una hoja con matrícula, nombre, correo,
estatus, grado…; el sistema busca solo el renglón de encabezados). **Cada vez se sube la lista completa**:

- **La matrícula es la llave**: quien ya está se actualiza, quien es nuevo se agrega y nadie se duplica.
- Se guardan el correo, el semestre (columna «Grado») y el estatus. **AR = regular, AI = irregular**; «NI»
  (nuevo ingreso) se muestra tal cual y no fija situación académica. El padrón **no trae carrera ni
  plan**: se eligen al emitir, o en Alumnos, donde el administrador, Control Escolar y Secretaría Académica
  (permiso `lleva_alumnos`) los ponen o corrigen a uno o a varios juntos,
  y ahí mismo su estado (activo, egresado o baja); el padrón solo lo sube el administrador
  («Sin carrera» dice a qué activos les falta). La bitácora guarda la que tenían; lo ya emitido no cambia.
- **Nombres tal como vienen** (apellidos primero). Si el administrador corrigió un nombre, la siguiente carga
  no lo pisa a menos que el padrón haya cambiado ese nombre. Un «-» en el correo no borra uno ya guardado.
  Algunos nombres pueden venir cortados a 40 caracteres: la revisión avisa cuando ve alguno así.
- **Antes de guardar** hay una revisión: cuántos son nuevos, cuántos cambian, cuántos dejan de aparecer, y
  ejemplos. Nada se guarda hasta pulsar «Cargar el padrón». Si el ciclo del archivo es anterior al último
  cargado, se advierte; si se desactivaría a más de 20 alumnos y a más del 25 % de los activos (señal de un
  archivo incompleto) hay que marcar una confirmación.
- **Quien deja de aparecer no se borra** (sus documentos quedan): pasa a inactivo como **egresado**, **baja**
  o **por clasificar**. Al cargar se elige cómo: «Dejarlos por clasificar» (lo más seguro, y la opción por
  defecto), «Según su último semestre» (de 9.º en adelante egresado, si no baja; es una suposición), «Todos
  son egresados» o «Todos son bajas». Quien ya recibió una
  constancia de terminación queda egresado salvo en «Todos bajas». Después se corrige uno por uno (selector
  en cada fila) o varios a la vez (casillas y «Son egresados» / «Son bajas»).
- **Quien reaparece no se reactiva solo.** Si un inactivo (egresado, baja o por clasificar) vuelve a venir en un
  padrón posterior, la revisión lo lista con su estado actual y una casilla **desmarcada**: solo quienes marques
  (o con «Marcar a todos») vuelven a **activo**. Los demás siguen como estaban, aunque su correo, semestre y
  estatus sí se actualizan. «Se reactivarán: N de M» avisa cuántos se marcaron antes de cargar.

**Quién puede recibir qué.** Con un padrón cargado, a los alumnos **activos** se les emite cualquier
documento **menos** los que son para quien ya no es alumno:

| Quién | Qué se le emite | Interruptor |
|---|---|---|
| Egresado | Constancia de Terminación y **de No Adeudo** | «Acepta egresados» |
| Baja | **Constancia de Estudios Parciales**: hasta qué semestre cursó y en qué ciclo fue su última inscripción | «Para quien causó baja» |

Un activo no los recibe hasta que el administrador lo marque como egresado o baja
(Administración → Alumnos). Una **matrícula que no existe** puede recibirlos, y queda registrada como egresada
o baja según el documento (nunca como activa), pero no Estudios, Promedio ni Justificante. Solo el
administrador da de alta alumnos activos, al cargar el padrón. A quien sigue **por clasificar**
no se le emite nada (el mensaje pide al administrador que lo clasifique).

El padrón no dice en qué ciclo fue la última inscripción de quien se dio de baja: la elige quien hace la constancia, y si el
alumno la pide en línea, la escribe él y la secretaria la comprueba.

**La de no adeudo** solo sale si no debe nada (tampoco lo que ya avisó que pagó y falta validar) y si ya se
revisó lo que debía de ciclos anteriores. A un egresado de hace años nadie se lo había revisado: quien la hace marca «Ya
revisé: no debe nada de ciclos anteriores», con el permiso de cargar adeudos, y en su cuenta queda quién lo revisó. Necesita
el módulo de Pagos encendido. Las dos llevan pago y nacen apagadas: el administrador revisa su texto, las enciende y pone su
precio en Pagos → Conceptos y precios, para exalumnos. **Mientras no
se haya cargado ningún padrón no cambia nada**: se emite como siempre (y quien se da de alta al emitir nace
activo). Al teclear la matrícula, el formulario avisa en verde o rojo antes de generar.

**Datos ya registrados.** Con una matrícula que ya está en el sistema, el nombre, la carrera y el plan,
y el semestre y regular/irregular que trae el padrón, salen llenos y **no se pueden cambiar al emitir**
(el servidor también lo rechaza). Las correcciones las hace el administrador en `/admin/` → Alumnos.

El archivo trae datos personales reales: **no se sube a GitHub** (ni se pega en el repositorio). Solo se
procesa en memoria (máx. 5 MB) y de cada carga queda un registro (quién, cuándo, ciclo y conteos) en
«Cargas del padrón» de `/admin/`. Para leer `.xls` se usa la biblioteca `xlrd`.

## API (resumen)

| Método y ruta | Descripción |
|---|---|
| `POST /api/auth/login/`, `/api/auth/refresh/` | JWT (acceso 15 min, renovación 8 h). El login lleva `username`, `password` y `codigo`; sin `codigo` contesta `{"falta_codigo": true, "configurar": …}` (la clave y el QR, solo si aún no tiene app) |
| `GET/POST /api/mantenimiento/`, `GET /api/mantenimiento/{id}/` | Fallas y limpieza (`categoria`: `limpieza`): listar (`estado`, `tipo`: `fallas` o `limpieza`, `q`), reportar y ver con su historial |
| `POST /api/mantenimiento/{id}/atender/` | **Quien atiende mantenimiento**: `estado`, `responsable`, `nota` (obligatoria para cerrar) y `costo` |
| `GET/POST /api/mantenimiento/rutinas/`, `GET/PATCH …/{id}/` | Rutinas: listar (`estado`: `tocan` o `pausadas`, `lugar`, `q`) y ver las que le tocan; programarlas y cambiarlas, **quien atiende mantenimiento** |
| `POST /api/mantenimiento/rutinas/{id}/hacer/` | Quedó hecha: `toca` (el día que veía), `mal` (`punto`, `falla`, `urgente`) y `nota`. Contesta cuáles se reportaron |
| `GET /api/mantenimiento/rutinas/resumen/`, `GET …/personas/` | **Quien atiende mantenimiento**: cómo va cada lugar, y a quién se le puede encargar |
| `GET/POST /api/mantenimiento/insumos/`, `GET/PATCH …/{id}/` | **Quien atiende mantenimiento**: listar (`estado`: `por_pedir` o `sin_uso`, `tipo`, `almacen`, `q`), agregar y cambiar |
| `POST /api/mantenimiento/insumos/{id}/mover/` | **Quien atiende mantenimiento**: `tipo` (`entrada`, `salida`, `traslado` o `conteo`), `cantidad`, `almacen`, `destino` y `nota` |
| `GET/POST /api/mantenimiento/insumos/inventario/`, `GET …/resumen/` | **Quien atiende mantenimiento**: lo que hay en un `almacen` y lo que se contó (`contados`); los almacenes y lo que conviene pedir |
| `GET/POST /api/mantenimiento/equipos/`, `GET/PATCH …/{id}/`, `GET …/resumen/` | Equipo de los talleres: listar (`q`, `lugar`, `estado`: `sirve`, `por_reparar` o `baja`) y ver; agregarlo (`falla`: lo que tiene, si no sirve), cambiarlo y el resumen por taller, **quien atiende mantenimiento** |
| `POST /api/mantenimiento/equipos/{id}/baja/`, `…/alta/` | **Quien atiende mantenimiento**: darlo de baja con su `motivo` y volver a usarlo |
| `GET/POST /api/horarios/materias/`, `PATCH/DELETE …/{id}/` | Las materias de un `plan`. Cambiarlas, como todo lo de este módulo, **quien arma horarios** |
| `GET /api/horarios/materias/machote/`, `POST …/importar/` | El Excel vacío, y subirlo lleno (multipart: `plan` y `archivo`) |
| `GET/POST /api/horarios/equivalentes/`, `POST …/materias/{id}/separar/` | Lo que falta de revisar (`por_revisar`) y lo confirmado (`juntas`); decir cuáles `materias` son la misma y cuáles de las `otras` no; y quitar una de su conjunto |
| `GET /api/horarios/periodos/`, `GET …/docentes/` | Los semestres (`2027-1` es enero – junio y `2027-1V`, el verano) y, de un `periodo`, lo que da cada quien |
| `GET/POST /api/horarios/grupos/`, `GET/DELETE …/{id}/` | Los grupos de un `periodo`; uno, con sus materias; y abrir los de una carrera: `periodo`, `plan` y `semestres` (`semestre`, `nombres`, `optativas`) |
| `PATCH /api/horarios/grupos/{id}/`, `GET …/proyeccion/` | Los `alumnos` que se esperan en un grupo y su `turno`; y cuántos se esperan en cada semestre de un `plan` según el padrón |
| `GET /api/docentes/`, `GET/PATCH …/{id}/` | Lo que da cada quien en un `periodo`; y de un docente, qué materias da, sus horas máximas y a qué horas no puede o prefiere (`dia * 100 + numero`) |
| `GET/POST /api/horarios/turnos/`, `PATCH/DELETE …/{id}/` | Los turnos (`nombre`, y `desde` y `hasta` qué clase del día) |
| `GET/POST /api/horarios/armado/`, `POST …/quitar/`, `POST …/publicar/` | Cómo va y cómo quedó el horario de un `periodo`, y mandarlo armar (`sabado`); quitar lo que puso el sistema; publicarlo o dejar de hacerlo (`publicado`) |
| `GET /api/horarios/hojas/` | El PDF de un `periodo`, `de` cada grupo, docente o salon (con `id`, solo uno) |
| `GET/PATCH /api/docentes/mio/`, `GET …/mio/hoja/` | Lo del docente que pregunta: su horario publicado, sus horas y su PDF |
| `GET/POST /api/docentes/mio/planeaciones/` | Las materias del docente que pregunta en un `periodo` y cómo va la planeación de cada una; y empezar la de una `materia` |
| `GET/POST/DELETE /api/docentes/planeaciones/` | De un `periodo`, cómo va cada docente; y pedirlas o cambiar el plazo (`periodo`, `hasta`, `semanas`), o dejar de pedirlas |
| `GET /api/docentes/mio/asistencia/`, `POST …/mio/celular/`, `POST/DELETE …/mio/justificaciones/` | La asistencia de quien pregunta en un `periodo`; enlazar el celular con que lo pide (deja su cookie); y pedir o retirar una justificación (`desde`, `hasta`, `motivo`, `nota`) |
| `POST /api/docentes/checar/codigo/`, `POST /api/docentes/checar/` | **Sin sesión**, con la cookie del aparato: el código que muestra la pantalla (la primera vez, con la `clave` de su enlace), y registrar la llegada con el `codigo` escaneado |
| `GET/POST /api/docentes/asistencia/`, `DELETE …/registros/{id}/`, `GET …/docentes/`, `GET …/pendientes/` | Solo `lleva_asistencia`: la de una `fecha`, anotar que sí se dio una clase y quitar lo anotado; y cómo va cada docente (`desde`, `hasta`; con `excel`, el archivo, hasta dos meses) |
| `GET/POST /api/docentes/asistencia/dias/`, `POST …/reloj/`, `POST /api/docentes/justificaciones/`, `POST …/{id}/resolver/` | Los días de clase y la tolerancia; subir el `archivo` del reloj; y poner o revisar (`acepta`, `respuesta`) una justificación |
| `GET/POST /api/docentes/checadores/`, `DELETE …/{id}/`, `POST …/{id}/enlace/` | Los aparatos de red (con `serie`) y las tabletas; el enlace de estas solo se dice al hacerlo o al pedir otro |
| `GET/POST /iclock/cdata`, `GET /iclock/getrequest`, `/iclock/devicecmd`, `/iclock/ping` | **Sin sesión**, para el checador de red (protocolo ADMS): se identifica con `SN`, su número de serie ya dado de alta. Solo se guarda `table=ATTLOG` |
| `GET /api/docentes/mio/reuniones/` | Las reuniones de academia de hoy en adelante de quien pregunta, con lo que contestó |
| `GET/POST/PATCH/DELETE /api/docentes/academias/`, `POST …/traer/`, `POST …/{id}/reuniones/` | De un `periodo`, las academias que puede ver, con su gente y sus reuniones; armarlas o traer las del semestre anterior (`coordina_docentes`) y convocar (quien la coordina, o `coordina_docentes`) |
| `PATCH /api/docentes/reuniones/{id}/`, `POST …/cancelar/`, `POST …/contestar/`, `POST …/lista/`, `GET …/minuta/` | Cambiarla o cancelarla; decir si `va`; pasar lista (`fueron` y `acuerdos`), que hace la minuta; y su PDF |
| `GET/PATCH /api/docentes/planeaciones/{id}/`, `POST …/hora/`, `GET …/pdf/`, `GET …/machote/`, `POST …/importar/` | Una planeación: su carta, cada hora (`numero` y sus textos; en blanco, se quita), el PDF y el Excel con un renglón por hora. La escribe solo su docente |
| `GET/POST /api/horarios/salones/`, `PATCH/DELETE …/{id}/` | Los salones (`nombre`, `tipo`, `lugares`, `activo`) |
| `GET /api/horarios/horario/` | De un `periodo`, las horas de un `grupo`, un `docente` o un `salon`, y de qué hora a qué hora es cada clase (`tramos`) |
| `POST /api/horarios/grupos/{id}/hora/`, `GET …/ocupadas/` | Poner o quitar (`va`) una hora de una `materia` en un `salon` (`dia`, `numero`), y lo que ya hay a cada hora |
| `GET/POST /api/horarios/encuesta/`, `POST …/se-abre/`, `GET …/alumnos/`, `POST …/sin-pagar/` | La encuesta de un `periodo` y `tipo` (`intrasemestral` o `intersemestral`): abrirla o cambiarla (`hasta`, `apuntarse_hasta`, `empiezan`, `concepto`), decir si una `materia` `se_abre`, quiénes la llevarían y cómo va su pago, y quitar a quienes se apuntaron y no hicieron su ficha |
| `POST /api/horarios/grupos/{id}/asignar/`, `…/llevar/` | Quién da una `materia` (`docente`, o nada para quitarlo), y si el grupo la `lleva` |
| `GET/POST /api/pagos/fichas/`, `GET /api/pagos/fichas/{id}/`, `GET …/pdf/` | Fichas de pago: listar (`q`, `estado`, `tipo`, `documento`: su código), hacer (`tipo`: `alumno`, `exalumno` o `externo`; `matricula` o, sin ella, `cliente`: su nombre; `renglones`: cada `concepto` con su `cantidad`; y, si ya está hecho, `documento`), ver e imprimir |
| `GET /api/privacidad/aviso/` | **Pública**: el aviso de privacidad vigente |
| `GET/POST /api/privacidad/avisos/` | El vigente y cuántos lo leyeron; publicar otro (`texto`, `enlace`), **solo admin** |
| `POST /api/privacidad/mis-datos/`, `…/enterado/`, `GET …/excel/` | **Del alumno**: pedir algo sobre sus datos (`derecho`, `detalle`), decir que leyó el aviso y bajar todo lo suyo |
| `GET/POST /api/privacidad/peticiones/`, `GET …/{id}/`, `POST …/{id}/atender/`, `GET …/{id}/excel/` | Lo que piden (`estado=atendidas`, `q`, `page`), anotar la de quien viene en persona, contestarla (`resultado`, `respuesta`) y bajar todo lo de esa persona |
| `POST /api/pagos/fichas/{id}/avisar/` | `avisada`: el alumno dice que ya transfirió (o se quita el aviso), y `folio`: su clave de rastreo si la trae |
| `GET/POST /api/pagos/avisos/{codigo}/` | **Sin sesión**, con el código de la ficha: en qué va, y avisar: `forma` (`spei` o `ticket`), `folio` (el del ticket o la clave de rastreo), `fecha` en que pagó y, con ticket, `fotos` (1 o 2). Una sola vez |
| `POST /api/pagos/avisos/{codigo}/revision/` | **Sin sesión**: `objecion`, qué está mal de la ficha; vacía si está bien. Solo mientras esté por pagar |
| `GET /api/pagos/avisos/{codigo}/ficha/` | **Sin sesión**: su ficha en PDF, mientras esté por pagar |
| `GET /api/pagos/avisos/{codigo}/documento/` | **Sin sesión**: el PDF del documento de esa ficha, solo si ya está pagada |
| `GET /api/pagos/avisos/{codigo}/recibo/` | **Sin sesión**: el PDF del recibo oficial de esa ficha, si ya se guardó |
| `POST/DELETE /api/pagos/fichas/{id}/recibo/`, `GET …/recibo/pdf/` | El recibo oficial del pago vigente: guardarlo (`folio` y `pdf`, multipart, 5 MB; sin `pdf` se queda el que tenía) y quitarlo, **quien valida pagos**; verlo, quien usa Pagos |
| `GET/POST /api/pagos/fichas/{id}/documento/` | Qué documentos «No pagados» de ese alumno se pueden entregar, y elegir uno (`documento`: su código, o nulo para quitarlo) |
| `GET /api/pagos/fichas/{id}/captura/` | De una ficha pagada a la que le falta su documento: los datos con que se abre `/emitir?ficha=…`, con su número como `recibo` |
| `POST /api/pagos/fichas/{id}/entregar/` | `entregada` y `nota`: ya se le dio lo que pagó y no se hizo en Trámites, o se anotó por error |
| `POST /api/pagos/fichas/{id}/fotos/`, `GET/DELETE …/fotos/{foto}/` | Foto del ticket del banco (`foto` en base64); no se quita si el pago ya está validado |
| `POST /api/pagos/fichas/{id}/rechazar/` | **Quien valida pagos**: no acepta el aviso; `motivo`, que lee el alumno |
| `POST /api/pagos/fichas/{id}/confirmar/`, `…/anular/` | **Quien valida pagos**: `clave`, `fecha`, `monto` y `motivo` si no cuadra; para anular, `pago` y `motivo` |
| `GET /api/pagos/fichas/machote/`, `POST …/importar/` | **Quien valida pagos**: el Excel de todo lo que se debe; con la fecha y el folio de quienes ya pagaron, lo sube (`archivo`, 5 MB) y quedan validados. Si un renglón está mal, ninguno |
| `POST /api/pagos/fichas/varios/` | **Quien valida pagos**: hasta 50 `pagos` (`ficha`, `clave`, `fecha`), por el monto exacto de cada ficha. Devuelve las `validadas` y, por ficha, los `errores` |
| `GET/POST /api/pagos/conceptos/`, `PATCH …/{id}/` | Lo que se cobra, `para` quién y si se entrega algo al pagarlo (`se_entrega`); crear y cambiar, `pone_precios` |
| `GET /api/pagos/cuentas/`, `GET …/{matricula}/`, `GET …/excel/`, `GET …/cuotas/` | Lo que debe cada alumno: `estado` (`deben`, `al_corriente`, `sin_revisar`), `cobro` (ciclo y concepto: quién falta de ese), `q` y `page`; su cuenta completa; la lista en Excel; y el histórico de cuotas en Excel |
| `GET /api/pagos/cuentas/{matricula}/pdf/` | Su estado de cuenta en PDF |
| `POST /api/pagos/cuentas/{matricula}/ficha/` | La ficha de lo que va a pagar (`adeudos` y, de lo que acepta parcialidades, `montos`: cuánto de cada uno) |
| `POST/DELETE /api/pagos/cuentas/{matricula}/revisado/`, `POST …/revisar-a-todos/` | **Quien carga adeudos**: ya está cargado lo que debía de antes, uno o todos los activos |
| `POST /api/pagos/adeudos/`, `POST …/{id}/cancelar/` | **Quien carga adeudos**: `matricula`, `concepto`, `semestre` (`2027-1`), `detalle` y `monto` opcional; quitarlo, con su `motivo` (uno de tres) |
| `POST /api/pagos/adeudos/{id}/condonar/` | **Solo admin**: se le perdona, con `motivo` |
| `POST /api/pagos/adeudos/plazo/` | **Quien pone el plazo** (el secretario administrativo): los `dias` para pagar la cuota, de 0 a 180 |
| `GET/POST /api/pagos/adeudos/fichas/` | **Quien carga adeudos** (verlo, todos): por carrera, cuántos faltan de pagar la cuota en su plazo y cuántos ya tienen ficha; con POST (`carrera`, y `todas` para reimprimir), el PDF para repartirlas |
| `POST /api/pagos/adeudos/ya-no-son-alumnos/` | **Quien carga adeudos**: quita la cuota del ciclo que ya no van a cursar los que el padrón no tiene activos |
| `POST /api/pagos/adeudos/no-les-toca/{baja\|reingreso}/` | **Quien carga adeudos**: a esos alumnos (`matriculas`) no se les cobra la baja o el reingreso, y ya no se avisa |
| `GET/POST /api/pagos/adeudos/a-todos/` | **Quien carga adeudos** (verlo, todos): a cuántos activos les falta ese `concepto` de ese `semestre`; con POST, se les carga |
| `POST /api/pagos/adeudos/a-varios/`, `POST …/a-varios/vista-previa/` | **Quien carga adeudos**: ese `concepto` de ese `semestre`, con su `detalle`, a los de una lista (`matriculas`, texto pegado); la vista previa dice a quiénes, sin cargar nada |
| `GET /api/pagos/adeudos/machote/`, `POST …/importar/` | El Excel vacío, y **quien carga adeudos** lo sube lleno (`archivo`, 5 MB) |
| `GET /api/pagos/adeudos/resumen/` | Cuánto nos deben, cuántos deben y van al corriente, cómo va cada cobro, los ciclos, y las `cargas` que quien pregunta puede deshacer |
| `POST /api/pagos/adeudos/deshacer/` | **Quien carga adeudos**: quitar a todos lo que se cargó de una vez (`cargado`, la hora que da el resumen) |
| `GET /api/pagos/alumnos/{matricula}/` | Nombre del alumno, para no hacerle la ficha a otro, y cómo se le cobra (`tipo`: `alumno`, o `exalumno` si egresó o causó baja) |
| `GET/POST /api/pagos/conciliacion/` | **Quien concilia**: los ingresos del banco contra los pagos entre `desde` y `hasta`, y subir los movimientos (`archivo`, multipart, 5 MB) |
| `GET /api/pagos/depositos/` | **Quien concilia**: los ya conciliados entre `desde` y `hasta` (`page`) |
| `POST /api/pagos/depositos/{id}/conciliar/`, `…/deshacer/` | **Quien concilia**: de qué `ficha` es ese ingreso (y `motivo` si no cuadra) o, si no tiene ficha, `concepto`: qué fue. Si la ficha no estaba validada, la valida. Deshacer no quita la validación |
| `POST /api/pagos/depositos/{id}/apartar/`, `…/devolver/` | **Quien concilia**: `como` queda (`sin_identificar` o `por_devolver`) y su `nota` (a quién y por qué, si se devuelve); y con qué `salida` del banco se regresó |
| `GET /api/pagos/corte/` | **Quien valida pagos**: lo cobrado entre `desde` y `hasta` (días de depósito, inclusivos; opcionales): `conciliado` y `validado` aparte, igual en `por_concepto`, en `por_tipo` y en `por_mes` con sus `dias` |
| `GET /api/pagos/entradas-y-salidas/` | **Quien ve las cuentas** (`ve_cuentas`): lo que dice el banco entre `desde` y `hasta` (opcionales): `entro` por concepto y `salio` por proveedor, cada uno con lo que falta `por_conciliar`; y `no_cuadra`, de cualquier fecha. Con Compras apagado, `salio` va vacío |
| `GET /api/pagos/terceros/` | Los clientes sin matrícula ya registrados (`q`; los primeros 10) |
| `GET /api/pagos/alumnos/{matricula}/pagos/`, `GET /api/pagos/terceros/{id}/pagos/` | Su historial: `pagos` validados (cada uno dice si ya está `conciliado`), `total` y `a_mano` (lo marcado «Pagado» en Trámites sin ficha, que no trae monto) |
| `GET /api/portal/` | **Del alumno**, con su cookie y no con el token: sus `solicitudes`, sus `fichas` y los `tipos` que puede pedir. Sin entrar, solo si puede recibir su código por `correo` |
| `GET /api/portal/servicios/` | **Pública**: los servicios que se anuncian a externos y a exalumnos, con su precio, y la dirección de la Facultad |
| `POST /api/portal/codigo/`, `…/contrasena/`, `…/entrar/`, `…/salir/` | **Del alumno**: `matricula` y, según el paso, `codigo` y `contrasena`. Pedir el código contesta siempre lo mismo |
| `POST /api/portal/ficha/`, `GET /api/portal/cuenta/` | **Del alumno**: su ficha para pagar lo que debe (`adeudos`), y su estado de cuenta en PDF |
| `POST /api/portal/encuesta/` | **Del alumno**: qué `materias` con costo llevaría, de una `encuesta` abierta |
| `POST /api/portal/encuesta/apuntarse/` | **Del alumno**: se apunta a una `materia` que ya es seguro que se abre, y le queda por pagar; con `va` en falso, se quita |
| `POST /api/portal/pedir/`, `GET /api/portal/documentos/{codigo}/` | **Del alumno**: pedir un documento (`tipo`, `campos`) y descargar el suyo ya liberado |
| `GET /api/solicitudes/`, `…/{id}/`, `…/{id}/captura/` | Lo que piden los alumnos (`estado=atendidas` para lo ya atendido, `q`, `page`) y sus datos para «Nuevo documento» |
| `POST /api/solicitudes/{id}/emitir/`, `…/rechazar/` | Hacer el documento, con lo mismo que `POST /api/documentos/`, o rechazarla con `motivo` |
| `POST /api/solicitudes/codigos/` | Dar a un alumno (`matricula`) su código para entrar; solo se ve en esa respuesta |
| `GET/POST /api/solicitudes/codigos/hojas/` | Por `carrera`: cuántos `alumnos` activos hay, cuántos `faltan` por crear su contraseña y cuántos de esos ya tienen un código vigente (`con_codigo`); y las hojas en PDF con uno nuevo para cada quien |
| `GET/POST /api/compras/requisiciones/`, `GET …/{id}/` | Lo que piden las áreas (`estado`, `q`, `page`): `motivo` y `renglones` (`nombre`, `cantidad`, `unidad`). Quien solo pide ve las suyas |
| `POST /api/compras/requisiciones/{id}/descartar/`, `…/recibir/` | Cerrar con `motivo` lo que no tiene orden; y quien lo pidió confirma lo que llegó de una `orden`, con los datos de una recepción |
| `GET/POST /api/compras/ordenes/`, `GET/PATCH …/{id}/` | **Quien compra o autoriza**, igual que todo lo de órdenes y proveedores (`estado`, `q`, `page`): `proveedor`, `renglones` (`requerido`, lo que alguien pidió; `nombre`, `numero`, `numero_proveedor`, `unidad`, `cantidad`, `costo`), `iva` (16, 8 o 0) y `notas`. Autorizada ya no se cambia |
| `POST /api/compras/ordenes/{id}/autorizar/` | **Quien autoriza compras**: `cambiada`, la de la orden que vio |
| `POST /api/compras/ordenes/{id}/pedir/` | Ya se le pidió al proveedor: `fecha`, `medio` y `pedido_proveedor`, su número. Otra vez, lo corrige |
| `POST /api/compras/ordenes/{id}/recibir/`, `…/cancelar/`, `GET …/pdf/` | Confirmar una entrega: `renglones` (`id`, `cantidad`), `fecha`, `remision`, `notas`, `fotos` y `cerrar` si lo que falta ya no va a llegar; cancelar con `motivo` (lo autorizado, solo quien autoriza); y la hoja, solo de lo autorizado |
| `GET /api/compras/ordenes/{id}/fotos/{foto}/` | Una de las fotos de una entrega |
| `POST /api/compras/ordenes/{id}/facturar/`, `GET …/facturas/{factura}/` | Guardar la factura del proveedor (multipart: `xml`, de donde salen sus datos, y `archivo`, el PDF) y abrir el PDF; con `xml/` al final, bajar el XML |
| `POST /api/compras/ordenes/{id}/pagar/`, `GET …/pagos/{pago}/` | **Quien compra**: registrar un pago (multipart: `factura`, `fecha`, `monto`, `medio`, `clave`, `motivo`, `archivo`); y abrir su comprobante |
| `GET /api/compras/salidas/`, `GET …/estado/` | **Quien concilia pagos**: lo que salió del banco y ya se concilió en un periodo (`desde`, `hasta`, `page`); y cómo va: qué falta, qué se propone y qué pagos no han salido |
| `POST /api/compras/salidas/{id}/conciliar/`, `…/deshacer/` | **Quien concilia pagos**: con qué `pago` registrado, del mismo monto; o deshacerlo |
| `POST /api/compras/ordenes/{id}/verificar/`, `GET …/facturas/{factura}/vigencia/` | **Quien compra**: guardar el comprobante de vigencia (multipart: `factura` y `archivo`); y abrirlo |
| `POST /api/compras/ordenes/{id}/complementar/`, `GET …/pagos/{pago}/complemento/` | **Quien compra**: guardar un complemento de pago (multipart: `xml` y `archivo`, el PDF); y abrirlo, o con `xml/` al final, bajar su XML |
| `POST /api/compras/ordenes/{id}/anular_factura/`, `…/anular_pago/` | **Quien compra**: anular con `id` y `motivo` |
| `POST /api/compras/ordenes/{id}/deshacer/` | **Quien autoriza compras**: quita la última recepción, si se anotó mal |
| `GET/POST /api/compras/proveedores/`, `PATCH …/{id}/` | A quién se le compra (`q`, `page`). Si ya tiene órdenes autorizadas, lo cambia quien autoriza |
| `GET /api/compras/proveedores/{id}/productos/`, `GET /api/compras/productos/{id}/proveedores/` | Lo que ya se le ha comprado a ese proveedor, y a quién se le ha comprado ese producto (**solo admin**): su número de parte y su último costo |
| `GET/POST /api/compras/productos/`, `PATCH …/{id}/` | Todo el catálogo, lo que se vende y lo que se compra; crear y cambiar, **solo admin** |
| `GET /api/gestion/bitacora/` | **Solo admin**: la bitácora (`q`, `page`; con `todo`, también quién vio datos) |
| `POST /api/gestion/usuarios/{id}/quitar-codigo/` | **Solo admin**: le quita la app de códigos |
| `GET /api/auth/yo/` | Usuario actual, rol, módulos a los que entra y permisos |
| `GET /api/gestion/modulos/`, `PATCH …/{clave}/` | **Solo admin**: el catálogo / `{"activo": true\|false}` |
| `/api/gestion/grupos/` | **Solo admin**: grupos de permisos (listar con `miembros`, crear, `PATCH`, `DELETE`; 400 si tiene personas) |
| `GET /api/gestion/grupos/plantillas/`, `POST …/aplicar-plantilla/`, `POST …/{id}/miembros/` | **Solo admin**: catálogo de 13 grupos óptimos FIME (con `grupo_id` y `coincide`), aplicar una plantilla o crear faltantes (`clave` o `todas`/`actualizar_existentes`), y sincronizar integrantes no administradores |
| `GET/POST /api/documentos/` | Listar (filtros `q`, `estado_pago`, `tipo`, paginado) / emitir. `q` busca por nombre (en cualquier orden y sin importar acentos), matrícula o expediente, folio, código o recibo |
| `POST /api/documentos/vista-previa/` | Los mismos datos que al emitir; devuelve la hoja en PDF con un letrero «VISTA PREVIA · SIN VALIDEZ», sin folio ni código reales. No guarda nada ni gasta folio |
| `GET/PATCH /api/documentos/{folio}/` | Detalle / actualizar pago |
| `GET /api/documentos/{folio}/captura/` | Lo que se capturó al emitirlo (también su fotografía), con la forma que recibe la emisión: sirve para hacer otro igual |
| `POST /api/documentos/{folio}/cancelar/` | Cancelar (quien tenga ese permiso) |
| `POST /api/documentos/{folio}/correo/` | Manda el PDF adjunto a `{"correo": "…@uadec.edu.mx"}`; otro dominio (o un subdominio) se rechaza con 400 (mismas reglas que la descarga: 402 si «No pagado», 409 si cancelado; 503 si el servidor no tiene correo configurado; máximo 30 por hora por usuario). No guarda la dirección |
| `GET /api/documentos/{folio}/pdf/` | El PDF tal como se emitió (siempre el mismo archivo). **No se entrega** si el documento está «No pagado» (402) o cancelado (409); con Pagado, Beca o Sin costo sí. Al registrar el pago se habilita |
| `GET /api/reportes/resumen/` | **Solo admin**: conteos del periodo (`desde`, `hasta` = `AAAA-MM-DD`, inclusivos; `tipo` = id; todo opcional). Fechas al revés o inválidas: 400 |
| `GET /api/reportes/documentos.xlsx` | **Solo admin**: el mismo periodo en Excel (hojas «Resumen» y «Documentos») |
| `POST /api/gestion/tipos/` | **Admin o «Configurar»**: crea un documento (`nombre`, opcional `copiar_de` = id de otro tipo); nace con `activo=false` |
| `POST /api/gestion/tipos/{id}/vista-previa/`, `…/vista-previa-pdf/` | **Admin o «Configurar»**: con `{"cuerpo": "…"}` devuelve la hoja con datos de ejemplo (JSON) o su PDF; no crea documentos ni gasta folio. 400 con la lista de problemas del texto |
| `POST /api/gestion/tipos/{id}/orden-campos/` | **Admin o «Configurar»**: `{"ids": [...]}` con todos los campos del tipo, en el orden nuevo |
| `POST/PATCH/DELETE /api/gestion/campos/` | **Admin o «Configurar»**: campos de un documento (`tipo_documento`, `clave`, `etiqueta`, `tipo`, `opciones`, `requerido`, `valor_inicial`). 409 si no se puede quitar (documentos emitidos o texto que lo usa) |
| `/api/gestion/usuarios/`, `/carreras/`, `/planes/`, `/tipos/` | **Solo admin** (`/tipos/`, `/vacaciones/` y `/puestos/`, también «Configurar»): la gestión de la pantalla Administración (listar, crear y `PATCH`; no hay `DELETE`: se desactiva). Usuario: `username`, `first_name`, `last_name`, `email`, `es_admin`, `is_active`, `password`, `grupos`, `permisos`. 400 con el motivo por campo |
| `GET /api/gestion/alumnos/` | **Solo admin**: alumnos paginados (50), con `estado` = `activos` (por defecto), `por_clasificar`, `egresados`, `bajas` o `todos`, y `q` (matrícula que empieza así o parte del nombre, sin importar acentos ni Ñ) |
| `GET /api/gestion/alumnos/resumen/` | **Solo admin**: cuántos hay en cada estado y la última carga del padrón |
| `PATCH /api/gestion/alumnos/{id}/` | **Solo admin**: cambia solo `estado` (`activo`, `egresado`, `baja`, `por_clasificar`) |
| `POST /api/gestion/alumnos/clasificar/` | **Solo admin**: `{"ids": [...], "estado": "egresado"\|"baja"\|"por_clasificar"}` (máx. 500); nunca toca a los activos |
| `POST /api/gestion/alumnos/padron-vista-previa/` | **Solo admin**: sube el archivo (`multipart`, campo `archivo`) y devuelve qué cambiaría; no guarda nada. 400 `{"archivo": [...]}` si no sirve |
| `POST /api/gestion/alumnos/padron-importar/` | **Solo admin**: `archivo`, `al_irse` (`despues`, `semestre`, `egresados`, `bajas`), `confirmar_bajas` y `reactivar` (matrículas de inactivos que reaparecen y que sí vuelven a activo; el campo se repite, por omisión ninguna). La vista previa devuelve `reaparecidos` (todos, con su estado) para elegir. 201 con el registro de la carga; 409 con `requiere_confirmar_bajas` si desactivaría a demasiados |
| `/api/laboratorios/`: `material/`, `prestamos/` (`…/devolver/`, `…/resolver/`) | Material prestable y sus préstamos |
| `/api/comunicacion/`: `eventos/`, `avisos/`, `portada/` | Calendario y avisos; `portada/`, lo que se ve en Inicio |
| `/api/capacitacion/registros/` (`…/constancia/`, `…/excel/`) | Cursos y certificaciones del personal |
| `/api/atencion/`: `casos/` (`…/atender/`, `…/responder/`, `…/cerrar/`), `mis-casos/` | Dudas, quejas y sugerencias; `mis-casos/`, con la sesión del alumno |
| `/api/tablero/`: `resumen/`, `informe.pdf` | Resumen para la dirección |
| `/api/extracurriculares/`: `areas/`, `actividades/`, `liberar/`, `liberaciones/`, `avance/`, `rezago/`, `portal/` | Extracurriculares; `portal/`, con la sesión del alumno |
| `/api/oficios/`: `series/`, `oficios/`, `minutas/`, `acuerdos/` | Oficios, minutas y acuerdos, con sus PDF |
| `/api/oficios/minutas/`: `proximas/`, `{id}/contestar/`, `{id}/levantar/`, `{id}/aprobar/`, `{id}/cancelar/` | Mis juntas, decir si `va`, empezar la minuta de una convocada, cerrarla o cancelarla |
| `/api/reservas/`: `recursos/`, `reservas/`, `disponibilidad/` | Espacios y recursos que se apartan |
| `/api/evidencias/`: `mio/`, `todos/`, `ptc/`, `carpeta/{convocatoria}/` | Evidencias de PTC: lo propio, cómo van todos y la carpeta en ZIP |
| `/api/contabilidad/`: `rubros/`, `centros/`, `clasificacion/`, `gastos/`, `cierres/`, `estado/` | Contabilidad, con su estado en PDF y Excel |
| `/api/badges/`: `insignias/`, `credenciales/` (`…/masivo/`, `…/revocar/`) | Catálogo de insignias y las que se han dado |
| `/api/badges/publico/…`, `GET /.well-known/did.json` | **Pública**: comprobar una insignia, su imagen y su PDF, y la llave de quien la firma |
| `/api/cursos/`: `catalogo/`, `modulos/`, `lecciones/`, `materiales/`, `evaluaciones/`, `preguntas/`, `avisos/`, `mensajes/`, `sesiones/`, `inscripciones/` | Cursos, su contenido y materiales, sus avisos, dudas y sesiones, y sus inscritos |
| `/api/cursos/publico/…`, `/api/cursos/aula/…` | **Pública**: la oferta, abrir una cuenta de fuera, recuperar su contraseña y comprobar una constancia; y el aula, con la sesión del alumno o de la persona de fuera |
| `GET /api/padron/` | Si ya hay un padrón cargado y de qué ciclo (`cargado`, `ciclo`, `fecha`) |
| `GET /api/tipos/`, `GET /api/carreras/`, `GET /api/alumnos/{matricula}/` | Catálogos de apoyo (tipos con sus campos; carreras con su duración; el alumno con su `estado`, `semestre`, `situacion` y `recientes`: sus documentos vigentes de los últimos 30 días, para avisar antes de repetir uno; lo que `debe` y si su `cuenta_revisada` ya está; nunca el correo) |
| `GET /salud/` | **Pública**: estado de la aplicación y la base de datos (la usa Docker) |
| `GET /api/verificar/{código}/` | **Pública**: si el código corresponde a un documento emitido y vigente, con los datos de la hoja (nunca el archivo PDF) |

## Configuración (variables de entorno del backend)

| Variable | Uso |
|---|---|
| `DJANGO_SECRET_KEY` | **Obligatoria** si `DJANGO_DEBUG` no es `1` |
| `DOMINIO` | **Obligatoria en Railway y en Docker/VPS.** El subdominio con el que se entra (p. ej. `tramites.fimemonclova.edu.mx`). De aquí salen el host permitido, `CSRF_TRUSTED_ORIGINS`, `VERIFY_BASE_URL` (la dirección del QR) y, en el VPS, el certificado HTTPS de Caddy |
| `DOMINIO_ALUMNOS` | Otra dirección del mismo servidor, solo para alumnos y externos (opcional; no sirve con una IP). Ahí no existe la entrada del personal |
| `DATABASE_URL` | `postgresql://usuario:clave@host:5432/base`. **Obligatoria** si `DJANGO_DEBUG` no es `1` (en Railway: `${{Postgres.DATABASE_URL}}`). En desarrollo, sin ella se usa el Postgres de `docker-compose.local.yml` |
| `CLIENT_IP_HEADER` | Cabecera donde el proxy deja la IP del visitante (en Railway `X-Real-IP`, que ya viene por defecto). Sin ella, detrás de ese proxy todos compartirían los límites de intentos |
| `CACHE_DIR` | Carpeta de los contadores de los límites de intentos en producción (por defecto, una carpeta temporal del sistema). Es una caché en archivos para que la compartan los procesos de gunicorn; en desarrollo y pruebas se usa la memoria |
| `RAILWAY_ENVIRONMENT`, `RAILWAY_PUBLIC_DOMAIN`, `PORT` | Las define Railway. Con ellas el sistema cuenta 1 proxy, acepta las comprobaciones de salud, permite el dominio `*.up.railway.app` y escucha en el puerto que le asignan |
| `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_HTTPS` | Modo y red (en Docker los fija `docker-compose.yml`) |
| `NUM_PROXIES` | Cuántos proxies hay delante (por defecto `0`: se ignora `X-Forwarded-For`). Con un proxy inverso, `1`; con eso se confía también en `X-Forwarded-Proto` para saber que la visita usó HTTPS (en Docker, ya viene en `1`) |
| `DJANGO_HSTS_SECONDS`, `DJANGO_CSP` | HSTS (`0` = apagado; actívalo ya con HTTPS funcionando) y política de contenido (`0` = apagarla si estorba) |
| `CORS_ALLOWED_ORIGINS` | Origen(es) del frontend, si se sirve desde otro dominio |
| `CSRF_TRUSTED_ORIGINS` | Orígenes `https://…` de formularios cuando hay un proxy con HTTPS delante |
| `FRONTEND_DIST` | Carpeta del frontend compilado; si se define, Django lo sirve junto con la API (así corre la imagen de Docker) |
| `UNIDAD`, `LEMA`, `FIRMANTE_NOMBRE`, `FIRMANTE_CARGO`, `INSTITUCION`, `DEPENDENCIA`, `CIUDAD`, `PIE_DIRECCION` | Textos del PDF (por defecto: UAdeC, FIME Unidad Norte, Monclova). `FIRMANTE_*` solo se usan al crear la base |
| `LOGO_PATH`, `LOGO_FACULTAD_PATH` | Logos del membrete (por defecto `backend/assets/logo_uadec.png` y `logo_fime.png`) |
| `SELLO_CLAVE` | Sella cada documento emitido con HMAC-SHA256 (opcional). Si se cambia o se pierde, los que ya se sellaron salen como alterados |
| `RESPALDO_CLAVE_CIFRADO`, `RESPALDO_CIFRAR` | Clave para cifrar los respaldos, y `1` para cifrarlos siempre (ver [Respaldos](#respaldos)). Sin la clave no se puede restaurar una copia cifrada |
| `BADGES_LLAVE_PRIVADA` | Llave con la que se firman las insignias; la genera `python manage.py generar_llave_badges`. Sin ella sale de `DJANGO_SECRET_KEY`: defínela antes de dar la primera |
| `BADGES_EMISOR_NOMBRE`, `BADGES_EMISOR_CORREO`, `BADGES_BASE_URL` | Quién da las insignias, su correo (opcional) y la dirección donde se comprueban (por defecto, la dependencia y `DOMINIO`) |
| `VERIFY_BASE_URL` | URL del portal de verificación que lleva el QR (p. ej. `https://tramites.fimemonclova.edu.mx/verificar`); el código se agrega al final. En Docker se arma sola con `DOMINIO` |
| `FIME_SYNC_URL`, `FIME_SYNC_SECRET` | Endpoint receptor en la web de la FIME y secreto HMAC |
| `CUENTA_BENEFICIARIO`, `CUENTA_NUMERO`, `CUENTA_CLABE` | Opcional: la cuenta que sale en la ficha de pago (Banorte) mientras nadie la ponga en Pagos, «Cuenta de banco». Sin las tres, o con la CLABE mal escrita, la ficha no se imprime |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_FROM` | Servidor de correo para **enviar el documento por correo** (opcional: sin `EMAIL_HOST` el envío queda apagado). Ver «Enviar el documento» |
| `CORREO_DOMINIO` | Dominio al que se permite enviar un documento por correo (por defecto `uadec.edu.mx`; siempre es obligatorio, una variable vacía vuelve al valor por defecto) |

Frontend: `VITE_API_URL` (opcional; por defecto `/api`).

## Validación digital

Los documentos son solo digitales: no se imprimen ni llevan firma. Su autenticidad se comprueba en el
**portal de verificación** (`/verificar`) con el **QR** o el **código** de la hoja, sin llaves ni certificados que
cuidar:

1. **Al emitir**, el sistema dibuja el PDF una vez y lo **guarda** (en la base de datos) con su huella SHA-256.
   Cada documento recibe además un **código de verificación** aleatorio de 12 caracteres (`ABCD-EFGH-JKMN`,
   ≈59 bits: no se puede adivinar; no usa el folio, que es consecutivo).
2. La hoja trae un **QR** que abre `VERIFY_BASE_URL/<código>`, el código escrito y la dirección del portal.
3. En el portal, quien recibe el documento escanea el QR (o escribe el código, con o sin guiones y en
   minúsculas) y ve los datos tal como se expidieron —nombre, matrícula, carrera, fecha, emisor—. Debe
   compararlos con los de su documento. **El portal no permite bajar el PDF**: el archivo solo sale del sistema
   interno, con inicio de sesión.
4. Estados: **vigente**, **cancelado** (se cancela desde el sistema y el portal lo refleja de inmediato) y
   **alterado** (los datos o el PDF guardados ya no coinciden con su huella: alguien tocó la base de datos).

Límites que conviene conocer: el portal confirma que **el código existe y qué datos tiene**; la persona que
verifica debe compararlos con su hoja (un PDF retocado que conserve un código real se descubre porque los datos
ya no coinciden con los del portal). No hay firma criptográfica del PDF (exigiría un certificado emitido por una
autoridad): la garantía descansa en que el servidor de la facultad sea de confianza. El código y el QR dan acceso
a los datos que ya trae la hoja (nombre, matrícula, carrera…); quien tenga el PDF tiene el código. El portal
limita las consultas por IP (60 por minuto).
El QR debe apuntar a una dirección a la que pueda llegar quien recibe el documento. Con el sistema en internet
(ver «Instalación en el servidor») el portal ya es público en el mismo sitio (`/verificar`, `/api/verificar…`),
sin hacer nada más. Los documentos emitidos con otra dirección en el QR dejan de validar si esa dirección cambia.

Un documento emitido antes de este mecanismo (solo existe en bases de prueba) guarda su PDF la primera vez que
se descarga.

## Sincronización con la web de la FIME (push)

> **Opcional.** Con el sistema en internet y la verificación en el mismo sitio ya no hace falta: déjala apagada
> (`FIME_SYNC_URL` vacío). Solo sirve si además quieres que la web de la FIME guarde su propia copia.

`python manage.py sincronizar_web` envía por HTTPS un JSON con los documentos nuevos o cancelados;
programarlo con el Programador de tareas de Windows (p. ej. cada 10 min). Si falla, se reintenta.

```
POST <FIME_SYNC_URL>
X-FIME-Signature: HMAC-SHA256(cuerpo, FIME_SYNC_SECRET) en hex
{"documentos":[{"folio","codigo","tipo","tipo_clave","fecha","nombre","carrera","huella","huella_pdf","cancelado"}]}
```

Se envían el tipo de documento y el nombre completo y la carrera del alumno (la web los muestra al verificar). No se envían calificaciones, promedio, matrícula, motivos, estado de pago, fotografía ni el PDF.

**Para quien administra la web:** la guía completa (qué debe construir, formato del mensaje, firma, página de
verificación, datos de configuración y cómo probar) está en
[`docs/integracion_con_la_web.md`](docs/integracion_con_la_web.md). Hay receptores de ejemplo, ya probados contra
este comando, en [`docs/receptor_ejemplo.py`](docs/receptor_ejemplo.py) y
[`docs/receptor_ejemplo.php`](docs/receptor_ejemplo.php).

## Seguridad

**Revisión del 14 de diciembre de 2026.** Se analizó el código con *Semgrep* (77 archivos: Python, Django, OWASP,
secretos, React/TypeScript, Docker), *Bandit*, *pip-audit* y *npm audit*, y se atacó el sistema en modo
producción con más de 50 pruebas (acceso sin sesión, tokens JWT falsos, acceso cruzado entre secretarias,
inyección SQL, fotos maliciosas, recorrido de rutas, texto con marcado malicioso en el PDF, fuerza bruta).
No hay secretos en el historial de git ni vulnerabilidades conocidas en las dependencias. La revisión
encontró y corrigió: límites de intentos que se esquivaban cambiando la cabecera `X-Forwarded-For`, y el
sistema podía incrustarse en un marco ajeno (no había `X-Frame-Options` ni CSP en el frontend).

**Revisión del 26 de diciembre de 2026** (segundo paso, bitácora, Mantenimiento, módulos y permisos). *Semgrep* con sus
reglas de seguridad de Python, Django, React, Docker y contraseñas; *Gitleaks* en todo el historial; *Bandit*, *pip-audit*
y *npm audit*; y 55 ataques contra el servidor de pruebas: direcciones y cabeceras trucadas para saltarse un módulo, subirse
permisos, sesiones falsificadas o alteradas y datos inválidos. Se corrigió que una cuenta creada sin indicar permisos naciera
con casi todos. Queda un aviso sin corrección publicada, CVE-2026-137940 de *pillow*: está en `ImageMath`, que el sistema no
usa.

**Revisión del 27 de diciembre de 2026** (en modo producción, con todos los módulos encendidos y una base aparte de datos
inventados). Se recorrieron las 264 rutas sin sesión, con sesiones falsas, con una cuenta sin permisos, con otra que solo entra y con
la de un alumno; se probaron contraseñas y códigos a la fuerza cambiando de IP, direcciones y cabeceras trucadas, lo de otros, precios
y permisos que no tocan, archivos con trampa, lo mismo hecho varias veces a la vez y unas 3,700 peticiones con datos imposibles. Nadie vio ni cambió
lo que no le tocaba. Se corrigió:

- Un cambio mandado junto con datos ilegibles se hacía **sin quedar en la bitácora**. Ahora siempre se anota.
- Un Excel de 200 KB hecho con trampa se inflaba hasta tardar medio minuto y llenar la memoria. Ahora se mide antes de abrirlo.
- Unas veinte peticiones con datos imposibles daban un error del servidor. La API ya solo acepta objetos JSON con texto que se pueda guardar
  (`ObjetoJSONParser`), y archivos solo donde se suben.

Falta repetirla sobre el servidor de verdad cuando se instale: ahí también se prueban Caddy, el cortafuegos y el certificado. Y falta
hacerla con lo que se agregó después: Evidencias, la asistencia con su checador, Badges y Cursos, que además abre cuentas a gente de fuera.

**Defensas que trae:**

- Entrada en dos pasos para todos, también en `/admin/`: contraseña y código del celular. Un código sirve una sola
  vez, y tras 10 equivocados en una hora esa cuenta espera.
- Bitácora de entradas, intentos fallidos y cambios.
- Lo que nadie dio, no se puede: toda cuenta y todo grupo nacen sin permisos, y todo módulo nuevo llega apagado.
- Cambiar la contraseña cierra las sesiones que esa cuenta tenga abiertas.
- Con `DOMINIO_ALUMNOS`, la dirección de alumnos y externos contesta solo lo suyo: es una lista de lo permitido, y lo demás es
  404 antes de llegar a la aplicación.
- Los alumnos entran por otra puerta: su cuenta no es un usuario del sistema y no tiene permisos. De su contraseña y de su
  código solo se guarda el hash; el código admite 5 intentos, y cada matrícula, 30 por hora. Nada de lo que contesta la
  entrada dice si una matrícula existe.
- Todo exige sesión, salvo el portal de verificación (código de 12 caracteres no adivinable, con límite de
  consultas). Los permisos y los módulos se revisan en el servidor, no solo en el menú; solo el administrador da permisos o
  cambia la fecha, y solo él o quien tenga «Configurar» cambia los tipos de documento, las vacaciones y quién firma.
- Tokens de 15 min (renovables 8 h); los sin firma o firmados con otra clave se rechazan. Límite de intentos de
  inicio de sesión por minuto: 10 por usuario y 20 por IP (la facultad sale a internet con una sola), y 10 y 10 en
  el formulario de `/admin/login/`;
  `X-Forwarded-For` se ignora salvo que declares `NUM_PROXIES`.
- Archivos: las fotos se validan y se recodifican a JPEG (sin metadatos ni código); los Excel, el XML y los PDF, solo donde se
  suben y con su permiso. Se rechaza lo que no es lo que dice ser, lo enorme y las "bombas" de descompresión. No se ejecuta nada con
  datos del usuario.
- El texto del alumno se escapa en el PDF, que no hace conexiones salientes.
- Cabeceras: `X-Frame-Options: DENY`, `Content-Security-Policy` (solo scripts propios; `DJANGO_CSP=0` la apaga si
  estorbara en algún navegador), `nosniff` y HSTS opcional (`DJANGO_HSTS_SECONDS`).
- Contenedor sin privilegios, dependencias fijadas, la imagen no lleva las herramientas de desarrollo y sin
  `SECRET_KEY` el servidor se niega a arrancar.

**Antes de usarlo de verdad:**

1. Crear el administrador con una contraseña larga (`createsuperuser`; ver «Entrar al sistema»).
2. **HTTPS**: ya viene resuelto en Docker (Caddy emite y renueva el certificado; `DJANGO_HTTPS=1` y `NUM_PROXIES=1`
   los fija el `docker-compose.yml`). Cuando compruebes que funciona, activa `DJANGO_HSTS_SECONDS`.
3. **Solo los puertos 22, 80 y 443 abiertos** (firewall del VPS y `ufw`). La aplicación no publica ningún puerto:
   no le agregues `ports:` (Docker se salta `ufw` con los puertos que publica). Ver la lista completa en
   [docs/despliegue-vps.md](docs/despliegue-vps.md).
4. Mantener actualizados Windows/Linux, Docker y las dependencias (repite la revisión de abajo de vez en cuando).

**Contra ransomware.** El sistema no es la puerta de entrada típica (no sube ni ejecuta archivos); el riesgo
está en el equipo que lo aloja: Escritorio remoto expuesto, contraseñas débiles, phishing, sistema sin parches.
Lo que realmente te salva es el **respaldo**: copia diaria de la base de datos (ver Respaldos) a un disco o USB
que **no quede conectado ni como unidad de red** (3 copias, 2 medios, 1 fuera de línea), y probar de vez en
cuando que se puede restaurar. Además: que el servicio corra con un usuario sin privilegios, activar el
antivirus y el «Acceso controlado a carpetas» de Windows, y no navegar ni leer correo en el servidor.

**Límites conocidos:**

- Sin `SELLO_CLAVE`, el sello de integridad es un SHA-256 sin llave: detecta cambios accidentales, pero quien pueda
  escribir en la base podría recalcularlo. Con ella se agrega un HMAC, solo a lo que se emita desde entonces.
- Los límites de intentos se cuentan por proceso (con 2 *workers*, casi el doble) y se reinician al reiniciar.
- La bitácora no se edita desde el sistema, pero quien entre directo a la base de datos sí podría.
- La clave de la app de códigos se guarda en la base sin cifrar: quien se lleve un respaldo la tiene (la contraseña
  no). Cuida los respaldos.
- La CSP no se pudo probar con el visor de PDF de todos los navegadores: si el PDF no abre, `DJANGO_CSP=0`.

**Repetir la revisión** (las herramientas se instalan aparte, no forman parte del proyecto):

```powershell
python -m venv $env:TEMP\seguridad; & $env:TEMP\seguridad\Scripts\pip install semgrep bandit pip-audit
$env:PYTHONUTF8 = "1"
& $env:TEMP\seguridad\Scripts\semgrep scan --metrics=off --config p/python --config p/django --config p/security-audit --config p/owasp-top-ten --config p/secrets --config p/react --config p/typescript --config p/dockerfile backend frontend/src Dockerfile docker
& $env:TEMP\seguridad\Scripts\bandit -r backend -x */.venv/*,*/tests/*
& $env:TEMP\seguridad\Scripts\pip-audit -r backend/requirements.txt --no-deps --disable-pip
cd frontend; npm audit
```

## Calidad de código

```powershell
cd backend;  .\.venv\Scripts\ruff format .; .\.venv\Scripts\ruff check .   # PEP 8 / PEP 257
cd backend;  .\.venv\Scripts\python manage.py test
cd frontend; npm run lint; npm run format:check; npm test; npm run build
```

GitHub repite todo esto con cada cambio que se sube y cada lunes, y además busca código inseguro (Semgrep), contraseñas en el
historial (Gitleaks) y librerías con vulnerabilidades conocidas (pip-audit, npm audit): `.github/workflows/revision.yml`.

## Respaldos

Con Docker se hacen solos cada día (ver «VPS propio con Docker»); de vez en cuando hay que guardar uno fuera de esa computadora. Sin
Docker, `python manage.py respaldar --carpeta <dónde>` (necesita `pg_dump`). Para cifrarlos con AES-256-CBC (PBKDF2), define
`RESPALDO_CLAVE_CIFRADO` en el entorno y usa `sh docker/respaldar.sh` o `python manage.py respaldar --cifrar` (o `RESPALDO_CIFRAR=1`;
requiere `openssl`, ya incluido en la imagen de Docker). Ver [docs/despliegue-vps.md](docs/despliegue-vps.md#respaldos-obligatorio).
