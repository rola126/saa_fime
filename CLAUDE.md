# Sistema FIME: en qué vamos y cómo se trabaja

Sistema interno de la FIME Unidad Norte (UAdeC, Monclova): un solo sistema y un solo usuario para todos los procesos de la
facultad que la UAdeC no tiene ya resueltos. Lee esto primero y **actualiza «En qué vamos» al terminar cada trabajo**.

## En qué vamos (28 de diciembre de 2026)

- **Cómo quiere seguir** (27 de diciembre de 2026): no está revisando paso por paso. Pidió **avanzar y dejarle un manual** de qué hace
  cada sección y cómo se usa; si algo no le gusta, pide cambios. El manual está en el sistema (`/manual`, textos en
  `frontend/src/manual.ts`): **se actualiza con cada cambio de una pantalla**.
- **Siempre un plan** (27 de diciembre de 2026): quiere el plan de todos los módulos, los que hay, los que faltan y los que se proponen
  para mejorar la FIME, documentado para saber dónde continuar. Está al principio de `docs/plan-de-modulos.md`: **se pone al día al
  terminar cada trabajo**, y al cerrar se le da y se ve con ella en qué seguir. Lo que se propone no se hace hasta que lo elija.
  Las fechas del plan son para la Facultad: programar no espera a enero («se puede avanzar ya», dijo ese día).
- **Enero de 2027 es una prueba en paralelo, no el arranque** (27 de diciembre de 2026): con pagos de alumnos **de verdad**, al mismo
  tiempo que se cobra como siempre. Nada de eso se borra. Quiere que funcione como está, pero es muy pronto para capacitar gente. A quien
  pague por el camino de siempre, caja lo anota con un Excel que ya trae a los que deben (Pagos, `backend/pagos/pagados.py`).

- **Hecho:** el cascarón (inicio, menú por módulos, usuarios, grupos, permisos, bitácora, entrada en dos pasos), Trámites y
  Mantenimiento (fallas).
- **Se sigue como en desarrollo** (27 de diciembre de 2026: «Olvida la HP»): ningún plan ni ninguna decisión depende de esa computadora,
  donde lo prueba (`docker-compose.yml` con `DOMINIO` = la IP y una tarea de `cron` que baja `develop` cada minuto).
- **Respaldos:** el sistema se respalda solo, cada día y antes de cada versión que cambie la base (`docker/entrypoint.sh`, volumen
  `respaldos`, 14 días). El administrador ve en Inicio los días que van sin respaldo. Ya soporta cifrado AES-256-CBC con PBKDF2
  (`RESPALDO_CLAVE_CIFRADO` en `docker/respaldar.sh` y `python manage.py respaldar --cifrar` / `RESPALDO_CIFRAR=1`), comprobando
  el descifrado antes de borrar el archivo plano. Falta definir quién guarda la clave y adónde se saca la copia fuera del servidor.
- **La carrera de los alumnos** no viene en el padrón: la ponen o corrigen en Alumnos, a uno o a varios juntos, el administrador y quien tenga
  `lleva_alumnos`: los grupos «Control Escolar» y «Secretaría Académica» (lo pidió el 28 de diciembre de 2026: «son los buenos»), que
  también cambian si es activo, egresado o baja; el padrón solo lo sube el administrador. Sin la carrera, las fichas de la cuota y las hojas de códigos no salen por carrera.
- Si se recarga la página mientras el servidor reinicia, la sesión se conserva y sale un aviso para reintentar.
- **Trámites** ya se pulió, paso a paso y directo en `develop`: permisos por pestaña,
  «Configurar» sin ser administrador, quitar a una persona lo que da su grupo, la búsqueda y los filtros de Documentos, ver
  la hoja antes de generar, de un documento cancelado hacer otro sin volver a capturar, avisar (sin impedirlo) si el alumno
  ya tiene uno igual de los últimos 30 días, y el permiso de caja para registrar pagos de otros.
- **Ahora, lo más urgente:** los cobros del semestre, para probarlos en enero – junio 2027. Hecho «Adeudos» (dentro de Pagos, `/adeudos`):
  lo que debe cada alumno de cada **ciclo** (no por el semestre en que va: hay quien repite): cuota interna de 400
  pesos, exámenes especiales (así se llaman, no «quinta oportunidad»), reingresos, bajas y lo que debían de antes, cargado a todos los activos de una vez, a uno o desde
  Excel. La cuota la pagan todos: se carga sola al empezar enero y agosto, se le quita a quien ya no es alumno o pide su baja, **solo el
  administrador la condona**, y si no la pagan en los días que pone el **secretario administrativo** no se les da otro servicio. Un Excel dice qué ciclos ha pagado cada quien. La secretaria le hace su ficha, o el alumno
  en su página; al validarla queda pagado solo. Quien no debe va «al corriente», pero solo si ya se revisó lo de antes. Los
  precios los ponen el administrador y, con su permiso aparte, el secretario administrativo en «Conceptos y precios», que propone los que faltan; son fijos hasta que la Universidad avisa que subieron. La cuota se paga
  siempre completa; lo demás, en **parcialidades** si se marca en su concepto: como en Dolibarr, se registran pagos hasta cubrir lo que
  debe cada persona, y se descuenta lo que de verdad depositó. Falta que diga si también los externos. Ya lo probó y pidió seguir mejorándolo: un examen se
  carga de una vez a los de una lista de matrículas, lo que se cargó mal a varios **se deshace de una vez** (en una semana, sin tocar a quien ya tiene ficha), las fichas de la cuota se **imprimen juntas por
  carrera**, para repartirlas, y sirven todo su plazo, no 72 horas, y caja valida
  **varios pagos juntos**, comparando cada uno con su ticket (el alumno dice al avisar qué día pagó). Hecho también el **estado de cuenta** en PDF, la **constancia de no adeudo** (se vende, solo a
  egresados que no deben nada) y la de **estudios parciales** (solo a quien causó baja): ya aprobó sus textos; falta que las encienda y ponga
  sus precios. Y **bajas y reingresos**: al subir el padrón, Adeudos avisa a quién falta cobrárselo y deja la lista puesta; no se cobra solo. **Lo demás espera a que esto quede.**
- El módulo de **Pagos** (`docs/plan-de-modulos.md`, sección 1), por pasos. Hecho el 1; lo probó y pidió seguir
  mejorándolo: conceptos y precios, fichas, y validar o anular a mano. El alumno avisa desde su celular, sin cuenta, con
  el QR o el código de su ficha (`/avisar`): escribe la clave de rastreo de su SPEI o sube la foto de su ticket, marcado con
  su nombre o su firma, y ve «en revisión» hasta que una persona lo valida o lo rechaza con su motivo; también puede avisar
  en la ventanilla de su secretaria. La constancia la hace antes la secretaria, «No pagada», y desde ahí le hace su ficha
  con todo puesto; al validar se libera sola y el alumno la descarga ahí mismo. Hecho también el 3: si se pagó y nadie la ha hecho,
  sale en «Por entregar», y desde ahí se hace con todo puesto; una credencial o un diploma se anotan a mano. Falta que diga si a quien ya
  la pagó y luego se le venció la cuota se le entrega (hoy no). Banorte no deja poner referencia: los 15
  dígitos son solo el número de ficha. La cuenta donde pagan la pone el administrador en «Cuenta de banco», con el código de su app
  (la pantalla la pidió el 28 de diciembre de 2026); mientras no la ponga ahí, vale la del `.env`. Cada alumno tiene su historial de lo que ha pagado, con su total (desde su ficha o en
  Alumnos), y caja tiene su corte: lo cobrado por concepto, por mes y por día, según la fecha del depósito.
  Hecho el 2, la conciliación. **Validar no es conciliar**, y van separados en todo el módulo: validar es que una persona
  revisó que se pagó (libera la constancia); conciliar, que el depósito ya está en la cuenta. Se suben los movimientos del
  banco (Excel o texto), el sistema propone de quién es cada ingreso y una persona lo concilia; el renglón del banco queda
  como evidencia. Lo que sale del banco se concilia ahí mismo, con las compras (abajo). Lo que ya se buscó y no se sabe de quién es, o hay
  que devolver, se aparta ahí y no se pierde de vista (falta que diga quién autoriza devolver). Falta probarla con un archivo real de
  Banorte (no se conocen sus columnas) y su visto bueno.
  Para sus auditorías necesita el **recibo oficial** y las evidencias de cada pago (factura no). El recibo lo hacen en un
  sistema de la Universidad: aquí se guarda su número y su PDF, y «Sin recibo» dice cuáles faltan. El cobro es
  tipo Dolibarr: el administrador carga los servicios y dice a quién se le cobra cada uno (**alumnos, exalumnos o externos**;
  una constancia, nunca a un externo), y la ficha lleva uno o varios con su cantidad. Quien no tiene matrícula se registra
  una vez, en la lista de terceros, la misma de los proveedores. Quien paga valida primero lo que otra persona le
  cargó, con un enlace que se le manda por WhatsApp o correo, sin cuenta. Falta su visto bueno, y que diga el horario de
  atención y cuánto tarda la revisión.
- **Hecho, falta su visto bueno:** la página de los alumnos (`/alumnos`, módulo «Solicitudes en línea», sección 6 del plan),
  que la persona pidió adelantar. Cada alumno entra con su cuenta, aparte de la del personal, y pide su constancia; la
  secretaria la revisa y la hace, él valida su ficha, paga y la descarga. El código para crear su contraseña se le da en
  ventanilla o en papelitos por carrera y semestre («Hojas de códigos»), porque donde se prueba no se mandan correos. Quien egresa o
  causa baja **conserva su cuenta**, con las condiciones de un exalumno. Alumnos y externos van en **otro subdominio** del mismo servidor
  (`DOMINIO_ALUMNOS`; confirmado): ahí no existe la entrada del personal. El administrador elige qué ve cada perfil; los
  externos ven sus servicios en `/servicios`. Para una **beca** acuden con la secretaria y llevan la convocatoria.
  Extracurriculares va después.
- **Hecho, falta su visto bueno:** «Productos y compras» (sección 10 del plan), que la persona pidió el 26 de diciembre de 2026. El flujo que
  aprobó: el área pide lo que necesita y para qué (`/requisiciones`) → la contadora hace la orden desde ahí → el secretario
  administrativo la autoriza → la contadora la manda al proveedor → quien lo pidió confirma que llegó. **Nadie autoriza lo que él mismo
  pidió, hizo o cambió**, salvo el administrador. En Pagos, caja valida y contabilidad concilia: son permisos aparte. **La aprueba una sola
  persona, y con eso se pide y se paga**: al pagar no hay otra autorización. La contadora guarda la factura del proveedor (su XML
  y su PDF; los datos salen del XML, que también dice si es de
  contado o se paga después; en estas, cada pago espera el complemento del proveedor), le pone su comprobante de vigencia del SAT, que le piden, y registra su pago, con su comprobante. **De la cuenta no sale efectivo, solo pagos, y todo lo que sale lleva
  factura; lo que entra, no** (regla de la persona); a veces se paga antes de que llegue la factura, y entonces queda «Sin factura» hasta guardarla: en Conciliación, «Lo que salió» se liga con esos pagos, y lo que no tiene
  uno se queda por conciliar. Falta que diga qué hacer con las comisiones que cobra el banco. Hecha también la
  pantalla del secretario, «Entradas y salidas» (dentro de Pagos, `/entradas-y-salidas`, permiso `ve_cuentas`): qué falta autorizar, qué
  entró, qué salió y qué no cuadra; solo se consulta.
  Un solo catálogo de lo que se vende y lo que se compra (el mismo de Pagos), proveedores y órdenes de compra con los pasos de
  Dolibarr (por autorizar → autorizada → pedida → recibida), con su hoja en PDF, los números de parte (el nuestro y el del proveedor) y la recepción confirmada
  producto por producto, aunque llegue en partes, con fotos de evidencia, opcionales, si fue un servicio (no siempre hay
  un antes). Falta que diga si la Universidad pide su propio formato. Existencias, solo de los insumos (abajo).
- **Hecho, falta su visto bueno:** la **limpieza** (27 de diciembre de 2026: «que los docentes metan órdenes de limpieza»): «Pedir limpieza», en
  la misma lista que las fallas. Los docentes entran con el grupo «Docentes», que no les da nada más. Falta que diga si la atiende otra persona.
- **Hecho, falta su visto bueno:** «Rutinas (TPM)» (la persona lo pidió ese día, `/rutinas`, `backend/mantenimiento/rutinas.py`): lo que se limpia
  y se revisa cada tanto, encargado a alguien. Se marca punto por punto; lo que sale mal queda reportado solo, y se mide si se hace a tiempo.
- **Hecho, falta su visto bueno:** «Insumos» de limpieza y mantenimiento (`/insumos`, `backend/mantenimiento/insumos.py`), que pidió «así como lo hace
  Dolibarr»: existencias por almacén, movimientos, límite de alerta, lo que viene en camino, reposición que llena la solicitud de compra e
  inventario físico. Lo que se confirma en Compras entra solo. Falta que diga qué insumos controla y en qué almacenes.
- **Hecho, falta su visto bueno:** «Equipo y talleres», dentro de Mantenimiento (sección 3 del plan): qué hay en cada taller, si sirve
  y cuánto ha costado repararlo. Se adelantó a Extracurriculares por las quejas de la infraestructura. El equipo está por reparar
  mientras tenga una falla abierta. El inventario oficial (qué hay y quién es el responsable) es de **Activo Fijo**: aquí no se duplica.
  Ellos lo llevan en un sistema de la Universidad.
- **Sin prisa, para agosto de 2027** (pulirlo hasta mayo y entonces hacer pilotos): «Materias y horarios» (sección 4 del plan), que la
  persona eligió antes que Extracurriculares y pidió mejorar respecto a `sistema-horarios`. Hechos los siete pasos, falta su visto bueno:
  las materias de cada plan (también desde su Excel), los grupos de una carrera, que se abren juntos y ya con sus materias y preguntan por
  las optativas, y quién da cada una, con las horas de cada docente. **Falta** que mande el Excel de materias de cada plan, porque las
  quiere cargadas desde un principio. Las **equivalentes** (`/equivalentes`): el sistema propone las que se llaman igual en otro plan y una
  persona dice si son la misma; así cada grupo muestra qué grupos de otra carrera la llevan. Y los **salones** y el **horario a mano**
  (`/horario`, `backend/horarios/horario.py`): se elige materia y salón y se tocan las horas; no deja que choquen grupo, docente ni salón, y
  dos grupos pueden tomar juntos una equivalente. **Las clases son de 50 minutos** (lo dijo el 27 de diciembre de 2026); se pusieron
  seguidas desde las 7:00: falta que confirme si es así o hay receso. Y **el sistema arma el horario** (`/armar`,
  `backend/horarios/armar.py`, con OR-Tools): día, hora y salón sin choques; se corrige a mano, se publica y cada docente ve el suyo
  (`/mi-horario`). Lo que pidió ese día: **los docentes ya están asignados, no se busca otro**, y pueden tener turno partido;
  **no debe quedar ninguna materia sin asignar**; hoy hay dos turnos y se busca tener tres, idealmente a las 7:00, 12:00 y 17:00, que pueden
  empalmarse o empezar un poco antes o después, pero nunca uno de la noche en la mañana; una hora libre para comer (deseable, no
  obligatoria); juntar solo a grupos de varias carreras en una equivalente; y **que el alumno pueda llevar la materia con otro maestro sin
  que se le empalme**, si se acomoda. Los grupos cambian de salón, y lo que prefiere el docente se busca sin que sea obligatorio. Falta que
  diga cuántas horas da cada docente y qué práctica va en qué laboratorio. Hecho el paso 5, **la encuesta**
  (`/encuesta-de-materias`, `backend/horarios/encuestas.py`): es para avisarle al alumno, en su página, que se van a abrir materias con costo,
  **intrasemestrales** en el semestre e **intersemestrales** al final de junio (cada una con su encuesta; no se les llama «de verano», por si
  autorizan inviernos), y que diga cuáles llevaría; se ve cuántos y quiénes, y se les dice cuáles ya es seguro que se abren. Hecho también el 6: a esas
  **el alumno se apunta y las paga** como lo demás que debe; al validarse su pago, su lugar es seguro. Y el 7: al decir que se abre
  nace su grupo, y ahí se le ponen **docente, salón y hora**, que el alumno ve en su página; las de verano van aparte (periodo `2027-1V`), a mano y
  sin tope de horas a la semana. Falta que diga quién las autoriza, cuánto cuestan (se puso un precio por materia), si piden un mínimo de alumnos
  (no se exige) y cuántas semanas duran las intersemestrales.
- **Docentes** (sección 5 del plan; pidió empezarlo el 27 de diciembre de 2026) es un **módulo aparte** de «Materias y horarios» desde el 28 de
  diciembre de 2026 («módulos diferentes, aunque estén unidos»): `/api/docentes/`, permisos `usa_docentes`, `ve_docentes`, `coordina_docentes` y
  `lleva_asistencia`, con las mismas tablas de `backend/horarios/`. Hechos, falta su visto bueno: su
  horario, y las **planeaciones** (`backend/horarios/planeaciones.py`). Ese día decidió: **no pedir exámenes ni materiales** (para que no se
  filtren), solo la **carta descriptiva y la planeación de clase, por hora, como el syllabus de PRODEP**. Quien coordina a los docentes dice hasta cuándo y
  de cuántas semanas (`/planeaciones`); cada docente la escribe en pantalla o en Excel (`/mis-planeaciones`) y sale en PDF para firmar. Falta que
  diga cuántas semanas tiene el semestre (se pusieron 16), hasta cuándo se piden, si alguien las aprueba y si la UAdeC tiene su propio formato.
  Hechas también las **academias** (`/academias`, `backend/horarios/academias.py`): convoca quien la coordina o quien coordina a los docentes, cada docente dice
  si va, y al pasar lista sale la minuta de Oficios con su folio; haber ido cuenta en Evidencias de PTC. **Los miembros pueden cambiar cada semestre**
  (lo dijo el 28 de diciembre de 2026): cada uno tiene los suyos y se traen los del anterior. Falta que diga cuáles hay, quién coordina y
  quiénes las forman.
  Hecha también la **asistencia** (`backend/horarios/asistencia.py`; el 28 de diciembre de 2026 pidió algo más moderno que el reloj y la lista que
  firman): **será un checador físico conectado por red** que manda solo cada registro (`backend/horarios/reloj.py`, protocolo ADMS de ZKTeco en
  `/iclock/`, se da de alta por su serie en `/checadores`). La huella o el rostro se quedan en el aparato. Quien tiene `lleva_asistencia` ve qué
  clases no tienen registro, anota y revisa justificaciones (`/asistencia`); cada docente ve y justifica lo suyo (`/mi-asistencia`). Una tableta con
  código que se escanea con el celular (`/checador`) quedó de repuesto, por si la quiere. **Falta probarlo con el aparato de verdad**: que diga marca y
  modelo (debe tener ADMS y HTTPS), la tolerancia (se pusieron 10 minutos), si se registra la salida, quién la lleva y si la Universidad exige el suyo.
- **Hecho, falta su visto bueno:** «Protección de datos» (sección 11 del plan), que le van a pedir: el aviso de privacidad y quién lo leyó, lo
  que cada alumno pide sobre sus datos (verlos, corregirlos, borrarlos) con su día límite, todo lo suyo en un Excel, y en la bitácora
  quién vio los datos de alguien. **Antes de encenderlo**, la Unidad de Transparencia debe revisar el texto, que es una propuesta, y los
  plazos. Falta acordar cuánto se guarda cada cosa, quién guarda la clave y adónde se saca la copia cifrada.
- **Mejoras de UX, auditoría y tres módulos nuevos (27 de diciembre de 2026, falta su visto bueno):**
  - **Base y operación:** buscador universal (`Ctrl+K`, `/api/buscar/`, solo módulos activos/permitidos), expediente 360° del alumno
    (`/expediente/<matrícula>`, anotado en bitácora), lista de arranque en Inicio para el administrador (`/api/gestion/arranque/`),
    creación masiva de cuentas del grupo «Docentes» (`/api/gestion/empleados/cuentas-docentes/`, CSV/impresión de un solo uso), y
    carga desde Excel para equipo e insumos en Mantenimiento.
  - **Experiencia móvil y caja:** `manifest.webmanifest` para instalar la web de alumnos, pestañas en `/alumnos`, botones de un toque
    «Copiar CLABE» y «Copiar monto exacto» en `/avisar`, visor de tickets con zoom y rotación, filtros y rechazo en línea en «Validar
    varios», aviso rápido por WhatsApp sin guardar teléfonos (`AvisoWhatsapp.tsx`) y **carpeta de auditoría en ZIP** (`/api/pagos/auditoria.zip`,
    `indice.xlsx` + evidencias de ingresos y egresos).
  - **Tres módulos nuevos (llegan apagados, permisos nacen en `False`):**
    1. **Laboratorios** (`backend/laboratorios/`, `/laboratorios`, `/laboratorios/material`): catálogo prestable, préstamos/devoluciones
       a alumnos o empleados, daño → falla automática en Mantenimiento, y bloqueo para constancia de no adeudo (también en Excel ARCO).
    2. **Calendario y avisos** (`backend/comunicacion/`, `/calendario`, `/avisos`): fechas internas (festivos/vacaciones descuentan días
       hábiles y evitan atrasos en rutinas TPM) y avisos oficiales segmentados por público, carrera y semestre.
    3. **Capacitación** (`backend/capacitacion/`, `/capacitacion`): cursos, certificaciones, PRODEP/SNI y seguridad del personal,
       constancias PDF, alertas a 60 días y exportación a Excel para acreditaciones.
- **Segunda tanda: sello HMAC, reportes con QR y módulos Atención y Tablero (27 de diciembre de 2026, falta su visto bueno):**
  - **Sello HMAC de constancias (`SELLO_CLAVE`):** `backend/constancias/integridad.py` sella datos y PDF con HMAC-SHA256 al emitir (`pdf_de`) y lo valida en `estado_de()`. Si `SELLO_CLAVE` está vacía, sigue validando documentos previos solo con SHA-256.
  - **Reportes con QR y hoja TPM (dentro de Mantenimiento):** `GET /api/mantenimiento/equipos/<id>/qr/` genera cartel imprimible con QR hacia `/alumnos?reportar_equipo=<id>`; `POST /api/portal/reportar-falla/` recibe fallas de alumnos (máx. 5 abiertas, foto opcional sin EXIF); `GET /api/mantenimiento/rutinas/<id>/hoja/` imprime checklist TPM para taller.
  - **Atención (`backend/atencion/`, `/atencion`, llega apagado):** dudas, quejas y sugerencias con folio `AT-XXXX`, SLA de 5 días hábiles, hilo bidireccional, integración en buscador, expediente 360°, Excel ARCO y `vaciar_documentos`. Aviso visible canalizando acoso/violencia/discriminación a la Defensoría / Protocolo de la UAdeC.
  - **Tablero (`backend/tablero/`, `/tablero`, llega apagado):** resumen ejecutivo consolidado de los módulos encendidos con comparativo contra periodo previo equivalente e informe ejecutivo en PDF (`/api/tablero/informe.pdf`).
- **Extracurriculares (`backend/extracurriculares/`, `/extracurriculares`, `/liberacion-ae`, `/reportes-ae`, llega apagado, 27 de diciembre de 2026):** 6 áreas oficiales precargadas (tope 40 h c/u), acumulación combinada AE1–AE6 (el excedente por área se pierde y se avisa sin bloquear inscripción), máximo 2 liberaciones por semestre, aprobaciones para administrador/coordinador/secretario académico, constancias PDF, Excel de avance/rezago y pestaña en `/alumnos`.
- **Oficios y minutas (`backend/oficios/`, `/oficios`, `/minutas`, `/acuerdos`, llega apagado, 27–28 de diciembre de 2026):** 4 series precargadas (`FIME/DIR`, `FIME/SA`, `FIME/SADM`, `FIME/REC`) y 5 machotes (`PlantillaOficio`), **redactor tipo Word** con barra de formato seguro (negritas, cursivas, subrayado, alineación, sangría, subtítulos, listas, tablas, línea, salto de página), **vista previa oficial en vivo** (`HojaOficio`), borradores sin folio (`Emitir y asignar folio`), **múltiples firmantes / Vo. Bo. / comisiones** (`OficioFirmante` + cuadrícula dinámica 1 o 2 columnas), firmas digitales PNG saneadas (`FirmaPuesto` con instantánea congelada al emitir), **código QR + sello SHA-256/HMAC** verificable en `/verificar/<codigo>/`, PDF oficial multipágina con membrete de `constancias/pdf.py`, exportación **Word `.docx`** nativa sin deps extra, acuses PDF (máx. 10 MB), minutas `MIN-XXXX/YYYY` (28 de diciembre de 2026: se convoca, con asunto, comentarios y de qué junta es continuación, y cada quien contesta, asistentes de la lista de empleados, lo dicho y sus acuerdos en cada punto, pendientes de juntas anteriores; aprobada queda cerrada. Quien solo tiene `usa_oficios` ve los oficios que hizo y las juntas a las que está convocado, asistió o tiene un acuerdo: lo decidió ese día; falta que diga si también los que se le turnan), acuerdos, Excel, buscador, Tablero y `vaciar_documentos` (conserva series, machotes y firmas digitales).
- **Reservas de espacios y recursos (`backend/reservas/`, `/reservas`, `/espacios-recursos`, llega apagado, 27 de diciembre de 2026):** 4 recursos precargados (`Auditorio FIME`, `Sala de juntas Dirección`, `Proyector portátil 1`, `Equipo de sonido portátil`), vínculo opcional a `horarios.Salon` (valida choques con clases y respeta días inhábiles) y `mantenimiento.Equipo`, flujo `pendiente`/`aprobada`/`en_uso`/`devuelta`/`rechazada`/`cancelada`, comprobante PDF, Excel, buscador, Inicio, Tablero y `vaciar_documentos` (conservando el catálogo).
- **Contabilidad de la FIME (`backend/contabilidad/`, `/contabilidad`, `/gastos-contables`, `/clasificacion-contable`, llega apagado, 27 de diciembre de 2026):** 9 rubros (`4100`–`4300`, `5100`–`5600`) y 6 centros de costo (`DIR`, `SA`, `SADM`, `TALLERES`, `LABS`, `ACADEMIA`), clasificación de conceptos y órdenes, gastos directos y comisiones bancarias (nunca efectivo, separación de funciones al autorizar, comprobante PDF, UUID único y enlace a `compras.Salida`), conciliación bancaria manual sin archivo previo (`archivo="manual"` / `"manual-directo"` en `pagos.Deposito`, `compras.Salida` y `contabilidad.GastoDirecto`, con borrado de manuales libres y limpieza al deshacer o anular), cierres mensuales con bloqueo/reapertura, estado financiero en PDF y Excel (4 hojas), buscador, Inicio, Tablero, `entradas_y_salidas` y `vaciar_documentos` (conserva catálogos).
- **Evidencias de PTC** (`backend/evidencias/`, `/mis-evidencias`, `/evidencias`, llega apagado; la persona lo pidió el 27 de diciembre de 2026, falta
  su visto bueno): cada profesor de tiempo completo guarda sus PDF y ve qué le falta para **Perfil Deseable, SNII y el estímulo docente de la
  UAdeC**, y baja su carpeta; **Vinculación** ve a quiénes les falta cada cosa y dice quiénes son PTC. Las planeaciones, los cursos de Capacitación
  y las academias cuentan solos; los exámenes no se guardan ahí. Los requisitos están en `convocatorias.py` y **se revisan con cada convocatoria**: los del
  estímulo no se leyeron completos (sección 19 del plan).
- **Badges (`backend/badges/`, `/badges`, `/catalogo-badges`, `/insignia/:codigo`, llega apagado, 28 de diciembre de 2026):** Open Badges 3.0 con catálogo inicial limpio, firma Ed25519 (`/.well-known/did.json`, `BADGES_LLAVE_PRIVADA` opcional derivada de `SECRET_KEY` si falta), JSON-LD (`eddsa-jcs-2022`) + VC-JWT (`EdDSA`), PNG horneado (`iTXt: openbadgecredential`), emblema FIME automático, emisión individual/masiva, revocación `1EdTechRevocationList`, botón «Agregar a LinkedIn», PDF con QR, verificador público de PNG/JWT y pestaña en `/alumnos` (`vaciar_documentos` borra `Credencial`, conserva `Insignia`).
- **Cursos y diplomados (`backend/cursos/`, `/gestion-cursos`, `/inscripciones-cursos`, `/cursos`, `/constancia-curso/:codigo`, llega apagado, 28 de diciembre de 2026):** LMS ligero con catálogo inicial limpio, acceso dual (alumnos de `/alumnos` y `CuentaExterna` respaldada por `pagos.Tercero`, sin acceso a `/api/portal/`), recuperación y cambio de contraseña para externos (`CodigoRecuperacionCurso`), tarifas diferenciadas alumno/externo (`concepto_externo`), fichas automáticas en `pagos` con regeneración/liberación de vencidas, inscripción masiva, estante «Mis cursos», aula enfocada con `MarkdownSeguro` (sin `<iframe>` externo), materiales múltiples por lección (`MaterialLeccion`: PDF, PPTX, DOCX, XLSX, PNG/JPG/WEBP sin EXIF, ZIP, TXT/CSV; máx. 5 MB y 15/lección, sin SVG/HTML, `X-Content-Type-Options: nosniff`, `inline` solo PDF/imagen) con galería `blob:` y visor PDF embebido alternable, botón principal «Contenido y lecciones» con guía de 3 pasos y modal «Ver como alumno» (`VistaPreviaAulaCurso`), navegación lineal (`Completar y siguiente →`), avisos fijados (`AvisoCurso`), foro de dudas por curso/lección (`MensajeCurso`, throttle `cursos_mensaje`), sesiones con pase de lista y recálculo automático de asistencia (`SesionCurso`, `AsistenciaSesion`), estadísticas por curso, edición inline de módulos/lecciones (vista previa Markdown)/evaluaciones/preguntas con `explicacion` revelada solo al aprobar o agotar intentos, historial de intentos, permisos por curso para `instructor_usuario` con solo `usa_cursos`, duplicado en borrador (incluyendo PDFs, materiales y explicaciones), constancias PDF con QR (`CUR-XXXX`) y emisión automática de Open Badges 3.0 (`vaciar_documentos` borra asistencias/sesiones/mensajes/avisos/inscripciones/avances/intentos/entregas/códigos/cuentas externas y conserva el catálogo y sus materiales).
- **Revisión de Laboratorios, Calendario y avisos, Capacitación, Atención y Tablero (27 de diciembre de 2026):** la persona pidió «mejorar los módulos». Se probaron con datos difíciles y con
  1,200 alumnos: se corrigió lo que fallaba (el Tablero no cuadraba con el corte de caja y tardaba, solo se podían prestar los primeros
  25 materiales, un caso se podía cerrar sin contestar) y ya se puede devolver material en partes. Cada regla lleva su prueba.
- **Grupos óptimos FIME y asignación simplificada de permisos (28 de diciembre de 2026):** catálogo `constancias/roles_optimos.py` con 13 puestos recomendados (con segregación de funciones) y migración `0061_grupos_optimos` que crea solo los 8 grupos nuevos sin alterar los 5 preexistentes (`Secretarias`, `Mantenimiento`, `Docentes`, `Control Escolar`, `Secretaría Académica`); endpoints `/api/gestion/grupos/plantillas/`, `/api/gestion/grupos/aplicar-plantilla/` y `/api/gestion/grupos/{id}/miembros/`, y `grupos_nombres` en usuarios. En frontend: etiquetas de grupos en `Usuarios`, «Copiar permisos de otra persona», resumen en vivo «Acceso resultante», bloque avanzado colapsable con «Quitar ajustes individuales», buscador y botones rápidos (`Sin acceso` / `Solo entrar` / `Todo`) en `PermisosPorModulo`, «Guía de grupos recomendados» y «Personas» en `Grupos`.
- **Pendiente:** probar en Windows, en Railway y en un VPS real; repetir ahí la prueba de ataques (la hecha con `DEBUG` apagado, el
  27 de diciembre de 2026, está en `README.md`, «Seguridad») y hacerla con lo que se agregó después: Evidencias, el checador, Badges y Cursos; definir `SELLO_CLAVE`, `RESPALDO_CLAVE_CIFRADO` y `BADGES_LLAVE_PRIVADA` en producción y custodiarlas.

## Lo que pidió la persona

- **Ir paso a paso**, un módulo a la vez, pero sin esperar su visto bueno para seguir (lo cambió el 27 de diciembre de 2026): se le
  dice qué se hizo y queda en el manual. A producción nada pasa sin que lo diga.
- Respuestas en español, sencillas y breves, sin tecnicismos.
- Interfaz moderna, que no se vea fea ni sea difícil. El estilo es el de su **portal de pagos** (`servicios_alumnos-_fime`):
  un circuito eléctrico en azul marino, dorado y gris, con bordes de 2 px, sin sombras ni tarjetas.
- La idea de **Dolibarr**: módulos que el administrador enciende y apaga, y permisos por grupo y por persona. Módulos arriba.
- No clonar el sistema de constancias: este crece a partir de él, pero es otro.
- «Un sistema muy similar a Dolibarr, pero con mi toque, mi estilo y académico»: ERP, CRM, SIS, LMS y BI, siempre como módulos. Dirige
  la FIME, de 100 trabajadores: quiere que les facilite la vida a ellos, a los docentes, a la dirección y a los externos, y que se note.
  Quiere un sistema integral: la mejor administración de los cursos, las materias y todo lo que la Universidad no haga ya.
  Calificaciones, servicio social, prácticas, tutorías y el horario del alumno **se quedan en la UAdeC**.
- **Ciberseguridad** y robustez en todo: Semgrep y lo nuevo que sirva.
- Está en desarrollo, sin usuarios reales: no hace falta cuidar compatibilidad con versiones anteriores.
- Al final lo instala otra persona en **Hostinger**. Railway es solo para enseñarlo.

## Reglas

- Se trabaja en `develop`: lo terminado se sube ahí siempre, sin volver a preguntar. `main` es una copia de `develop` que la
  persona pidió el 26 de diciembre de 2026: solo se actualiza cuando ella lo pida. Sin pull requests, a menos que los pida.
- Nada está en producción, ni pasa ahí, hasta que la persona diga que está segura de que le gusta.
- **El sistema de constancias en uso no se toca** (`Generador-de_Constancias_FIME`, se publica solo desde su `main`) hasta que
  la persona lo apruebe.
- Nunca van a git: padrones y otros datos reales, respaldos, `.env`, contraseñas ni la cuenta de banco. En pruebas y
  demostraciones, solo datos inventados.
- Todo permiso nace apagado. Una ruta nueva de la API pertenece a un módulo: hay una prueba que lo exige.
- La solución más chica que resuelva todo: reutilizar lo que hay, sin opciones que nadie pidió. Cada regla nueva lleva su
  prueba.
- Código, comentarios y textos en español.

## Dónde está cada cosa

| Qué | Dónde |
|---|---|
| **Dónde continuar**: lo que hay, lo que falta, lo que se propone, reglas de cada módulo y dudas por confirmar | `docs/plan-de-modulos.md` |
| Laptop, Railway y Hostinger | `docs/plan-de-despliegue.md`, `docs/despliegue-vps.md`, `docs/despliegue-railway.md` |
| Receta para agregar un módulo, y todo lo demás | `README.md` |
| Catálogo de módulos | `backend/acceso/modulos.py` y `frontend/src/modulos.ts` |
| Manual para quien usa el sistema | `frontend/src/manual.ts` y `frontend/src/pages/Manual.tsx` |
| Permisos | `PermisosBase` en `backend/constancias/models.py` |
| Un módulo pequeño para copiar su forma | `backend/mantenimiento/` y `frontend/src/pages/Mantenimiento.tsx` |

Sistemas de la persona de donde se toman reglas, sin modificarlos: `servicios_alumnos-_fime` (pagos), `sistema-ae`
(extracurriculares) y `sistema-horarios`, todos en `github.com/rola126`.

## Cómo probar

```bash
docker compose -f docker-compose.local.yml up -d --wait db      # Postgres, solo en 127.0.0.1:55434
cd backend && pip install -r requirements-dev.txt && export DJANGO_DEBUG=1
ruff check . && ruff format --check . && python manage.py makemigrations --check --dry-run && python manage.py test
cd ../frontend && npm ci && npm run lint && npm run format:check && npm test && npm run build
```

- GitHub repite todo esto en cada cambio y además revisa seguridad e instalación (`.github/workflows/revision.yml`). Hay que
  esperar a que salga en verde.
- `force_authenticate` se salta el candado de los módulos: para probar quién entra, usa un token real, como en
  `backend/acceso/tests/test_modulos.py`.
- En una sesión en la nube, Docker está instalado pero apagado (`dockerd &`). Ahí `semgrep.dev` y los paquetes de Debian están
  bloqueados: la imagen completa se comprueba en GitHub.
