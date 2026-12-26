# Plan de despliegue

Se avanza una etapa cuando la anterior quedó bien. Hasta la etapa 4 **el sistema de constancias que se usa hoy no se
toca**.

| Etapa | Dónde | Quién | Datos | Se pasa a la siguiente cuando… |
|---|---|---|---|---|
| 1 | Tu laptop | Tú | Inventados | Entraste, emitiste un documento y te gustó cómo se ve |
| 2 (opcional) | Railway | Tú | Inventados | Lo enseñaste a otras personas y ya anotaste los cambios |
| 3 | Hostinger, en un **VPS** | Quien lo va a instalar | Inventados | Abre con candado, respalda y se probó restaurar |
| 4 | Hostinger | Los dos | Reales | — |

La etapa 2 solo hace falta para verlo desde el celular o enseñárselo a alguien que no está contigo.

## Etapa 1. En tu laptop

**Una sola vez:** instala [Docker Desktop](https://www.docker.com/products/docker-desktop/) y ábrelo. Si en Windows pide
activar WSL 2, acepta y reinicia. No hace falta instalar Python, Node ni una base de datos.

1. En GitHub, con tu cuenta: repositorio `saa_fime` → rama **`develop`** → botón **Code** → **Download ZIP**. Descomprímelo.
2. Abre la carpeta que contiene `docker-compose.local.yml`. En Windows: clic derecho en un espacio vacío → «Abrir en
   Terminal».
3. Copia y pega (la primera vez tarda varios minutos, porque descarga todo):

   ```
   docker compose -f docker-compose.local.yml up -d --build
   ```

4. Crea tu usuario. La contraseña lleva 10 caracteres o más y no se ve mientras la escribes; el correo se puede dejar
   vacío:

   ```
   docker compose -f docker-compose.local.yml exec web python manage.py createsuperuser
   ```

5. Abre **http://localhost:8010** y entra. La primera vez muestra un QR: escanéalo con Google Authenticator o Microsoft
   Authenticator y escribe el código de 6 dígitos.

**Qué probar:** Nuevo documento (con un alumno inventado), Reportar una falla, y Configuración → Módulos para apagar y
encender uno.

| Para… | Comando |
|---|---|
| Apagarlo | `docker compose -f docker-compose.local.yml stop` |
| Volver a encenderlo | `docker compose -f docker-compose.local.yml start` |
| Pasar a una versión nueva | Descarga otra vez el ZIP y repite el paso 3 en la carpeta nueva; tus datos siguen ahí |
| **Borrar todo** y empezar de cero | `docker compose -f docker-compose.local.yml down -v` |

| Si pasa esto | Es por esto |
|---|---|
| `cannot connect to the Docker daemon` o `docker_engine` | Docker Desktop está cerrado: ábrelo y espera a que diga que está corriendo |
| `port is already allocated` | Otro programa usa el puerto 8010 o el 55434: ciérralo |
| `no configuration file` o `no such file` | La terminal no está en la carpeta que contiene `docker-compose.local.yml` |
| El código de 6 dígitos no sirve | La hora de la laptop o del celular no está en automático |

Solo se abre desde esa laptop. No choca con el sistema de constancias aunque también lo tengas ahí: usa otros nombres,
otros puertos y otra base de datos.

## Etapa 2 (opcional). En Railway

Se sigue [despliegue-railway.md](despliegue-railway.md) con estas diferencias:

- Es un **proyecto nuevo**, aparte del de constancias.
- En **Settings → Source** elige la rama **`develop`**.
- No pongas `DOMINIO`: usa la dirección `algo.up.railway.app` que da **Generate Domain**.
- Queda en internet, así que **solo datos inventados**: nada de padrón ni de alumnos reales.

## Etapa 3. En Hostinger

**Qué contratar:** un **VPS**. El hosting web normal de Hostinger, el que se usa para páginas, no corre Python: sus planes
Web y Cloud no lo permiten ([Hostinger lo explica aquí](https://support.hostinger.com/en/articles/1583678-is-django-supported-at-hostinger)).
Basta con 2 a 4 GB de memoria, con la plantilla de Ubuntu y Docker.

**Qué darle a quien lo instala:**

- Acceso al repositorio `saa_fime` en GitHub, de solo lectura.
- Esta guía, que trae todos los comandos: [despliegue-vps.md](despliegue-vps.md).
- Acceso al VPS y al DNS de `fimemonclova.edu.mx`, como usuario invitado y no con tu contraseña.
- Un subdominio para la prueba que no sea el que ya usa constancias, por ejemplo `sistema.fimemonclova.edu.mx`.

**Qué no se manda** por WhatsApp ni por correo: contraseñas, el archivo `.env`, respaldos ni el padrón. Las claves se
generan en el servidor mismo y las guardas tú en un gestor de contraseñas.

**Qué pedirle al terminar:** la lista de seguridad del final de la guía, completa, y un respaldo descargado y restaurado de
prueba. Tú creas tu propio administrador; la otra persona no necesita una cuenta dentro del sistema.

## Etapa 4. Empezar a usarlo de verdad

1. Borrar las pruebas y pasar lo que ya hay en constancias: documentos, alumnos y usuarios
   ([cómo se hace](despliegue-vps.md#pasar-los-datos-del-sistema-de-constancias)).
2. Poner a cada persona en su grupo, en Configuración → Usuarios. **Aquí nadie nace con permisos**: hasta que se haga, las
   secretarias entran pero no ven ningún módulo.
3. Mover al VPS el subdominio que usa constancias. **Tiene que ser el mismo**: es la dirección que llevan los QR de los
   documentos ya entregados.
4. Dejar constancias encendido, sin usarlo, hasta comprobar que todo pasó. Después se apaga.

## Los módulos que faltan

No detienen el despliegue: llegan **apagados** y se encienden cuando estén listos. Lo que la UAdeC ya tiene (calificaciones,
servicio social, prácticas, tutorías y el horario del alumno) se queda allá.

| Orden | Módulo | Qué se aprovecha |
|---|---|---|
| Hecho | Trámites (constancias) y Mantenimiento (fallas) | — |
| 1 | Pagos de alumnos | El portal de pagos |
| 2 | Actividades extracurriculares y su reporte avanzado | `sistema-ae` |
| 3 | Mantenimiento: órdenes de trabajo e insumos | El módulo de fallas |
| 4 | Generador de horarios (control escolar) | `sistema-horarios` |
| 5 | Docentes: materias que darán, materiales, academias por calendario y avisos de asistencia | Sale del horario |
| 6 | Cursos en línea y diplomados, y badges | — |
| Aparte | Portal de los alumnos | El portal de pagos |
