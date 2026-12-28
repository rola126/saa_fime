# Poner el sistema en internet con Railway (y Postgres)

> Para solo verlo, con datos inventados, lee antes las diferencias de la etapa 2 en
> [plan-de-despliegue.md](plan-de-despliegue.md).

Guía para desplegar el sistema en [Railway](https://railway.com) con una base **Postgres administrada por
Railway** y abrirlo en un subdominio de la Facultad, p. ej. `tramites.fimemonclova.edu.mx`. La verificación de
documentos vive en el mismo sitio: el QR de cada documento abre
`https://tramites.fimemonclova.edu.mx/verificar/CÓDIGO`.

```
Internet ──► Railway (HTTPS y proxy) ──► servicio «web» (este repositorio, con su Dockerfile)
                                              │  red privada de Railway (no sale a internet)
                                              ▼
                                         servicio «Postgres»  ← la base de datos
```

- **Railway pone el HTTPS** (certificado automático) y el proxy: no se usa Caddy ni el `docker-compose.yml`.
- **No hay volumen que cuidar**: la base de datos está en el servicio Postgres, y la aplicación no guarda nada en su
  disco (el disco del contenedor se borra en cada despliegue). Si por error se despliega sin `DATABASE_URL`, el
  arranque se niega a continuar en vez de usar un archivo que se perdería.
- El sistema usa solo Postgres, también en desarrollo y en la prueba local con Docker.

## Qué necesitas antes de empezar

1. Una cuenta de **Railway** (con GitHub). Revisa su página de precios: al escribir esta guía, el plan Hobby cuesta
   USD 5 al mes e incluye USD 5 de uso, y permite 2 dominios propios por servicio; el plan de prueba solo 1. Con los
   **datos reales de los alumnos**, usa un plan de pago y no el de prueba.
2. El repositorio en GitHub (ya está). Railway despliega de **`main`** (la rama estable): cada vez que se sube algo a
   `main`, se vuelve a desplegar. `develop` no despliega nada.
3. Poder editar el **DNS** de `fimemonclova.edu.mx` (en Hostinger: Dominios → fimemonclova.edu.mx → DNS).
4. La [CLI de Railway](https://docs.railway.com/cli) en tu computadora (para crear el primer administrador y los
   respaldos).

## 1. Crear el proyecto

1. En Railway: **New Project → Deploy from GitHub repo** y elige este repositorio (autoriza la app de Railway en
   GitHub si lo pide). En **Settings → Source** deja la rama **`main`**.
2. Railway detecta el `Dockerfile` (y el `railway.json`, que ya define la ruta de salud `/salud/` y el reinicio
   automático). La primera construcción tarda unos minutos y **fallará con un mensaje que dice que falta
   `DATABASE_URL`**: es lo esperado hasta el paso siguiente.
3. **+ New → Database → Add PostgreSQL**. Aparece un servicio «Postgres» en el mismo proyecto.

## 2. Variables del servicio «web»

En el servicio del repositorio, pestaña **Variables**:

| Variable | Valor |
|---|---|
| `DJANGO_SECRET_KEY` | Cadena larga y aleatoria. Genérala con `python -c "import secrets; print(secrets.token_urlsafe(50))"` y guárdala en tu gestor de contraseñas. |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (así, con las llaves: referencia la base del servicio «Postgres» por su red privada). |
| `DOMINIO` | `tramites.fimemonclova.edu.mx` (sin `https://`). Del dominio salen el host permitido, el origen de formularios y la dirección del QR. |

Nada más es obligatorio. En Railway el sistema ya sabe, sin que lo configures, que está detrás de su proxy (cuenta 1
proxy, lee la IP del visitante de `X-Real-IP`, acepta las comprobaciones de salud y usa HTTPS). Opcionales: los textos
del PDF, el correo, el sello de los documentos (`SELLO_CLAVE`) y la llave de las insignias
(`BADGES_LLAVE_PRIVADA`) (ver `.env.example`) y, al final, `DJANGO_HSTS_SECONDS=31536000`.

Al guardar, Railway vuelve a desplegar. En **Deployments → View logs** debe verse que corren las migraciones y que
gunicorn escucha. El servicio queda «Active» cuando la ruta `/salud/` responde.

## 3. Abrirlo en un dominio

1. Servicio «web» → **Settings → Networking → Generate Domain**: da una dirección `algo.up.railway.app` para probar.
   El sistema la acepta solo.
2. **+ Custom Domain** → `tramites.fimemonclova.edu.mx`. Railway muestra **dos registros DNS** (los dos son
   obligatorios): un **CNAME** (con el destino `xxxx.up.railway.app`) y un **TXT** de verificación.
3. En el DNS del dominio crea esos dos registros tal como Railway los muestra. Si ya existe un registro para
   `tramites` (el del hosting compartido), **bórralo o reemplázalo**: un mismo nombre no puede apuntar a dos
   servidores. `fimemonclova.edu.mx` (el sitio principal) y el correo **no se tocan**.
4. Espera a que Railway lo marque como verificado y emita el certificado (normalmente menos de una hora; la propagación
   del DNS puede tardar más). Abre `https://tramites.fimemonclova.edu.mx`: debe verse la pantalla de «Entrar».

> **Antes de emitir documentos reales, deja ya puesto el dominio definitivo** (`DOMINIO`): el QR de cada documento
> lleva la dirección con que se emitió. Si pruebas con la `up.railway.app`, borra esas pruebas después con
> `railway ssh` → `python manage.py vaciar_documentos --confirmar`.

## 4. La base de datos no debe quedar expuesta

El servicio «Postgres» de Railway puede traer activo un **acceso público** (un «TCP Proxy» y una variable
`DATABASE_PUBLIC_URL`) para conectarse desde tu computadora. **Elimínalo**: servicio Postgres → **Settings →
Networking** → borra el TCP Proxy / dominio público si aparece. Así la base solo se alcanza desde el servicio «web»
por la red privada (`postgres.railway.internal`). Tampoco uses `DATABASE_PUBLIC_URL` en ninguna variable.

## 5. Crear el administrador y los usuarios

La primera vez, en tu computadora (la CLI pide iniciar sesión y registrar una llave SSH):

```powershell
railway login
railway link            # elige el proyecto y el servicio «web»
railway ssh             # abre una terminal DENTRO del servicio
```

Y ya dentro:

```bash
python manage.py createsuperuser      # usuario y contraseña (10+ caracteres), se escribe sin mostrarse
exit
```

Entra al sistema con ese usuario. Los demás (secretarias, otros administradores) se crean en
**Administración → Usuarios → Nuevo usuario**. El padrón de estudiantes se sube desde **Administración → Alumnos** con
el navegador: **nunca** en GitHub.

## 6. Probar la verificación pública

1. Emite un documento de prueba.
2. Abre el enlace del QR desde un celular con datos móviles (sin haber entrado al sistema): «vigente» con los datos.
3. Cancela el documento y ábrelo de nuevo: «cancelado».
4. Borra las pruebas antes de abrirlo a las secretarias: `railway ssh` → `python manage.py vaciar_documentos` (muestra lo
   que borraría) y luego con `--confirmar`.

## Respaldos (obligatorio)

Todo —documentos, PDF, usuarios, padrón— está en la base Postgres. El respaldo diario que hace solo el sistema **aquí no cuenta**:
se queda en el contenedor, que se borra en cada despliegue. Tres capas:

1. **Los respaldos de Railway para volúmenes/bases**: en el servicio Postgres, pestaña **Backups**, si tu plan los
   incluye (según su documentación y comentarios de usuarios, son de planes de pago superiores; confírmalo en tu
   cuenta). Son una red de seguridad, pero viven en Railway.
2. **Un respaldo propio, fuera de Railway** (lo que cuenta). Hazlo antes de cada actualización y al menos una vez a
   la semana. `manage.py respaldar` hace un volcado (`pg_dump`) y comprueba que se pueda leer:

   ```powershell
   railway ssh -- python manage.py respaldar --carpeta /tmp/respaldos
   ```

   La última línea que imprime es la ruta del archivo (`/tmp/respaldos/db-AAAAMMDD-HHMMSS.dump`). Para bajarlo a tu
   computadora, la CLI usa `scp` con el dominio del servicio como usuario (el `*.up.railway.app`, o su «Service
   Instance ID» si no tiene):

   ```powershell
   scp "algo.up.railway.app@ssh.railway.com:/tmp/respaldos/db-AAAAMMDD-HHMMSS.dump" .
   ```

   El archivo del contenedor se borra en el siguiente despliegue; el que bajaste es el respaldo. Guárdalo **cifrado o
   bajo llave** y fuera de línea: tiene datos personales de alumnos. Nunca en GitHub, en una carpeta compartida o
   sincronizada.
3. **Probar que se puede restaurar** (una vez, antes de abrirlo en serio, y de vez en cuando): sube el archivo y
   restáuralo en la base de pruebas, no en la real:

   ```bash
   pg_restore --clean --if-exists --no-owner --dbname "$DATABASE_URL" /tmp/db-AAAAMMDD-HHMMSS.dump
   ```

   La imagen trae `pg_dump`/`pg_restore` **versión 17**: sirven con servidores Postgres 17 o anteriores. Si `pg_dump`
   se queja de «server version mismatch», el Postgres de Railway es más nuevo que el cliente: avísalo y se actualiza el
   `Dockerfile`. Si el servidor es de una versión menor a la 17, `pg_restore` muestra un aviso inofensivo
   (`unrecognized configuration parameter "transaction_timeout"`, «errors ignored on restore: 1»): los datos sí se
   restauran. En las pruebas de esta guía se restauró un respaldo completo (documentos, PDF y usuarios) así.

## Actualizar a una versión nueva

1. Haz un respaldo (arriba).
2. Sube el cambio a `main` (hoy se hace a pedido: se prueba en `develop` y se pasa a `main`).
3. Railway construye y despliega solo; las migraciones corren al arrancar. Railway no reemplaza el servicio hasta que
   `/salud/` responde.

## Si algo falla

| Síntoma | Causa probable |
|---|---|
| El despliegue falla: «falta DATABASE_URL» | Falta la variable `DATABASE_URL = ${{Postgres.DATABASE_URL}}` en el servicio «web». |
| El despliegue falla en `healthcheck` | Mira los logs: casi siempre es `DJANGO_SECRET_KEY` faltante o un error al migrar. |
| «400 Bad Request» al abrir | Entras con un nombre que no es `DOMINIO` ni el `*.up.railway.app` del servicio. |
| «403 CSRF» en `/admin/` | `DOMINIO` mal escrito (con `https://` o con barra final) o distinto del dominio con que entras. |
| «Demasiados intentos» para todo el mundo | Los límites ven a todos como una sola IP: revisa que el servicio corra en Railway (existe `RAILWAY_ENVIRONMENT`) o define `CLIENT_IP_HEADER=X-Real-IP`. Los contadores se comparten entre los procesos del servicio y se reinician al redesplegar. |
| El dominio propio no valida | Falta uno de los dos registros (CNAME y TXT), o el CNAME choca con otro registro de `tramites`. |

## Lista de seguridad antes de abrirlo a todos

- [ ] `DJANGO_SECRET_KEY` larga y aleatoria, solo en las variables de Railway.
- [ ] Postgres **sin** acceso público (paso 4) y sin `DATABASE_PUBLIC_URL` en ninguna variable.
- [ ] `DOMINIO` definitivo puesto **antes** de emitir documentos reales.
- [ ] Administrador con contraseña larga; las secretarias, **sin** la casilla «Administrador».
- [ ] Dos administradores, cada uno con su app de códigos: si uno pierde el celular, el otro se la quita.
- [ ] Respaldo propio hecho, bajado y **restauración probada**.
- [ ] Verificación probada desde un celular con datos móviles.
- [ ] `DJANGO_HSTS_SECONDS=31536000` activado tras comprobar que HTTPS funciona.
- [ ] El padrón real solo se subió desde el navegador (nada de datos reales en GitHub).
- [ ] Decidido y anotado en qué región de Railway viven los datos de los alumnos (aviso de privacidad).
