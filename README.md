# Generador de Constancias FIME

Sistema local (Django) para que las secretarias emitan constancias y otros documentos en PDF,
con sello digital verificable, control de pago (pagado / no pagado / beca) y sincronización
con la web de la FIME.

## Instalación (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py generar_llaves
.\.venv\Scripts\python manage.py cargar_inicial --admin-user admin --admin-password <CONTRASEÑA>
.\.venv\Scripts\python manage.py runserver 0.0.0.0:8000
```

- **Administrador** = usuario con `is_staff` (superusuario). Ve todos los documentos, cancela, crea
  usuarios y plantillas en `/admin/`.
- **Secretarias** = usuarios normales (se crean en `/admin/` sin marcar "Es staff"). Solo ven los
  documentos que ellas emitieron.
- Los documentos emitidos **no se editan ni borran**: se cancelan (queda historial). Solo el control de
  pago es editable.

## Configuración (variables de entorno)

| Variable | Uso |
|---|---|
| `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS` | Obligatorias en producción |
| `FIRMANTE_NOMBRE`, `FIRMANTE_CARGO`, `INSTITUCION`, `DEPENDENCIA` | Encabezado y firmante del PDF |
| `VERIFY_BASE_URL` | URL base que lleva el QR, p. ej. `https://fime.uanl.mx/verificar` |
| `FIME_SYNC_URL`, `FIME_SYNC_SECRET` | Endpoint receptor en la web de la FIME y secreto HMAC compartido |

## Firma electrónica

Cada documento guarda una huella SHA-256 y una firma **Ed25519** de sus datos inmutables (folio, tipo,
matrícula, nombre, periodo, fecha). La llave privada vive en `keys/private.pem` (**respáldala; no se
sube a git**). Si cambia cualquier dato, la verificación falla. El QR del PDF abre `VERIFY_BASE_URL/<folio>`.

## Sincronización con la web de la FIME (push)

`python manage.py sincronizar_web` envía por HTTPS un JSON con los documentos nuevos o cancelados.
Programarlo con el Programador de tareas de Windows (p. ej. cada 10 min). Si falla, se reintenta solo.

```
POST <FIME_SYNC_URL>
X-FIME-Signature: HMAC-SHA256(cuerpo, FIME_SYNC_SECRET) en hex
{"documentos":[{"folio","tipo","fecha","nombre_parcial","huella","sello","cancelado"}]}
```

La web debe validar la cabecera HMAC, guardar/actualizar por `folio` y servir la página de
verificación. **No se envían** calificaciones, montos ni estado de pago. Para verificar la firma en
la web también basta con publicar `keys/public.pem`.

## Pruebas

```powershell
.\.venv\Scripts\python manage.py test constancias
```
