# Generador de Constancias FIME

Sistema local para que las secretarias emitan constancias y otros documentos en PDF con sello
digital verificable, control de pago (pagado / no pagado / beca) y sincronización con la web de
la FIME.

```
backend/    API REST (Django + Django REST Framework + JWT)
frontend/   SPA responsiva (React + TypeScript + Vite)
```

## Puesta en marcha (desarrollo, Windows)

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
$env:DJANGO_DEBUG = "1"
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py generar_llaves
.\.venv\Scripts\python manage.py cargar_inicial --admin-user admin --admin-password <CONTRASEÑA-LARGA>
.\.venv\Scripts\python manage.py runserver 8000
```

### Frontend

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173  (redirige /api al backend)
```

## Modo desarrollo SIN login (temporal)

Mientras no haya usuarios, el sistema puede abrir directo como **administrador**, sin pantalla de
login (ni para `/admin/`). Se arranca todo con:

```powershell
.\dev.ps1        # backend :8000 + frontend :5173, con DJANGO_DEBUG=1 y AUTH_DISABLED=1
```

Salvaguardas: solo funciona con `DJANGO_DEBUG=1` (con `DEBUG=0` el sistema **se niega a arrancar** si
`AUTH_DISABLED=1`) y solo para conexiones desde la misma computadora; desde otra máquina de la red se
siguen pidiendo credenciales. El usuario `administrador` se crea solo y no tiene contraseña. Para
activar el login real basta con no definir `AUTH_DISABLED` (los documentos ya emitidos quedan a nombre
de `administrador`).

## Carreras, documentos y campos (se administran en `/admin/`)

- **Carreras y planes de estudios**: la secretaria elige la carrera (se muestra con sus siglas) y su
  **plan**; la duración en semestres sale del plan (p. ej. IME: plan 966 de 10 semestres, plan A05 de 9) y
  el campo de semestre ofrece «1 de N … N de N». Un plan que ya no recibe alumnos nuevos se deja
  **activo mientras haya alumnos en curso**; cuando ya no tenga, se marca **inactivo** en
  `/admin/` → Planes de estudios (casilla «Activo» o la acción «Marcar como inactivos»). Un plan inactivo
  deja de ofrecerse, pero los documentos ya emitidos no cambian. Si hay que expedir algo a un alumno de un
  plan inactivo (p. ej. una constancia de terminación años después), se reactiva temporalmente.
- **Tipos de documento**: cada uno tiene su texto y sus **campos propios** (texto, párrafo, fecha, número,
  año, lista de opciones, semestre), con clave, etiqueta y si es obligatorio. Constancia de Estudios:
  periodo, semestre, regular/irregular y periodos vacacionales (opcional). Terminación: fecha de egreso,
  generación (año en que concluyó) y promedio.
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
- **Validación documental**: el PDF no lleva firma; una tarjeta con QR, folio, huella SHA-256 y URL permite
  comprobar su autenticidad.
- **Membrete y pie**: igual que el Word oficial (medidas tomadas del encabezado/pie del `.docx`): logo UAdeC
  y logo FIME, franja azul `#3251AC` bajo el encabezado y, en el pie, franja azul + franja dorada `#BF9B4C`
  con la dirección (`PIE_DIRECCION`) en Arial 10 pt.
- **Cuerpo (diseño premium)**: fecha a la derecha, título en Times con el folio al costado y filete dorado,
  nombre del interesado destacado, ficha de datos académicos, receso vacacional opcional y, tras
  «ATENTAMENTE», el lema «En el bien fincamos el saber» (variable `LEMA`; vacía = sin lema). Los documentos son
  **digitales: no llevan renglón ni espacio de firma**; bajo el lema solo van el nombre y cargo de quien expide
  (`FIRMANTE_NOMBRE`, `FIRMANTE_CARGO`, que incluye la **Unidad Norte**, variable `UNIDAD`).
- **Validación al emitir**: el nombre y los campos solo admiten caracteres que el PDF dibuja (letras con
  acentos, ñ, ü… pero no `Ł`, `Ő`, etc.; se avisa en lugar de imprimir un recuadro negro). Si el texto no cabe
  en una hoja, el documento **no se emite** ni gasta folio. El folio usa el año de la hora local.
- **Fecha de expedición**: es la de hoy; solo el administrador puede cambiarla (nunca a una fecha futura).
- `python manage.py cargar_inicial --actualizar` restaura las plantillas iniciales (pierde ediciones); con
  `.\dev.ps1 -ActualizarPlantillas` se hace al arrancar. **Ojo**: el PDF se dibuja con la plantilla vigente, así
  que cambiar una plantilla cambia también la redacción con que se descargan los documentos ya emitidos.

## Roles

- **Administrador** (`is_staff`): ve todos los documentos, cancela, y crea usuarios y plantillas en
  `/admin/`.
- **Secretaria** (usuario sin `is_staff`): emite y consulta solo sus documentos.
- Los documentos emitidos **no se editan ni se borran**: se cancelan. Solo el control de pago es editable.

## API (resumen)

| Método y ruta | Descripción |
|---|---|
| `POST /api/auth/login/`, `/api/auth/refresh/` | JWT (acceso 15 min, renovación 8 h) |
| `GET /api/auth/yo/` | Usuario actual y rol |
| `GET/POST /api/documentos/` | Listar (filtros `q`, `estado_pago`, paginado) / emitir |
| `GET/PATCH /api/documentos/{folio}/` | Detalle / actualizar pago |
| `POST /api/documentos/{folio}/cancelar/` | Cancelar (solo admin) |
| `GET /api/documentos/{folio}/pdf/` | PDF firmado |
| `GET /api/tipos/`, `GET /api/carreras/`, `GET /api/alumnos/{matricula}/` | Catálogos de apoyo (tipos con sus campos; carreras con su duración) |
| `GET /api/verificar/{folio}/` | **Pública**: validez del documento, sin datos sensibles |

## Configuración (variables de entorno del backend)

| Variable | Uso |
|---|---|
| `DJANGO_SECRET_KEY` | **Obligatoria** si `DJANGO_DEBUG` no es `1` |
| `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_HTTPS` | Modo y red |
| `AUTH_DISABLED` | `1` = modo sin login (solo con `DJANGO_DEBUG=1`; ver arriba) |
| `CORS_ALLOWED_ORIGINS` | Origen(es) del frontend, si se sirve desde otro dominio |
| `DJANGO_DB_PATH`, `KEYS_DIR` | Ubicación de la base de datos y de las llaves |
| `UNIDAD`, `LEMA`, `FIRMANTE_NOMBRE`, `FIRMANTE_CARGO`, `INSTITUCION`, `DEPENDENCIA`, `CIUDAD`, `PIE_DIRECCION` | Textos del PDF (por defecto: UAdeC, FIME Unidad Norte, Monclova) |
| `LOGO_PATH`, `LOGO_FACULTAD_PATH` | Logos del membrete (por defecto `backend/assets/logo_uadec.png` y `logo_fime.png`) |
| `VERIFY_BASE_URL` | URL base que lleva el QR (p. ej. `https://www.uadec.mx/fime-un/verificar`) |
| `FIME_SYNC_URL`, `FIME_SYNC_SECRET` | Endpoint receptor en la web de la FIME y secreto HMAC |

Frontend: `VITE_API_URL` (opcional; por defecto `/api`).

## Firma electrónica

Cada documento guarda una huella SHA-256 y una firma **Ed25519** de sus datos inmutables (folio,
tipo, matrícula, nombre, periodo, fecha). La llave privada está en `backend/keys/private.pem`
(**respáldala; no se sube a git**). Si cambia cualquier dato, la verificación falla. El QR del PDF
abre `VERIFY_BASE_URL/<folio>`.

## Sincronización con la web de la FIME (push)

`python manage.py sincronizar_web` envía por HTTPS un JSON con los documentos nuevos o cancelados;
programarlo con el Programador de tareas de Windows (p. ej. cada 10 min). Si falla, se reintenta.

```
POST <FIME_SYNC_URL>
X-FIME-Signature: HMAC-SHA256(cuerpo, FIME_SYNC_SECRET) en hex
{"documentos":[{"folio","tipo","fecha","nombre_parcial","huella","sello","cancelado"}]}
```

No se envían calificaciones, montos ni estado de pago.

## Calidad de código

```powershell
cd backend;  .\.venv\Scripts\ruff format .; .\.venv\Scripts\ruff check .   # PEP 8 / PEP 257
cd backend;  .\.venv\Scripts\python manage.py test constancias
cd frontend; npm run lint; npm run format:check; npm test; npm run build
```

## Respaldos

Programar copias periódicas de `backend/db.sqlite3` y `backend/keys/`.
