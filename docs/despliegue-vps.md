# Poner el sistema en internet (VPS con Docker)

Guía para instalar el sistema en un **VPS** (por ejemplo de Hostinger) y abrirlo en un subdominio de la
Facultad, p. ej. `tramites.fimemonclova.edu.mx`. La verificación de documentos vive en el mismo sitio:
el QR de cada documento abre `https://tramites.fimemonclova.edu.mx/verificar/CÓDIGO`.

```
Internet ──► Caddy (puertos 80 y 443, HTTPS automático) ──► aplicación (Django + React) ──► base de datos (Postgres)
                                                              sin puerto público              en un volumen de Docker
```

- **Solo Caddy escucha en internet.** Ni la aplicación ni la base de datos publican puertos: desde fuera no se
  puede alcanzar Postgres.
- El certificado HTTPS (Let's Encrypt) lo pide y lo renueva Caddy solo.
- Hostinger **no** da soporte técnico en un VPS: las actualizaciones y los respaldos son responsabilidad nuestra
  (esta guía los cubre).

## Qué necesitas antes de empezar

1. Un **VPS** contratado (el dueño de la cuenta de Hostinger debe contratarlo). Con 1 vCPU y 2–4 GB de RAM sobra.
   Al crearlo elige la plantilla **Ubuntu 24.04 con Docker** (así ya viene Docker y Docker Compose).
2. La **IP pública** del VPS (aparece en su panel).
3. Poder editar el **DNS** del dominio `fimemonclova.edu.mx`.
4. El repositorio del sistema. Si es privado, en el servidor usa una *deploy key* de solo lectura; **nunca
   escribas tu contraseña de GitHub en el servidor**.

## 1. Apuntar el subdominio al VPS (DNS)

En el panel donde se administra el DNS del dominio (en Hostinger: **Dominios → fimemonclova.edu.mx → DNS**):

| Tipo | Nombre | Apunta a | TTL |
|---|---|---|---|
| `A` | `tramites` | la IP del VPS | 300 |
| `A` | `alumnos` | la IP del VPS | 300 |

`tramites` es la entrada del personal y `alumnos`, la de alumnos y externos: es el mismo sistema.

- Si ya existe un registro para `tramites` (el del hosting compartido), **reemplázalo**: un mismo nombre no puede
  apuntar a dos servidores. El sitio principal `fimemonclova.edu.mx` y el correo **no se tocan**.
- Si el DNS lo administra otra institución, pídeles ese registro `A`.
- Comprueba que ya apunta bien (puede tardar unos minutos): `nslookup tramites.fimemonclova.edu.mx` debe
  devolver la IP del VPS. **Sin esto, Caddy no puede obtener el certificado.**

## 2. Preparar el servidor

Entra por SSH (`ssh root@IP-DEL-VPS`; Hostinger también ofrece una terminal en su panel) y:

```bash
apt update && apt -y upgrade
apt -y install ufw unattended-upgrades fail2ban

# Firewall: solo SSH, web y HTTPS.
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable
```

- Si el panel del VPS tiene su propio firewall, deja abiertos solo **22, 80 y 443**.
- **No abras el puerto 8000**: la aplicación no debe alcanzarse sin pasar por Caddy. Ojo: Docker se salta
  `ufw` con los puertos que publica, así que **nunca agregues `ports:` al servicio `web`** del
  `docker-compose.yml`; la protección es que ese servicio no publica nada.
- Recomendado: entrar por **llave SSH** en vez de contraseña y desactivar la contraseña
  (`PasswordAuthentication no` en `/etc/ssh/sshd_config`). `fail2ban` frena los intentos repetidos por SSH.

## 3. Descargar el sistema

```bash
git clone https://github.com/rola126/saa_fime.git
cd saa_fime
git checkout develop     # `main` es una copia que solo se actualiza a pedido
```

## 4. Configurar (`.env`)

```bash
cp .env.example .env
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_urlsafe(50))"   # copia el resultado
nano .env
chmod 600 .env
```

En `.env` pon:

- `DJANGO_SECRET_KEY=` la cadena que generaste (obligatoria; guárdala también en tu gestor de contraseñas).
- `DOMINIO=tramites.fimemonclova.edu.mx` (sin `https://`).
- `DOMINIO_ALUMNOS=alumnos.fimemonclova.edu.mx`: la dirección de alumnos y externos, distinta de `DOMINIO` y también apuntada
  a este servidor (paso 1). Ahí no existe la entrada del personal. Sin ella, todo va en `DOMINIO`.
- `POSTGRES_PASSWORD=` otra cadena larga, solo letras y números (es la clave de la base).
- `SELLO_CLAVE=` *(opcional, recomendado antes de emitir documentos oficiales)* otra cadena aleatoria larga para sellar con HMAC-SHA256 los datos y el PDF de cada documento emitido. Guárdala en tu gestor de contraseñas: si se pierde o se cambia, los documentos emitidos con la clave anterior aparecerán como alterados al verificarse.
- `BADGES_LLAVE_PRIVADA=` *(solo si se van a dar insignias)*: la llave con que se firman. Ya con el sistema arriba, genérala con
  `docker compose exec web python manage.py generar_llave_badges`, guárdala también en tu gestor de contraseñas y vuelve a arrancar
  (paso 5) antes de dar la primera.

De `DOMINIO` salen solos el certificado, los hosts permitidos y la dirección del QR. Los textos del PDF y el
correo son opcionales (ver los comentarios de `.env.example`).

## 5. Arrancar

```bash
docker compose up -d --build --wait   # espera a que la base quede lista
docker compose ps                  # los tres servicios deben estar «running»
docker compose logs -f caddy       # debe decir que obtuvo el certificado; Ctrl+C para salir
```

Abre `https://tramites.fimemonclova.edu.mx`: debe mostrar la pantalla de «Entrar» con el candado.
`http://…` redirige solo a `https://…`.

## 6. Crear el administrador y los usuarios

```bash
docker compose exec web python manage.py createsuperuser      # pide usuario y contraseña (10+ caracteres)
```

Entra al sistema con ese usuario. Los demás usuarios (secretarias, otros administradores) se crean en
**Administración → Usuarios → Nuevo usuario**. El padrón de estudiantes se sube desde **Administración → Alumnos**
con el navegador: **nunca** lo subas a GitHub ni lo copies al repositorio.

## 7. Probar la verificación pública

1. Emite un documento de prueba.
2. Abre el enlace del QR (o `https://tramites.fimemonclova.edu.mx/verificar/CÓDIGO`) **desde un celular con
   datos móviles**, sin haber entrado al sistema: debe mostrar «vigente» con los datos del documento.
3. Cancela ese documento y vuelve a abrir el enlace: debe mostrar «cancelado».
4. Si el servidor ya tenía documentos de prueba antes de abrirlo al público, bórralos antes con
   `docker compose exec web python manage.py vaciar_documentos` (muestra lo que borraría) y luego
   `… vaciar_documentos --confirmar`. Los QR de documentos emitidos con otra dirección dejan de validar.

## 8. Cuando todo funcione: HSTS

En `.env` descomenta `DJANGO_HSTS_SECONDS=31536000` y aplica con `docker compose up -d`. Así los navegadores
exigen HTTPS siempre. Es difícil de deshacer, por eso se activa al final.

## Respaldos (obligatorio)

Todo —documentos, PDF, usuarios, padrón— está en la base Postgres. El sistema **se respalda solo**, sin programar nada: uno
cada día, después de la medianoche, y otro antes de cada versión que cambie la base. Verifica que se puedan leer y borra los de más de
14 días. En Inicio, el administrador ve cuántos días van sin respaldo; si falló, el motivo está en la Bitácora. Para verlos:

```bash
docker compose exec web ls -lhR /respaldos
```

**Un respaldo que vive solo en el servidor no sirve si el servidor se pierde.** Cada semana, saca uno a la carpeta `respaldo` (si
defines `RESPALDO_CLAVE_CIFRADO`, sale ya cifrado como `.dump.enc` con AES-256 y se borra la copia sin cifrar):

```bash
RESPALDO_CLAVE_CIFRADO='tu-clave-larga-guardada-en-gestor' sh docker/respaldar.sh
```

Y descárgalo a una computadora o disco que no esté siempre conectado:

```powershell
scp "root@IP-DEL-VPS:/root/saa_fime/respaldo/db-*.dump*" .
```

Guarda la clave en un gestor de contraseñas (por separado del respaldo): sin ella **no se puede restaurar**.

Además, activa las copias del propio VPS en el panel de Hostinger si el plan las ofrece. Los respaldos tienen
**datos personales de alumnos**: guárdalos cifrados o bajo llave, nunca en una carpeta compartida o sincronizada
ni en GitHub. Prueba de vez en cuando que se pueden restaurar. **Borra lo que haya ahora** y deja el sistema como estaba ese día:

Para usar uno de los que se hicieron solos, primero se saca a la carpeta `respaldo`:

```bash
docker compose cp web:/respaldos/. respaldo
```

Y se restaura (si está cifrado `.dump.enc`, primero se descifra con `openssl`):

```bash
docker compose stop web
docker compose exec -T db dropdb -U constancias --force constancias
docker compose exec -T db createdb -U constancias constancias
docker compose exec -T db pg_restore -U constancias -d constancias --no-owner --exit-on-error < respaldo/db-AAAAMMDD-HHMMSS.dump
docker compose up -d --wait
```

Si la copia es `.dump.enc`:

```bash
openssl enc -d -aes-256-cbc -pbkdf2 -in respaldo/db-AAAAMMDD-HHMMSS.dump.enc -pass env:RESPALDO_CLAVE_CIFRADO \
  | docker compose exec -T db pg_restore -U constancias -d constancias --no-owner --exit-on-error
```

La base se hace de nuevo a propósito: si el sistema se actualizó después del respaldo, encima de la que ya existe quedarían tablas
de más y no arrancaría.

### Usarlo en paralelo con lo de siempre

En enero de 2027 el sistema se prueba al mismo tiempo que se cobra como siempre, con pagos de verdad: lo que se haga **no se borra**.
La cuota se carga a **todos** los activos, así que también hay que anotar a quien pague por el otro camino; si no, la seguirá debiendo
el ciclo que sigue y no podrá pedir otros servicios. Caja lo hace en Pagos → «Los que ya pagaron sin avisar aquí».

Antes de empezar, un respaldo aparte, por si algo sale mal en los primeros días (en `respaldo` se borran los de más de 14 días):

```bash
sh docker/respaldar.sh ~/antes-de-la-prueba
```

## Pasar los datos del sistema de constancias

Los documentos, alumnos y usuarios de constancias caben tal cual en este sistema, que agrega solo lo que falta. **Borra lo
que haya en la base nueva**, por eso se hace antes de empezar a usarla. Saca un respaldo de constancias (`db-….dump`),
cópialo al servidor y, en la carpeta del sistema:

```bash
sh docker/respaldar.sh                   # por si acaso
docker compose stop web
docker compose exec -T db dropdb -U constancias --force constancias
docker compose exec -T db createdb -U constancias constancias
docker compose exec -T db pg_restore -U constancias -d constancias --no-owner --exit-on-error < db-AAAAMMDD-HHMMSS.dump
docker compose up -d --wait
```

- La base tiene que quedar **vacía** antes de restaurar: encima de la que ya existe, falla.
- Las contraseñas siguen siendo las mismas. Cada quien configura su app de códigos al entrar.
- Los administradores entran a todo. Los demás **no ven nada** hasta que se les agregue a un grupo.
- Si `pg_restore` dice `unsupported version`, el respaldo se hizo con un Postgres más nuevo que el 17: hay que subir la
  versión en `docker-compose.yml` antes de crear la base.

## Actualizar a una versión nueva

```bash
cd saa_fime
sh docker/respaldar.sh                   # una copia a la mano; si cambia la base, el sistema saca otra solo
git pull
docker compose up -d --build             # las migraciones corren solas al arrancar
```

## Si algo falla

| Síntoma | Causa probable |
|---|---|
| El navegador dice «conexión no segura» o no abre | El DNS aún no apunta al VPS, o los puertos 80/443 están cerrados (firewall del VPS). Revisa `docker compose logs caddy`. |
| «400 Bad Request» | Entraste con un nombre distinto a `DOMINIO` (por ejemplo por la IP). Usa siempre el subdominio. |
| «403 CSRF» al entrar a `/admin/` | `DOMINIO` mal escrito en `.env`, o con `http://` / barra final. Corrígelo y `docker compose up -d`. |
| «Demasiados intentos» | Se pasó del límite de intentos de contraseña (10 por minuto). Espera un minuto. |
| La aplicación no arranca | `docker compose logs web`. Lo más común: falta `DJANGO_SECRET_KEY` en `.env`. |

## Lista de seguridad antes de abrirlo a todos

- [ ] `DJANGO_SECRET_KEY` larga y aleatoria; `.env` con permisos `600` y fuera de git.
- [ ] Solo los puertos 22, 80 y 443 abiertos; SSH por llave.
- [ ] Administrador con contraseña larga; las secretarias, **sin** la casilla «Administrador».
- [ ] Dos administradores, cada uno con su app de códigos: si uno pierde el celular, el otro se la quita.
- [ ] En Inicio, «Días sin respaldo» en 0, **y** una copia semanal fuera del servidor.
- [ ] HSTS activado tras comprobar que HTTPS funciona.
- [ ] Probada la verificación desde un celular con datos móviles.
- [ ] El padrón real solo se subió desde el navegador (nada de datos reales en GitHub).
- [ ] Actualizaciones del sistema operativo automáticas (`unattended-upgrades`) y, de vez en cuando,
      `docker compose pull caddy && docker compose up -d --build` para actualizar también el proxy.
