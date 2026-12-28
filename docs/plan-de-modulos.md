# Plan de los módulos

**Aquí se ve dónde continuar.** Arriba, el plan completo: lo que hay, lo que falta, lo que se propone y en qué orden. Abajo, el detalle
de cada módulo. Se actualiza al terminar cada trabajo. Última vez: 28 de diciembre de 2026.

Un módulo nuevo llega **apagado** y se enciende en Configuración → Módulos, así que ninguno detiene el despliegue
([plan-de-despliegue.md](plan-de-despliegue.md)). Todo está en `develop`; nada pasa a producción hasta que la persona lo diga.

## Lo que sigue

| Orden | Cuándo | Qué | Por qué ahí |
|---|---|---|---|
| **1** | Antes de los pagos de enero | La **prueba de ataques** ya se hizo (`README.md`, «Seguridad»), el **cifrado de respaldos** (`RESPALDO_CLAVE_CIFRADO`) y el **sello HMAC** (`SELLO_CLAVE`) ya están implementados: falta que la persona diga quién guarda las claves y adónde va la copia. Falta repetir la prueba con lo que se agregó después: Evidencias, el checador, Badges y Cursos | En enero hay pagos de verdad |
| **2** | Enero – febrero de 2027 | **Adeudos y Pagos** en la prueba: corregir lo que salga y leer un archivo real de Banorte. Los depósitos sin identificar y lo pagado que falta entregar ya están | Es lo más urgente de la persona |
| **3** | Febrero de 2027 | **Reportar con QR** y **Atención** (propuestas A y B): **hechos**, llegan apagados; falta probarlos con la Facultad | Responden a infraestructura y burocracia |
| **4** | Marzo – mayo de 2027 | **Materias y horarios** (sección 4): los siete pasos ya están. Falta probarlo con las materias, los docentes y los salones de verdad | Pilotos desde mayo, para agosto |
| **5** | Junio – julio de 2027 | **Tablero de la dirección** (propuesta C): **hecho**, llega apagado; falta visto bueno con datos reales | Muestra el comparativo del semestre |
| **6** | Agosto – diciembre de 2027 | **Docentes** (sección 5): los cuatro pasos ya están; falta comprar el checador de red, conectarlo y probarlo unas semanas junto con la lista de siempre. **Extracurriculares** (sección 2): **hecho**, llega apagado; falta visto bueno | Docentes sale del horario ya publicado |
| **Ya** | Enero – mayo de 2027 | **Evidencias de PTC** (sección 19): **hecho**, llega apagado; falta visto bueno | El estímulo de la UAdeC suele abrir en enero, Perfil Deseable en marzo y SNII en abril |
| **7** | 2028 | **Vinculación** (propuesta D) y **Presupuesto y proyectos** (propuesta E). **Contabilidad** (sección 9) y **Cursos y diplomados** (sección 7): **hechos**, llegan apagados; falta visto bueno | Traen ingresos y dicen en qué se gastan |
| **8** | Después | **Acreditación** (propuesta F). **Badges** (sección 8), **Oficios y minutas** (propuesta H, sección 17) y **Reservas** (propuesta G, sección 18): **hechos**, llegan apagados; falta visto bueno | Aprovechan todo lo anterior |

Las fechas de la 2 y la 4 salen de lo que dijo la persona; las demás son propuesta. Ella decide en cada paso con cuál se sigue.

## Lo que ya hay

Todo está hecho y probado con datos inventados. Trámites, Pagos y Adeudos ya los probó la persona y pidió seguir mejorándolos; de lo demás
**falta su visto bueno**.

| Módulo | Qué hace hoy | Qué le falta |
|---|---|---|
| **La base** | Usuarios, grupos, permisos, bitácora, entrada en dos pasos, respaldo diario (opcional cifrado AES-256), manual, alumnos, empleados, cuentas docentes masivas, buscador universal (`Ctrl+K`), expediente 360° del alumno y lista de arranque en Inicio | Copia cifrada fuera de la computadora y custodia de las claves |
| **Trámites** | Constancias y otros documentos con QR, sello HMAC opcional (`SELLO_CLAVE`), reportes, vacaciones | Definir `SELLO_CLAVE` en producción y custodiarla |
| **Pagos** (sección 1) | Adeudos por ciclo, fichas, la cuenta de banco donde se paga (la pone el administrador), avisar el pago (copiar CLABE/monto en un toque), visor de tickets con zoom y rotación, validar varios con filtros y rechazo en línea, aviso rápido por WhatsApp, lo pagado que falta entregar, conciliar (con lo que no se sabe de quién es y lo que hay que devolver), corte de caja, estado de cuenta, entradas y salidas, y carpeta de auditoría en ZIP | Probarlo con un archivo real de Banorte; cargar solos los exámenes especiales, cuando haya de dónde tomarlos |
| **Solicitudes** (sección 6) | La página de los alumnos (pestañas para celular, manifest PWA, reportes de fallas con QR y buzón de Atención) y la de los externos | Avisar por correo; que un externo también pida ahí |
| **Mantenimiento** (sección 3) | Fallas (incluye reportes de alumnos con foto y QR del equipo), limpieza, rutinas (TPM con hoja PDF imprimible, respetan recesos del calendario), equipo de talleres e insumos, ambos con carga desde Excel | Pruebas en uso real |
| **Compras** (sección 10) | Pedir, autorizar, ordenar, recibir, factura y pago al proveedor | Revisar el RFC de las facturas |
| **Materias** (sección 4) | Materias de cada plan, cuáles son la misma en otra carrera, grupos, quién da cada una, salones, y el horario: a mano o armado por el sistema, sin choques, publicado a cada docente y con sus hojas en PDF; las intrasemestrales e intersemestrales: la encuesta, que el alumno se apunte y pague, y su docente, salón y hora | Probarlo con las materias, los docentes y los salones de verdad |
| **Docentes** (sección 5) | Módulo aparte desde el 28 de diciembre de 2026: qué da cada uno y a qué horas puede, su horario, la carta descriptiva y la planeación por hora, las academias con sus reuniones y la asistencia con checador de red | Probarlo con los docentes y el checador de verdad |
| **Privacidad** (sección 11) | Aviso, peticiones de cada alumno (incluye Excel con préstamos de laboratorio, reportes de fallas y casos de Atención) y quién vio sus datos | Que lo revise la Unidad de Transparencia; plazos para borrar |
| **Laboratorios** (sección 12) | Catálogo prestable, préstamos/devoluciones a alumnos o empleados, daño → falla automática en Mantenimiento y bloqueo para constancia de no adeudo | Pruebas en uso real (llega apagado) |
| **Calendario y avisos** (sección 13) | Fechas internas (los inhábiles y las vacaciones descuentan días hábiles y pausan atraso de rutinas) y avisos oficiales segmentados por público, carrera y semestre | Pruebas en uso real (llega apagado) |
| **Capacitación** (sección 14) | Cursos, certificaciones, PRODEP/SNI y seguridad del personal, constancias PDF, alertas a 60 días y Excel para acreditaciones | Pruebas en uso real (llega apagado) |
| **Atención** (sección 15) | Buzón de dudas, quejas y sugerencias con folio `AT-XXXX`, SLA de 5 días hábiles, hilo de respuestas y canalización de denuncias de acoso/violencia a la UAdeC | Pruebas en uso real (llega apagado) |
| **Tablero** (sección 16) | BI consolidado de los módulos encendidos con comparativo contra periodo previo e informe ejecutivo en PDF | Pruebas en uso real (llega apagado) |
| **Extracurriculares** (sección 2) | 6 áreas oficiales (tope 40 h c/u), acumulación combinada AE1–AE6 (avisa sin bloquear si el área ya se cubrió), máx. 2 liberaciones/semestre, constancias PDF, avance y rezago en Excel y portal del alumno | Pruebas en uso real (llega apagado) |
| **Oficios y minutas** (sección 17) | 4 series precargadas (`FIME/DIR`, `FIME/SA`, `FIME/SADM`, `FIME/REC`), folio consecutivo anual automático, PDF membretado, acuses PDF, juntas que se convocan y contestan, minutas por punto y acuerdos | Pruebas en uso real (llega apagado) |
| **Reservas** (sección 18) | Apartado de espacios y préstamo de recursos (4 iniciales), validación contra clases de Horarios y días inhábiles, autorización/entrega/devolución, comprobante PDF y Excel | Pruebas en uso real (llega apagado) |
| **Contabilidad** (sección 9) | 9 rubros y 6 centros de costo, clasificación de ingresos y compras, gastos directos y comisiones bancarias sin efectivo, conciliación de salidas, cierres mensuales, PDF y Excel | Pruebas en uso real (llega apagado) |
| **Evidencias de PTC** (sección 19) | Cada profesor de tiempo completo guarda lo suyo para Perfil Deseable, SNII y estímulo docente, ve qué le falta y baja su carpeta; Vinculación ve a quiénes les falta cada cosa | El instrumento completo del estímulo de la UAdeC; pruebas en uso real (llega apagado) |
| **Badges** (sección 8) | Open Badges 3.0 con firma Ed25519 (`did:web`, `/.well-known/did.json`), JSON-LD + VC-JWT, PNG horneado, emblema FIME automático, verificación pública `/insignia/:codigo`, botón de LinkedIn, lista de revocaciones y PDF con QR | Definir estrategia y primeras insignias en el catálogo limpio (llega apagado) |
| **Cursos y diplomados** (sección 7) | LMS ligero con catálogo inicial limpio, acceso para alumnos (`/alumnos`) y externos (`/cursos`), cobro automático en `pagos`, módulos/lecciones con PDF (5 MB) y enlaces externos, exámenes autocalificados, entrega de proyectos, constancias PDF con QR (`/constancia-curso/:codigo`) y emisión automática de Open Badges 3.0 | Crear el primer curso real y dar visto bueno (llega apagado) |

## Lo que falta y ya se acordó

**Chico** es un solo trabajo, como Insumos. **Mediano**, de dos a cuatro. **Grande**, muchos pasos, como Pagos.

| Módulo | Para qué | Tamaño | Qué se necesita para empezar |
|---|---|---|---|
| Probar el checador de red con el aparato de verdad (sección 5) | Ya está hecho del lado del sistema; falta conectarlo | Chico | El aparato, y el sistema en una dirección de internet con HTTPS |

## Lo que se propone

Las propuestas **A, B, C, G y H ya se implementaron** (27 de diciembre de 2026) con permisos apagados y falta el visto bueno de la Facultad.
Las propuestas **D a F siguen pendientes**: ninguna se hace hasta que la persona la elija.

**A. Reportar con QR — *Hecho*** (dentro de Mantenimiento). Cada equipo tiene su cartel QR imprimible (`/api/mantenimiento/equipos/<id>/qr/`)
que lleva al alumno con sesión iniciada a `/alumnos?reportar_equipo=<id>`, prellena el formulario, acepta foto opcional (limpia EXIF) y
muestra el seguimiento en su página. Además cada rutina TPM tiene su **«Hoja para taller»** imprimible (`/api/mantenimiento/rutinas/<id>/hoja/`).

**B. Atención: dudas, quejas y sugerencias — *Hecho*** (sección 15, módulo apagado `atencion`). El alumno escribe desde su página,
recibe un folio `AT-XXXX`, ve las respuestas y sigue el hilo; el personal asigna responsable, responde, cierra y mide días promedio y vencidos.
Las denuncias por acoso, violencia o discriminación **no** se atienden ahí: aparece un aviso explícito enviándolas a la Defensoría / Protocolo de la UAdeC.

**C. Tablero de la dirección — *Hecho*** (sección 16, módulo apagado `tablero`). Una sola pantalla (`/tablero`) e informe ejecutivo en PDF
(`/api/tablero/informe.pdf`) con métricas de los módulos encendidos y comparativo contra el periodo previo equivalente.

**D. Vinculación y servicios a la industria** (mediano; el CRM que pidió; en Dolibarr, *Terceros* y *Propuestas comerciales*). Las empresas y
personas interesadas, con quién se habló y qué sigue; una **cotización** que al aceptarse se vuelve ficha de pago; y los convenios con su
vencimiento. Es de donde pueden salir ingresos para renovar talleres. Se aprovechan el catálogo, los terceros y las fichas. *Por decidir:* qué
servicios se venden hoy a empresas y quién los autoriza.

**E. Presupuesto y proyectos** (mediano; en Dolibarr, *Proyectos*). Cuánto tiene cada área o proyecto para gastar, y cuánto lleva: cada compra
se carga a uno, y se ve antes de autorizarla. Un proyecto («Renovar el laboratorio de electrónica») lleva sus compras, su avance y sus
fotos. *Por decidir:* si hoy se reparte presupuesto por área.

**F. Acreditación y evidencias** (mediano). Cada criterio de quien evalúa, con su responsable, su fecha y sus documentos, y las cifras que ya
salen de los demás módulos: que juntar la carpeta no sea empezar de cero cada vez. El CACEI, que acredita ingenierías, está
[ajustando sus criterios a los del SEAES](https://educacionsuperior.sep.gob.mx/sites/default/files/2025-03/32_SEAES_Sausi_Garavito_Armonizacion_26_03_2025.pdf),
el sistema nacional de evaluación. *Por decidir:* qué carreras están acreditadas, cuándo toca renovar y quién arma la carpeta hoy.

**G. Reservas y préstamos — *Hecho*** (sección 18, módulo apagado `reservas`). Apartar auditorio, salas, laboratorios o equipo evitando empalmes con las clases del horario y días inhábiles, con autorización, entrega/devolución, comprobante PDF y Excel.

**H. Oficios y minutas — *Hecho*** (sección 17, módulo apagado `oficios`). El número consecutivo anual de cada oficio por serie, su PDF membretado, acuses PDF y minutas de juntas con seguimiento de acuerdos por responsable.

**Encuestas** no va como módulo aparte. La primera ya está: la de las materias con costo (sección 4, paso 5). Pregunta solo eso; si Atención,
Cursos o Acreditación necesitan otras preguntas, se hace a partir de ella.

**Ya se puede, sin programar nada:** la seguridad de los talleres. Extintores, botiquín, regaderas y equipo de protección se programan hoy en
Mantenimiento → Rutinas, con su encargado y su fecha.

## Lo que no se hace aquí

| Qué | Por qué |
|---|---|
| Calificaciones, servicio social, prácticas, tutorías y el horario del alumno | Se quedan en los sistemas de la UAdeC (lo dijo la persona) |
| Inventario oficial y responsables del equipo | Es de Activo Fijo, en un sistema de la Universidad |
| Recibo oficial | Se hace en el sistema de la Universidad; aquí se guardan su número y su PDF |
| Seguimiento de egresados y bolsa de trabajo | La UAdeC [ya los tiene](https://vanguardia.com.mx/coahuila/saltillo-invita-uadec-a-sus-egresados-a-participar-en-programa-de-seguimiento-y-profesionalizacion-EF12718286); a los egresados aquí se les ofrecen constancias y cursos |
| Un módulo para posgrados | Cuando se abran, entran como otro plan de estudios en los mismos módulos |

## Lo que falta que diga la persona

Nada de esto detiene el trabajo, pero destraba lo que viene. De lo más útil a lo menos:

1. Los **títulos de las columnas** del archivo de Banorte, sin datos: para probar la conciliación.
2. El **Excel de materias** de cada plan, y la lista de **salones**.
3. Qué **insumos** se controlan y en qué almacenes.
4. **Horario de atención** y cuánto tarda la revisión de un pago, para decírselo al alumno.
5. Si a los **externos** se les permite pagar en partes, y si hay **recargo** por pagar tarde (hoy no).
6. Quién autoriza **devolver** un depósito, qué se hace con las **comisiones del banco**, y a qué **RFC** deben venir las facturas.
7. Si a la **limpieza** la atiende otra persona.
8. Quién guarda la **clave del respaldo** cifrado, y en dónde va la copia.
9. Que la **Unidad de Transparencia** revise el aviso de privacidad y los plazos.
10. Cuántas **semanas de clase** tiene el semestre, hasta cuándo se piden las planeaciones, y qué **academias** hay, con quién coordina y quiénes forman cada una.
11. **Asistencia**: cuántos minutos de tolerancia, quién la lleva y acepta justificaciones, si la Universidad exige el suyo, y la marca y el modelo del que se va a poner.

En cada sección, «Por confirmar» trae las demás.

## Cómo retomar el trabajo

1. Leer `CLAUDE.md` (cómo quiere trabajar) y «Lo que sigue», arriba.
2. Leer la sección del módulo que toca; sus reglas ya las decidió la persona y no se vuelven a preguntar.
3. Copiar la forma de un módulo chico: `backend/mantenimiento/` y `frontend/src/pages/Insumos.tsx`. La receta está en el
   [README](../README.md#módulos-y-permisos).
4. Al terminar: pruebas, revisión de GitHub en verde, `develop`, el manual (`frontend/src/manual.ts`), este plan y «En qué vamos».
5. Darle a la persona el plan al día y preguntarle en qué seguir, con una recomendación.

---

# Detalle de cada módulo

## 1. Pagos de alumnos

**Primera versión:** lo que hace el personal, y que el alumno avise que ya pagó. Lo demás del alumno espera al portal.

**Cómo se valida** (lo decidió la persona el 26 de diciembre de 2026): el banco no manda nada. La facultad sube el estado de
cuenta y coteja contra él y contra los tickets en físico que traen los alumnos. Por SPEI no hay ticket: el alumno avisa con
su clave de rastreo y la persona lo rastrea; sin ella, dos transferencias iguales el mismo día no se distinguen. Siempre
valida una persona.

**Validar no es conciliar** (también lo decidió ese día): **validar** es que una persona revisó que se pagó, y con eso se libera
la constancia; **conciliar** es que el depósito ya aparece en la cuenta del banco. Si no está en la cuenta, no se concilia. Van
separados en todo el módulo (ficha, lista, historial y corte) y nunca se suman juntos.

**Sin referencia en el banco** (la persona lo confirmó con Banorte el 26 de diciembre de 2026): no dejan ponerla. La ficha solo
trae la CLABE y la cuenta: SPEI, o ventanilla o practicaja. Los 15 dígitos quedan como **número de ficha**, de uso interno. El
paso 2 propone sobre todo por el folio del ticket o la clave de rastreo, la matrícula, el nombre y el monto.

| Paso | Qué | Estado |
|---|---|---|
| 1 | Conceptos y precios, fichas, el aviso del alumno (SPEI o foto del ticket), y validar o anular a mano | Hecho; falta el visto bueno |
| 1 | Lo que pidió al probarlo: la ficha desde la constancia, el historial de cada alumno y el corte de caja | Hecho; falta el visto bueno |
| 1 | El recibo oficial de cada pago; fichas de alumnos, exalumnos y externos, con varios servicios y cantidades | Hecho; falta el visto bueno |
| 2 | Subir el estado de cuenta: el sistema propone qué depósito es de cada ficha y una persona concilia; lo solo validado, aparte | Hecho con archivos inventados; falta probarlo con uno de Banorte |
| **Adeudos** | Lo que debe cada alumno de cada ciclo: cuota interna (se carga sola), exámenes especiales, reingresos, bajas y lo de antes; quién va al corriente, y qué ciclos ha pagado cada quien | Hecho; falta el visto bueno |
| 3 | Depósitos sin identificar y por devolver, dentro de Conciliación | Hecho; falta el visto bueno |
| 3 | Documentos por elaborar: lo ya pagado que falta entregar, en «Por entregar» de Fichas de pago | Hecho; falta el visto bueno |

**Adeudos** (lo pidió la persona el 26 de diciembre de 2026: «eso es lo más importante», para poder arrancar enero – junio 2027; el 27
aclaró que en enero será una prueba en paralelo, todavía no definitiva).
Cada semestre todos los alumnos pagan su cuota interna (400 pesos, que después puede subir) para poder hacer su horario; los exámenes
especiales (así se llaman, no «quinta oportunidad»: lo dijo el 28 de diciembre de 2026), los reingresos y las bajas se cobran a quien le toca. La secretaria hace el cargo y el
alumno lo paga. Algunos deben cuotas pasadas: se cargan a mano o en Excel, y a los demás se les dice que ya no deben nada de lo
anterior. Está en `backend/pagos/adeudos.py` y `frontend/src/pages/Adeudos.tsx`.

**Lo que definió ese mismo día:** la cuota interna la pagan todos, sin exentos, y solo la dirección la condona. Se carga al empezar
cada ciclo y se le quita a quien ya no será alumno o pide su baja. Quien deba cuotas internas no puede pedir otro servicio. Se cobra
por ciclo y no por semestre, porque hay quien repite. Y el sistema guarda qué ciclos ha pagado cada quien. Al empezar el ciclo se les
dan unos días para pagarla antes de que estorbe: los pone el **secretario administrativo**. Se valida igual que una constancia.

Los precios los ponen y los cambian el administrador y el secretario administrativo en «Conceptos y precios», que propone los
que faltan; un precio nuevo no mueve lo que ya se debía. Son **fijos** casi siempre (un extraordinario, un reingreso…): solo cambian
cuando la Universidad avisa que subieron. Entonces se cambia una vez ahí y vale para lo que se cargue desde ese momento.

**Parcialidades** (lo definió ese día): la cuota interna siempre se paga completa; lo demás, según el producto o servicio, se
marca en «Conceptos y precios». Como en Dolibarr, se registran pagos hasta cubrir lo que debe cada persona. Hoy es para quien
tiene matrícula, que es quien tiene cuenta.

**Estado de cuenta y constancias** (lo pidió la persona el 27 de diciembre de 2026): el estado de cuenta en PDF es informativo. La
**constancia de no adeudo** se vende y solo se ofrece a egresados. A quien causó baja se le hace la de **estudios parciales**: hasta
qué semestre cursó y cuándo fue su última inscripción. Los activos tienen la de estudios, y los egresados la de terminación.

**Bajas y reingresos** (27 de diciembre de 2026): el padrón ya dice quién se fue y quién volvió. Adeudos avisa a quién falta cobrárselo
y deja la lista y el precio puestos; una persona la revisa y la carga.

**Deshacer una carga** (27 de diciembre de 2026): lo que se cargó a varios por error se quita de una vez, durante una semana, sin tocar
a quien ya tiene su ficha. La lista de los que deben también se ve por carrera.

**Fichas por carrera** (27 de diciembre de 2026): la cuota se carga sola, pero hacer 1,200 fichas de una en una era la fila de
enero. Salen juntas en papelitos (`backend/pagos/papelitos.py`, la misma hoja que los códigos), sin repetir la de quien ya la tiene.

**En paralelo** (27 de diciembre de 2026): en enero se prueba con pagos de verdad mientras se sigue cobrando como siempre. Para que las
dos cuentas digan lo mismo, caja descarga la lista de los que deben, le pone fecha y folio a quien ya pagó por el otro camino y la sube
(`backend/pagos/pagados.py`). Solo quien valida pagos puede hacerlo.

**Por confirmar:** si a los externos, que no tienen matrícula, también se les permite pagar en parcialidades, y si hay recargo
por pagar tarde (hoy no).

**Ticket:** para saber de quién es, el alumno escribe atrás su nombre y matrícula, o lo firma por enfrente. Las indicaciones
salen junto a donde se sube la foto y en la ficha impresa.

**Aviso del alumno** (lo pidió la persona el 26 de diciembre de 2026, para validar más rápido): con el QR o el código de su
ficha abre `/avisar`, sin cuenta, y escribe la clave de rastreo de su SPEI o sube su ticket con el folio. Se le contesta «en revisión», nunca
«pagado», hasta que una persona lo valida. El código es al azar porque el número de ficha se puede adivinar. También puede
avisar en la ventanilla de su secretaria. Si no se puede validar, se rechaza con un motivo (de una lista o escrito a mano), el
alumno lo lee ahí y avisa otra vez. También dice qué día pagó, para que caja solo compare; con «Validar varios» se validan
juntos los que cuadran.

**Conciliación** (la pidió ese mismo día): se suben los movimientos que se bajan del banco. Según una guía de Banorte, salen en
«Consulta de movimientos» → «Exportar», en Excel (csv) o texto; no se pudo confirmar qué columnas traen, así que se buscan
por su título y, si no se encuentran, el sistema dice qué títulos vio. El lector está en `backend/pagos/banco.py`. Aquí solo entran los
ingresos; los egresos los pidió para la contabilidad (sección 9).

**Depósitos sin identificar y por devolver**, hecho (27 de diciembre de 2026), falta su visto bueno. Las reglas son las de su portal. Lo que
ya se buscó y no se sabe de quién es se aparta, con lo que se haya averiguado: se ve siempre, sea de la fecha que sea, y se sigue
comparando con cada ficha y cada aviso nuevos. Si trae la matrícula de alguien sin ficha, dice de quién es. Lo que hay que regresar lleva a
quién y por qué, no se le acredita a nadie, y se cierra con el renglón del banco con el que salió. Es la única salida que no lleva
factura. No cuenta como ingreso, y todo queda en la carpeta de auditoría («Depósitos sin ficha»). **Límite:** se devuelve completo, en una
sola salida del mismo monto. **Por confirmar:** quién autoriza una devolución (hoy la anota contabilidad, y el dinero se mueve en el
banco), y si la Facultad puede regresarla de esa cuenta.

**Auditorías** (lo dijo ese día): cada ingreso necesita su **recibo oficial** y sus evidencias; factura no. La evidencia ya queda
junta en la ficha: el renglón del banco, la foto del ticket, quién validó, quién concilió, la constancia y el recibo oficial.
El recibo **se hace en un sistema de la Universidad**; aquí solo se guardan su número y su PDF, y la lista «Sin recibo» dice
cuáles faltan.

**Alumnos, exalumnos y externos** (lo dijo ese día): también se venden cursos y servicios a gente de fuera, sin matrícula, y
hay que distinguir quién paga. Una **constancia nunca se le vende a alguien que no sea alumno**: cada servicio dice a quién se
le cobra, y nace solo para alumnos. La ficha guarda el tipo, porque quien hoy es alumno después será exalumno.

**Tipo Dolibarr** (lo pidió ese día, para ir agregando módulos): los servicios se cargan antes y el cobro se arma como un
pedido, con varios renglones y cantidades. Los clientes sin matrícula están en una sola lista de **terceros**
(`pagos.Tercero`), donde cada quien se registra una vez; los proveedores están en esa misma lista (sección 10).

**Quien paga valida lo que otra persona le cargó** (lo pidió ese día): también los externos, con un enlace que se les manda por
WhatsApp o correo. Es el mismo `/avisar` de su ficha: dice si está bien o qué está mal antes de pagar.

**Entrega de la constancia** (también lo pidió ese día): la hace la secretaria, como siempre, y la deja «No pagada»; en la
ficha elige cuál se entrega. Al validar el pago se libera sola y el alumno la descarga en `/avisar`. Solo se automatizó la
entrega: que el sistema la redacte sin que nadie la revise se propuso no hacerlo, porque un dato mal saldría ya en un
documento oficial.

**Lo ya pagado que falta entregar** (27 de diciembre de 2026): si alguien paga una constancia que nadie ha hecho, sale en «Por
entregar» de Fichas de pago, primero quien lleva más tiempo, y en Inicio se ve cuántos son. Cada concepto dice si «se entrega algo al
pagarlo» (las constancias ya vienen marcadas). Desde la ficha se hace el documento con todo puesto y queda ligado a su pago; lo que no
sale de Trámites (una credencial, un diploma) se anota a mano. Si se cancela uno ya pagado, se le vuelve a deber, y el nuevo no se cobra
otra vez. **Por confirmar:** a quien pagó una constancia y después se le venció la cuota, el sistema no deja hacérsela hasta que se ponga
al corriente; ¿así se queda, o se le entrega porque ya la pagó?

En pantalla, **ficha de pago** es la hoja que da la facultad y **ticket**, el papel que da el banco. Lo de abajo es lo que se
planeó al principio; donde dice «recibo» u «orden» es la ficha.

- **Recibos:** por matrícula, elegir el concepto y sacar la ficha en PDF con su referencia.
- **Confirmar pagos:** buscar por referencia o matrícula y cotejar fecha, monto y clave contra el estado de cuenta. Si algo no
  cuadra, pide el motivo. Se puede anular, y queda registrado.
- **Depósitos:** los del banco por día, con su total, y los que no corresponden a ninguna orden (duplicado, sin identificar,
  por devolver). Ya están, en Conciliación.
- **Sin pagar:** cuánto falta por cobrar, por concepto y por alumno. Ya está, en Adeudos.
- **Documentos por elaborar:** lo ya pagado que falta entregar. Ya está, en «Por entregar» (abajo).
- **Conceptos y precios:** el administrador y, con su permiso (`pone_precios`), el secretario administrativo.

**Permisos:** `usa_pagos` (hacer fichas), `confirma_pagos` (caja: validar, anular y ver el corte), `concilia_pagos`
(contabilidad: cotejar con el banco y ver el corte), `carga_adeudos` (cargar y quitar lo que deben los alumnos; condonar es
solo del administrador), `pone_plazo` y `pone_precios` (el secretario administrativo: los días para pagar la cuota, y los
conceptos con sus precios; van aparte) y `ve_cuentas` (también suyo: ver qué entró, qué salió y qué no cuadra). Caja y contabilidad van separados para que quien recibe el dinero no sea quien lo
coteja; lo conciliado, caja no lo anula.

**Reglas que ya están decididas** (en `docs/requisitos.md` del portal):

- Referencia de 15 dígitos: año (2), concepto (2), matrícula (8), consecutivo (2) y verificador de Luhn. Nunca se reutiliza.
- Vence a las 72 horas; la de la cuota interna, al acabarse su plazo; las inscripciones, a los 5 días hábiles. Máximo 2 órdenes pendientes por alumno y concepto.
- Nada se acredita solo. Una orden no se paga dos veces y un depósito no paga dos órdenes.
- El precio se copia a cada renglón de la orden: cambiar el catálogo no altera lo ya entregado.

**Notas técnicas:**

- El paso 1 está en `backend/pagos/` y `frontend/src/pages/Pagos.tsx`. Para lo que falta del 3, tomar del portal
  `elaboracion.py`, con sus pruebas.
- No hay campo de estado: «por pagar», «vencida» y «pagada» salen del pago y del plazo. Los días festivos no se descuentan.
- Usar el `Alumno` de este sistema (`constancias.Alumno`). Su matrícula admite 20 caracteres y la referencia solo 8 dígitos:
  si no cabe, avisar en lugar de fallar.
- Las fotos del ticket están en `FotoTicket`. La entrada propia del alumno es del portal (sección 6).
- La cuenta de banco la pone el administrador en «Cuenta de banco» (`/administracion/cuenta-de-banco`; pidió la pantalla el 28 de diciembre
  de 2026), con el código de su app. Cada cambio es un renglón nuevo de `CuentaDeBanco`. Mientras no haya ninguno vale la de las variables de
  entorno (`CUENTA_BENEFICIARIO`, `CUENTA_NUMERO`, `CUENTA_CLABE`); nunca va en el código. En la carpeta de auditoría las fichas salen con la
  cuenta de hoy: si algún día se cambia a medio periodo, usar la que valía entonces.
- Propuesta, sin confirmar con la persona: si en Trámites se escribe **a mano** como recibo una referencia de este módulo,
  comprobar que esté pagada y que sea de ese alumno.

**Por confirmar:** qué más se guarda de un cliente (RFC, teléfono, correo); si hacen falta descuentos o un precio distinto
al del catálogo; si bastan 99 servicios (la clave va en dos dígitos del número de ficha); quién suple
a quien confirma los pagos.

## 2. Extracurriculares

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Extracurriculares», apagado; `backend/extracurriculares/`, `/extracurriculares`, `/liberacion-ae`, `/reportes-ae` y pestaña «Extracurriculares» en `/alumnos`).

- **6 áreas oficiales precargadas** (editables en tope y estado, conservadas al vaciar documentos): Salud y Deporte, Arte y Cultura, Medio Ambiente y Sustentabilidad, Responsabilidad Social y Derechos Humanos, Actividades Académicas de Formación e Investigación y Desarrollo (40 h de tope cada una).
- **Conteo combinado con tope por área**: las horas válidas se acumulan entre las 6 áreas; cada **40 h válidas** acreditan el siguiente nivel secuencial **AE1 → AE6** (máx. 240 h). Si se superan las 40 h de un área, el excedente **se pierde** y no se suma a otro nivel.
- **Aviso sin bloqueo**: si un alumno ya cubrió las 40 h de un área (o las 240 h totales), el sistema le avisa claramente que las horas adicionales no se contabilizarán, **pero le permite inscribirse**.
- **Liberación AE1–AE6**: secuencial, individual o masiva, con **máximo 2 liberaciones por semestre** (`YYYY-1` o `YYYY-2`) y constancia en PDF (`AE-XXXX`).
- **Aprobación y permisos**: `usa_extracurriculares` (proponer actividades pendientes, gestionar sesiones/inscripciones/asistencia en las suyas), `coordina_extracurriculares` (aprobar/rechazar/cancelar, áreas, avance y rezago en Excel) y `libera_extracurriculares` (también aprueba actividades y libera AE1–AE6). Administrador recibe los tres.
- **Integraciones**: buscador universal, expediente 360°, Excel ARCO (`privacidad/expediente.py`), Tablero ejecutivo e informe PDF, `DominioAlumnosMiddleware` y limpieza en `vaciar_documentos`. Se arranca en limpio sin migrar datos previos.

## 3. Mantenimiento: equipo, preventivo e insumos

**Limpieza** (la pidió la persona el 27 de diciembre de 2026: que los docentes metan órdenes de limpieza): es la misma lista que las
fallas, con su propio botón y sin preguntar el tipo. Los docentes entran con el grupo «Docentes». **Por confirmar:** si a la limpieza la
atiende otra persona que no deba ver las fallas; hoy es un solo permiso, y la lista se puede ver separada. Sus cuentas se crean una por
una en Usuarios.

**Rutinas (TPM)** (las pidió la persona el 27 de diciembre de 2026: «para limpieza y mantenimiento algo de TPM»). Del TPM se tomó lo que
le sirve a una facultad: cada quien cuida su equipo (la rutina se le encarga al docente de ese taller), lo preventivo tiene fecha, lo que
sale mal se reporta en el momento y se mide si se cumple. No se tomó la medida de producción de las fábricas (OEE). **Límites:** no conoce
días festivos ni vacaciones (se pausa a mano), y si se cambia cada cuánto toca, los 30 días anteriores se miden con lo nuevo.
**Por confirmar:** si quiere la foto de cómo quedó, y la hoja impresa para pegarla en el taller.

**Hecho (26 de diciembre de 2026), falta su visto bueno: Equipo y talleres.** Qué hay en cada taller, su número de inventario y
las materias que lo usan. La falla se reporta desde el equipo, y está por reparar mientras tenga una abierta. Cada avance puede
llevar lo que costó. Arriba sale, por taller, cuánto hay, cuánto falta reparar y lo gastado. No se borra: se da de baja con su
motivo.

**No es el inventario oficial** (lo aclaró la persona ese día): saber qué hay y quién es el responsable de cada cosa es de
**Activo Fijo**. Aquí solo se lleva qué sirve, qué falla y cuánto cuesta repararlo, con el número que ellos le dan.

**Límites:** el equipo se captura uno por uno, y las materias son texto libre hasta que exista su módulo. El costo se escribe a
mano: no sale de la orden de compra.

**Insumos, hecho (27 de diciembre de 2026), falta su visto bueno.** La persona lo pidió «así como lo hace Dolibarr», y de ahí se tomó:
existencias por almacén, movimientos que no se borran, límite de alerta y cantidad deseada, lo que viene en camino, la reposición que
propone cuánto pedir y el inventario físico. El catálogo es el de Productos y compras (sección 10), y cada recepción confirmada es una
entrada. **Se dejó fuera:** el valor de lo que hay, lotes y caducidades, código de barras, convertir solo de caja a pieza, decir qué
insumos se usaron en cada falla y subirlos desde Excel: se agregan uno por uno.

**Activo Fijo lleva su lista en un sistema de la Universidad** (lo confirmó ese día): aquí no va el responsable de cada equipo.

**Por confirmar:** qué columnas trae esa lista, para subirla de una vez; qué insumos se controlan, en qué almacenes, y si alguien más que
quien atiende mantenimiento los entrega.

## 4. Materias y horarios

La persona pidió no solo pasar aquí `sistema-horarios`, sino mejorarlo. Es para el semestre de **agosto de 2027**: hay hasta mayo para
pulirlo, y desde mayo se hacen pilotos (lo dijo el 26 de diciembre de 2026).

| Paso | Qué | Estado |
|---|---|---|
| 1 | Las materias de cada plan (a mano o desde su Excel), los grupos de una carrera, que se abren ya con sus materias y preguntan por las optativas, y quién da cada una, con las horas de cada docente | Hecho; falta el visto bueno |
| 2 | Materias equivalentes (`/equivalentes`): el sistema propone las que se llaman igual en otro plan y una persona lo confirma; las que no se llaman igual se juntan a mano. Cada grupo dice qué grupos de otra carrera llevan la misma ese semestre | Hecho; falta el visto bueno |
| 3 | Salones (`/salones`), y el horario a mano (`/horario`) sin que choquen docente, salón ni grupo: se elige materia y salón, se tocan las horas y donde no cabe dice por qué. Dos grupos pueden tomar juntos una equivalente. También se ve el de un docente y el de un salón | Hecho; falta el visto bueno |
| 4 | Que el sistema lo arme solo (`/armar`), corregirlo a mano y publicarlo, con su hoja por grupo, docente y salón. Cada docente dice a qué horas puede y qué prefiere, y ve el suyo (`/mi-horario`) | Hecho; falta el visto bueno |
| 5 | La encuesta (`/encuesta-de-materias`): en su página, al alumno se le avisa que se van a abrir materias con costo, intrasemestrales o intersemestrales, y dice cuáles llevaría. Se ve cuántos y quiénes, y se les dice cuáles ya es seguro que se abren | Hecho; falta el visto bueno |
| 6 | Que el alumno se apunte y pague: en la que ya es seguro que se abre pulsa «Apuntarme», le queda por pagar como todo lo que debe, y al validarse su pago su lugar es seguro. Se ve cuántos se apuntaron, cuántos pagaron y cómo va cada uno | Hecho; falta el visto bueno |
| 7 | Ponerle a cada una docente, salón y hora: al decir que se abre nace su grupo, y se ponen donde los demás, sin que choquen. El alumno lo ve en su página y el docente en «Mi horario» | Hecho; falta el visto bueno |

El 2 y el 5 los pidió la persona el 26 de diciembre de 2026, «para un futuro o tener en cuenta». Las equivalentes van antes que los
salones porque dicen qué grupos de distintas carreras podrían tomar juntos una clase. Una **intrasemestral** es una materia que no se
ofertó y que el alumno solicita porque no se abrió. Qué se oferta ya se sabe: es lo que llevan los grupos abiertos.

**La encuesta es para avisarles** que se van a abrir materias extraordinarias, y **esas tienen costo** (lo dijo la persona el 27 de diciembre de
2026). Las del semestre se llaman **intrasemestrales**; las que van al final de junio, **intersemestrales**. Pidió una
encuesta para cada una, y dejar el nombre de intersemestrales «por si algún día me autorizan inviernos»: por eso sirve también en agosto –
diciembre. Cada una lleva su último día y su precio (de Conceptos y precios). De intrasemestrales salen las que ningún grupo lleva; de
intersemestrales, todas las del plan. Contestar no inscribe ni cobra.

**Apuntarse sí cobra** (lo pidió la persona ese mismo día). Queda como un adeudo más del alumno, con el concepto de la encuesta: no hay otro
camino de cobro. Mientras no contesta las dudas de abajo, se hizo así: un precio por materia; no se exige un mínimo de alumnos, solo se ve
cuántos van; el lugar es seguro al validarse el pago; quien arma los horarios dice cuáles se abren. Se puede poner un último día para
apuntarse. Quien debe la cuota vencida no se apunta. Quien se arrepiente se quita solo si no tiene ficha, y a quienes no pagan los quita el
personal, de una vez. Si ya no se abre, se les quita el cobro, menos si alguien ya pagó o tiene su ficha: primero se resuelve eso en Pagos.

**Su docente, salón y hora** (paso 7). Las intrasemestrales van en el semestre, así no chocan con las demás clases. Las intersemestrales van
aparte, en «Verano» o «Invierno», y ahí no hay tope de horas a la semana, porque no se sabe cuántas semanas duran. Lo que se pone a mano se ve en
ese momento. **Límites:** es un solo grupo por materia; no se avisa al alumno si cambia el horario, ni si dos a las que se apuntó son a
la misma hora; y las intersemestrales se ponen a mano, el sistema no las arma.

**Las materias a ofertar deben estar cargadas desde un principio** (lo pidió ese día). No se encontraron publicadas: falta que mande el
Excel de cada plan, para dejarlas ya puestas, o que las suba en Materias.

**Qué cambia respecto al otro:** allá se capturaba cada materia de cada grupo; aquí los grupos de una carrera se abren juntos y
ya traen las de su semestre. Los docentes son los de Empleados: no hay otra lista. El Excel es el mismo «Formato de plan de estudios».

**Cómo lo arma** (`backend/horarios/armar.py`): con el mismo motor que `sistema-horarios`, CP-SAT de OR-Tools (programación con
restricciones), pero en tres pasos para que no tarde tanto: primero en qué turno va cada grupo y qué equivalentes toman juntos; luego día,
hora y laboratorio, de unos cuantos grupos a la vez y mejorando por partes; al final, el aula. Lo que pidió la persona el 27 de
diciembre de 2026:

- **No busca docente: ya están asignados.** Quién da cada materia se dice en el grupo; si nadie lo dijo y solo uno la tiene anotada, es él.
  Si la dan varios o nadie, se avisa y lo pone una persona. A quien lleva más horas de las que da, también se le avisa.
- **No debe quedar ninguna materia sin asignar**: es lo que más pesa. Si algo de plano no cabe, dice qué y por qué, y lo vuelve a decir junto
  al botón de publicar.
- **Hoy hay dos turnos y se busca tener tres**, aprovechando mejor las aulas. El matutino empieza a las 7:00; el vespertino, idealmente, a
  las 12:00, y el nocturno, a las 17:00. Pueden empezar antes o terminar después, **pero sin tanta distancia**: hasta dos clases (1 h 40).
  Uno de la noche nunca entra en la mañana. «Cómo quedó» dice qué tanto se usan las aulas en cada turno, para comparar.
- **Una hora libre para comer** en cada grupo: deseable, no obligatoria.
- **Junta solo a grupos de varias carreras** en una materia equivalente, si la da el mismo docente, van en el mismo turno y caben. Si no caben
  en el laboratorio, toman junta la teoría y cada grupo su práctica.
- **Que el alumno pueda llevar la materia con otro docente** sin que se le empalme con las demás de su grupo: se busca en los grupos que
  llevan la misma o una equivalente, y si no se acomoda no pasa nada. Cada materia del grupo dice en qué otros se podría llevar y si se empalma.
- **El docente puede tener turno partido**, en la mañana y otra vez en la tarde: no siempre es continuo.
- **Los grupos cambian de salón**, para que las aulas grandes sean de los grupos grandes. Las prácticas van en su laboratorio y de corrido.
- **La preferencia del docente se busca, pero no obliga**: a qué horas, y de cuántas horas seguidas quiere cada materia. Al final se dice a
  quién no se le cumplió. Las horas en que **no puede** sí se respetan siempre.
- **Cada materia puede ir en ratos de una, dos, tres o más horas**, según las que lleva. Manda el límite de la materia, luego lo que
  prefiere su docente, y si nadie dice nada decide el sistema.
- **Cuántos alumnos se esperan** en cada semestre lo propone el padrón (los que hoy van uno antes) y se corrige a mano.

Lo puesto a mano no se mueve, y publicado ya no se puede volver a armar sin dejar de publicarlo. Va en un proceso aparte, con menos
prioridad, para no frenar a los demás.

**Lo que se midió** con un semestre inventado del tamaño de la FIME (52 grupos, 312 clases, 1,456 horas a la semana, 85 docentes ya
asignados): en unos dos minutos, con dos turnos puso todas las horas; con tres, 1,446, y se comprobó aparte que las otras 10 no cabían de
ninguna forma con los docentes y las horas de esa prueba. Sin un solo choque y sin poner a nadie a una hora en que no puede. Nueve de cada
diez materias (con dos turnos, tres de cada cuatro) se podían llevar con otro docente sin empalmarse. Usa unos 450 MB de memoria mientras lo
arma: por eso solo se arma un semestre a la vez, y el servidor debe tener al menos 2 GB. El uso de las aulas en esa prueba, solo como
ejemplo: con dos turnos, 72 y 76 %; con tres, 53, 62 y 58 %.

**Límites:**

- Una materia común a varias carreras se captura en cada plan.
- Para juntar a dos grupos, tiene que saberse cuántos alumnos se esperan en cada uno y cuántos lugares tiene el aula. Los que ya van juntos a
  mano se respetan.
- No divide a un grupo que no cabe en su laboratorio: lo pone en el más grande y lo dice.
- El padrón no trae la carrera: los alumnos que no la tienen anotada no se cuentan en los esperados, y se dice cuántos son. El administrador,
  Control Escolar y Secretaría Académica la ponen en Alumnos, a uno o a varios juntos (28 de diciembre de 2026).
- Puede dejar algunas horas sin poner; de cada una dice por qué. Se ponen a mano o se vuelve a armar.
- Al abrir, pregunta por las optativas de ese semestre; las de otro semestre se agregan después, en el grupo.

**Clases de 50 minutos** (lo dijo la persona el 27 de diciembre de 2026). Se pusieron seguidas, desde las 7:00 y hasta las 21:10, de lunes a
sábado: falta que confirme si son así o si hay receso (las horas de los turnos que dio, 7:00, 12:00 y 17:00, cuadran con clases seguidas).

**Por confirmar:** eso; hasta qué hora va cada turno (se propuso 7:00 a 12:50, 12:00 a 17:50 y 17:00 a 21:10); cuántas horas da cada
docente; en qué laboratorio va cada práctica; y de las intrasemestrales e intersemestrales, quién las autoriza, cuánto cuestan (se puso un precio por
materia), si piden un mínimo de alumnos, si se paga completo antes de empezar, cuántas semanas duran y cuántas horas a la semana son las intersemestrales, si alguna
necesita más de un grupo y si la Universidad ya tiene un trámite para eso.

## 5. Docentes

La persona pidió empezar este módulo el 27 de diciembre de 2026. Iba dentro de «Materias y horarios»; el 28 de
diciembre de 2026 pidió separarlos («módulos diferentes, aunque estén unidos»): cada uno se enciende y da sus permisos por su lado, y usan
los mismos datos. Por pasos:

| Paso | Qué | Cómo va |
|---|---|---|
| 1 | Su horario, y decir a qué horas puede (`/mi-horario`; sección 4, paso 4) | Hecho; falta el visto bueno |
| 2 | La carta descriptiva y la planeación de clase, hora por hora, de cada materia (`/mis-planeaciones`), y ver cómo va cada docente (`/planeaciones`) | Hecho; falta el visto bueno |
| 3 | Las reuniones de su academia (`/academias`): verlas en Inicio y en el Calendario, y confirmar si va | Hecho; falta el visto bueno |
| 4 | La asistencia (`/asistencia`, `/mi-asistencia`), con un checador enlazado al sistema (`/checadores`) | Hecho; falta el visto bueno |

**No se piden exámenes ni materiales.** Así lo decidió la persona ese día, para que no se filtren: solo cartas descriptivas y planeación. Por eso no
se sube ningún archivo.

**La planeación.** Sigue el documento de la SEP para la convocatoria de Perfil Deseable 2026
([Estructura del syllabus](https://dgesui.ses.sep.gob.mx/sites/default/files/2026-05/Estructura_Syllabus.pdf)): formato libre, con datos generales,
objetivos, temas, metodología, evaluación con su ponderación y recursos, desarrollado en **cada una de las clases** del curso, con el nombre de la
institución y la firma del docente. Los datos generales los pone el sistema. Es una por materia aunque la dé en varios grupos o sea equivalente en
otra carrera. Se escribe en pantalla, copiando de la hora anterior, o en un Excel con un renglón por hora; el mismo Excel sirve para traer la del
semestre pasado o la de otro docente.

**Las academias.** Sus miembros pueden cambiar cada semestre (lo dijo la persona el 28 de diciembre de 2026): cada semestre tiene los suyos y se
conserva quiénes eran antes. Al empezar uno se traen las del anterior con su gente, y solo se cambia a quien ya no esté o entre.

Como no se dijo quién convoca, puede hacerlo quien coordina cada una y también quien arma los horarios, que es quien las agrega.
El camino: se convoca (el sistema avisa, sin impedirlo, quién da clase a esa hora y si el día es inhábil) → cada docente dice si va → ese día, o
después, se pasa lista y se escribe qué se trató y qué se acordó → sale la **minuta** con folio, la misma de «Oficios y minutas» (sección 17), que se
corrige hasta que ahí la aprueben. Se convoca a los miembros del
semestre en que cae ese día. Si cambia el día o la hora, se vuelve a preguntar. Donde se prueba no se mandan correos: hay un botón que abre
WhatsApp con el mensaje listo. A los PTC, haber ido les cuenta solo como evidencia, con su hoja de participación (sección 19). No se suben archivos, y
la pantalla pide no escribir preguntas de exámenes. No aparta el salón: eso es de Reservas.

**La asistencia.** Hoy sale del reloj checador y de una lista que firman, y la persona quiere algo más moderno, con un checador enlazado al sistema
(lo dijo el 28 de diciembre de 2026): **«un checador físico que se va a conectar por red para darnos la información»**. El aparato manda solo cada
registro y, como el sistema ya sabe el horario, dice qué clases no tienen registro y cuáles empezaron tarde.

- **Qué pedir al comprarlo:** de asistencia (no solo de control de acceso), con **ADMS** (servidor en la nube), **HTTPS** y red por cable o wifi. Es el
  protocolo de ZKTeco, el que más se vende en México. Conviene probarlo antes de pagar varios. Hikvision y otras marcas usan otro: habría que hacerlo.
- La huella o el rostro se quedan en el aparato; aquí solo llega quién y a qué hora. Aun así, la Facultad los estaría guardando: lo debe ver la
  Unidad de Transparencia antes de usarlo. Con tarjeta no hace falta.
- Una tableta que muestra un código, y que el docente escanea con su celular, quedó como repuesto. Si no se quiere, se quita.

- Un registro basta para las clases seguidas; con más de una hora libre en medio, se registra otra vez. La salida no se revisa.
- A quien no reconoció el checador lo anota quien lleva la asistencia («Sí la dio»), en vez de la lista que se firma.
- Si convive con otro reloj sin red, se sube su archivo y se junta con lo demás.
- El docente justifica desde su celular (comisión, permiso, la repuso…) y una persona lo acepta o dice por qué no. Nadie revisa lo suyo.
- Cambiar el horario a medio semestre no cambia la asistencia de antes. Los inhábiles y vacaciones del calendario no cuentan.
- Límite conocido: el protocolo solo reconoce al aparato por su número de serie, así que ese número no se comparte.

Las reglas de tolerancia y retardos de la UAdeC no se encontraron publicadas: se propusieron 10 minutos y se cambian en «Días de clase». El sistema
no descuenta ni sanciona nada; solo dice qué hay registrado.

**Por confirmar:** cuántas semanas de clase tiene el semestre (se pusieron 16 y se cambia al pedirlas); hasta cuándo se piden; si alguien tiene que
aprobarlas; si la UAdeC tiene su propio formato de carta descriptiva; qué academias hay, con quién
coordina y quiénes forman cada una. De la asistencia: cuántos minutos de tolerancia y si se llega a contar como falta; si hay que registrar también la
salida; quién la lleva y acepta las justificaciones; si la Universidad exige el suyo; la marca y el modelo del que se va a poner; y si después se
usa también para el personal administrativo.

## 6. Portal de los alumnos

**Primera versión, hecha** (módulo «Solicitudes en línea», página `/alumnos`): el alumno crea su contraseña con un código, pide
su documento, la secretaria lo revisa y lo hace, él valida su ficha, la paga y lo descarga. Es una entrada separada de la del
personal: un alumno nunca llega a las pantallas internas. Cómo funciona, en el `README.md`.

- **El código para entrar** lo da la secretaria en ventanilla, viendo la credencial, o se reparte en papelitos por carrera y
  semestre («Hojas de códigos»), para que no se hagan filas en enero y agosto. Por correo ya está hecho, pero necesita un
  servidor de correo y que el padrón traiga el del alumno.
- **La cuenta se conserva** al egresar o causar baja (lo pidió la persona): sigue entrando, con las condiciones de un exalumno.
  Un egresado puede pedir la de terminación y la de no adeudo; quien causó baja, la de estudios parciales.
  Las hojas de códigos solo sacan a los nuevos, los que todavía no tienen cuenta.
- **Lo que le carga otra persona** también lo ve ahí, y lo valida o dice qué está mal antes de pagar.
- **Los externos no llevan cuenta:** validan con el enlace de su ficha (sección 1).

- **Qué ve cada perfil** (alumno, exalumno o externo) lo elige el administrador. Un externo ve sus servicios en `/servicios`, sin
  cuenta; nunca una constancia.
- **Las becas** se solicitan con la secretaria, llevando la convocatoria: se lo dicen su página, su ficha y su enlace.
- **Dirección propia:** la persona confirmó otro subdominio para alumnos y externos, en el mismo servidor y con la misma base de
  datos (`DOMINIO_ALUMNOS`). Ahí no existe la entrada del personal. Los QR de los documentos ya emitidos no cambian. Donde
  se entra por IP no se usa.

**Después:** su avance de extracurriculares, cuando exista ese módulo; avisarle por correo que ya está lista; que un externo
también pida desde `/servicios` (hoy solo los ve y acude a la Facultad).

**Por confirmar:** el horario de atención y cuánto tarda la revisión, para decírselo al alumno cuando avisa; si los alumnos
usan el correo del padrón y si hay matrículas de más de 8 dígitos.

## 7. Cursos en línea y diplomados

**Hecho (28 de diciembre de 2026), falta su visto bueno** (módulo «Cursos y diplomados», apagado; `backend/cursos/`, `/gestion-cursos`, `/inscripciones-cursos`, páginas públicas `/cursos` y `/constancia-curso/:codigo`, y pestaña «Cursos» en `/alumnos`).

- **Catálogo inicial limpio**: no siembra cursos ni diplomados precargados en migraciones.
- **Acceso dual, recuperación y cambio de contraseña**: los alumnos ingresan con su sesión de `/alumnos`; las personas externas crean su cuenta con correo y contraseña (`CuentaExterna` vinculada a `pagos.Tercero`, cookie HttpOnly + CSRF, sin acceso a `/api/portal/`). Incluye recuperación con código de 8 dígitos hasheado (`CodigoRecuperacionCurso`: 30 min por correo o 24 h generado por coordinación, máx. 5 intentos, rota `sello` al restablecer) y cambio de contraseña autenticado conservando la sesión actual.
- **Cobro diferenciado, inscripción masiva y liberación de fichas vencidas**: admite `concepto` para alumnos/exalumnos y `concepto_externo` opcional para externos (`concepto_para(es_externo=...)`). Un curso sin concepto aplicable es gratuito; uno con costo genera una `pagos.Ficha` y mantiene el aula bloqueada en `pendiente_pago` (incluyendo avisos, mensajes y sesiones) hasta que Caja valide el pago. Si la ficha vence sin pago ni aviso (`ficha_vencida`), puede regenerarse desde el aula y coordinación (o el propio intento de inscripción cuando el cupo está lleno) libera las vencidas. Soporta **inscripción masiva** de alumnos por lista de matrículas sin abortar todo el lote.
- **Aula enfocada con estante, materiales inline, avisos, sesiones, foro y Markdown seguro**: `/cursos` muestra el estante **«Mis cursos»** con barra de progreso y fechas. Dentro del aula: avisos fijados (`AvisoCurso`), índice lateral con lecciones, evaluaciones, proyecto, sesiones/asistencia (`SesionCurso` y `AsistenciaSesion`) y foro de dudas (`MensajeCurso`, general y por lección, con límite `cursos_mensaje` y borrado solo de mensajes propios), `MarkdownSeguro` (sin `dangerouslySetInnerHTML`, validando URLs `http://`/`https://` y etiquetando YouTube/Vimeo/Zoom/Meet/Teams sin `<iframe>` externo para preservar `POLITICA_CSP`), galería de imágenes inline (`blob:`), visor PDF alternable (`<iframe src={blobUrl}>` usando `frame-src blob:`), descarga segura de Office/ZIP/texto y navegación lineal completa (`← Anterior`, `Completar y siguiente →`, `Siguiente →`).
- **Carga directa de materiales, vista previa y edición completa**: `/gestion-cursos` destaca el botón principal **«Contenido y lecciones»** (con desplazamiento suave y guía de 3 pasos si el curso aún no tiene módulos), botón **«Ver como alumno»** (`VistaPreviaAulaCurso` en modal completo) y soporte de múltiples adjuntos por lección (`MaterialLeccion`: `.pdf`, `.pptx`, `.docx`, `.xlsx`, `.png`, `.jpg`/`.jpeg`, `.webp`, `.zip`, `.txt`, `.csv`; máx. 5 MB c/u y 15 por lección, sin SVG ni HTML, validando firmas, limpiando EXIF y verificando ZIP/OOXML). Los archivos pueden encolarse al crear una lección, subirse al editar o desde «+ Subir archivos» en la fila. Se conserva compatibilidad con `Leccion.archivo_pdf` y sus endpoints heredados. Incluye edición inline de módulos, lecciones (con vista previa Markdown), evaluaciones (asociables a un módulo) y preguntas con `explicacion` opcional. `PreguntaAlumnoSerializer` jamás expone `correcta` ni `explicacion`; el aula muestra `✓ Correcta` / `✗ Incorrecta`, historial de intentos y revela la explicación **únicamente** al aprobar o agotar intentos.
- **Sesiones, pase de lista y estadísticas**: `SesionCurso` y `AsistenciaSesion` recalculan automáticamente `asistencia_pct` y disparan cierre/constancia/badge al cumplir requisitos. Panel de estadísticas por curso (`estadisticas_curso`: tasa de terminación, avance promedio, calificación media, entregas pendientes, badges emitidas).
- **Seguimiento paginado, permisos por curso y duplicado**: `/inscripciones-cursos` incluye paginación real, filtro por origen, Excel con columnas `Avance %` y `Proyecto` respetando todos los filtros, nota de entrega visible al revisar, asistencia exacta 0–100 % y cancelación con motivo confirmado. `usa_cursos` permite además al `instructor_usuario` asignado gestionar módulos, lecciones, materiales, evaluaciones, preguntas, avisos, sesiones, pase de lista, respuestas del foro, revisiones, asistencia y cierre **solo en sus cursos** (403 en otros cursos y en acciones globales). `maneja_cursos` administra todo el catálogo y `duplicar_curso` (copia módulos, lecciones con PDF y materiales adjuntos, evaluaciones y preguntas con `explicacion` en borrador sin copiar inscripciones, avisos, mensajes ni sesiones).
- **Constancias QR e insignias Open Badges 3.0**: constancia PDF membretada con folio `CUR-XXXX` y código QR verificable públicamente en `/constancia-curso/:codigo` (funciona aunque el módulo se apague después) e insignia Open Badges 3.0 automática si `badges` está encendido.
- **Integraciones**: buscador universal (`CUR-`), Expediente 360°, portal `/alumnos`, hoja `"Cursos"` en ARCO, Inicio, Tablero (y PDF), `DominioAlumnosMiddleware` y `vaciar_documentos` (borra asistencias, sesiones, mensajes, avisos, inscripciones, códigos de recuperación y cuentas externas; conserva el catálogo de cursos).

## 8. Badges

**Hecho (28 de diciembre de 2026), falta su visto bueno** (módulo «Badges», apagado; `backend/badges/`, `/badges`, `/catalogo-badges`, página pública `/insignia/:codigo` y pestaña «Insignias» en `/alumnos`).

- **Catálogo inicial limpio**: no se siembran insignias precargadas en migraciones. La primera estrategia puede crearse directo en `/catalogo-badges` (por ejemplo, «Programador Jr. en Python» como referencia de uso).
- **Open Badges 3.0 completo**: `did:web` publicado en `/.well-known/did.json` (`JsonWebKey2020`, Ed25519), perfil del emisor (`/api/badges/publico/emisor/`), objeto `Achievement` por insignia, credenciales `OpenBadgeCredential` firmadas en JSON-LD (`DataIntegrityProof` `eddsa-jcs-2022`) y **VC-JWT (`EdDSA`)**, correo con hash `sha256$<hash>` y sal aleatoria.
- **PNG horneado y emblema FIME automático**: si una insignia no tiene PNG propio, el sistema genera uno 512×512 con estética FIME; si se sube uno (máx. 2 MB), se limpia y ajusta a 512×512. Al descargar el PNG de una credencial se incrusta el JSON-LD en el chunk `iTXt` (`openbadgecredential`).
- **Emisión individual y masiva**: hacia alumnos (por matrícula), empleados (por expediente) o personas externas, omitiendo duplicados vigentes y reportando errores por referencia. Evidencia opcional (`http://` / `https://` y nota).
- **Verificación pública y LinkedIn**: `/insignia/:codigo` valida firmas en vivo (sin exponer el correo), muestra estado (`vigente`, `vencida`, `revocada` o `alterada`), ofrece **«Agregar a LinkedIn»**, descargas (PNG OB 3.0, certificado PDF con QR, JSON-LD y VC-JWT) y comprobador de archivos PNG horneados o tokens VC-JWT.
- **Revocación trazable**: nunca se borra una credencial; revocar exige motivo y la publica en `1EdTechRevocationList` (`/api/badges/publico/revocaciones/`).
- **Llave criptográfica**: genera una llave Ed25519 con `python manage.py generar_llave_badges` y guárdala en `BADGES_LLAVE_PRIVADA` antes de emitir en producción (si falta, deriva de `SECRET_KEY` y la pantalla lo advierte).
- **Permisos e integraciones**: `usa_badges` (ver catálogo/emitidas y descargar) y `maneja_badges` (catálogo, subir imagen, emitir individual/masivo, revocar y Excel). Integrado en buscador universal (`BG-`), Expediente 360°, portal `/alumnos`, hoja `"Insignias"` en ARCO, Inicio, Tablero (y PDF), `DominioAlumnosMiddleware` y `vaciar_documentos` (borra `Credencial`, conserva `Insignia`).

**Por confirmar:** estrategia de insignias, criterios y vigencias (por ejemplo, «Programador Jr. en Python»), y responsable de custodiar `BADGES_LLAVE_PRIVADA` en producción.

## 9. Contabilidad de la FIME

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Contabilidad», apagado; `backend/contabilidad/`, `/contabilidad`, `/gastos-contables`, `/clasificacion-contable`).

- **Plan de rubros y centros de costo**: siembra 9 rubros iniciales (`4100`–`4300` ingresos, `5100`–`5600` egresos) y 6 centros de costo (`DIR`, `SA`, `SADM`, `TALLERES`, `LABS`, `ACADEMIA`).
- **Clasificación de ingresos y compras**: liga conceptos activos de Pagos (`ClasificacionConcepto`) con rubros de ingreso y órdenes de compra autorizadas (`ClasificacionOrden`) con rubro de egreso y centro de costo.
- **Gastos directos y comisiones bancarias (`GD-XXXX`)**: cubre comisiones del banco, servicios/suscripciones, viáticos y otros gastos con factura fuera de compras. **Nunca admite efectivo** (solo transferencia, cargo bancario, cheque o tarjeta), valida UUID fiscal único y acepta comprobante PDF (máx. 10 MB, `%PDF-`, `Cache-Control: private, no-store`).
- **Separación de funciones**: las comisiones bancarias (y lo que captura el administrador) quedan autorizadas directo; los demás gastos esperan autorización de una persona distinta con `autoriza_contabilidad`.
- **Conciliación bancaria real (archivo o manual)**: los gastos directos autorizados se ligan a salidas libres de `compras.Salida` del mismo monto y fecha igual o posterior, o se concilian manualmente (`conciliar-manual`, creando una salida `manual-directo` que se borra al desconciliar o anular); `pagos/entradas_y_salidas.py` los incluye en `_salio` para conservar la cuadratura exacta, y deshacer desde `compras.conciliacion` o anular el gasto libera o elimina la salida según su origen.
- **Cierres mensuales**: guarda instantánea de cifras (`ingresos`, `egresos`, `resultado_neto`, `banco`, `pendientes_conciliar`) y bloquea nuevas capturas, ediciones o anulaciones en meses cerrados; quien autoriza puede reabrir con motivo.
- **Estado financiero e integraciones**: desglose por rubro, centro de costo y mes, descarga en PDF membretado y Excel (4 hojas, sin caché), buscador universal (`GD-`), indicador en Inicio, sección en el Tablero (y su PDF), bitácora legible y limpieza en `vaciar_documentos` (conservando rubros, centros y clasificaciones de conceptos).
- **Permisos:** `usa_contabilidad` (consultar), `maneja_contabilidad` (catálogos, clasificar, gastos directos, comisiones, conciliar salidas, Excel y cerrar mes) y `autoriza_contabilidad` (aprobar gastos directos, anular autorizados y reabrir meses cerrados).

**Por confirmar:** si los rubros y centros de costo iniciales coinciden con el catálogo institucional, qué gastos fuera de compras requieren comprobante obligatorio antes de autorizarse y si conviene un calendario fijo para el cierre mensual.

## 10. Productos y compras

Lo pidió la persona el 26 de diciembre de 2026: un módulo para los productos y servicios que se compran o se venden, con órdenes
de compra.

**Primera versión, hecha** (`backend/compras/` y `frontend/src/pages/Compras.tsx`):

- **Un solo catálogo**, como en Dolibarr: cada producto o servicio dice si se vende, si se compra o las dos cosas. Es la misma
  tabla que «Conceptos y precios» (`pagos.Concepto`); lo que solo se compra no lleva precio ni clave, y no sale en Pagos.
- **Proveedores** en la misma lista que los clientes (`pagos.Tercero`), con RFC, teléfono y correo.
- **Números de parte**, el nuestro y el de cada proveedor (los pidió ese día): el nuestro es del catálogo y no se repite; el del
  proveedor se escribe en la orden y se recuerda para la siguiente. Cada producto dice a quién se le ha comprado y a cuánto.
- **Recepción confirmada** (también la pidió): cuánto llegó de cada cosa, cuándo, con qué remisión y quién la recibió. Puede llegar en
  partes, y lo que ya no va a llegar se cierra con su motivo. Una recepción mal anotada la quita quien autoriza.
- **Fotos de evidencia** (las pidió el 26 de diciembre de 2026): de que un servicio se hizo. Se toman al confirmar, hasta 5 por entrega, y
  son opcionales: dijo que «a veces», y que no siempre hay un antes, porque hay servicios que se compran nuevos.
- **Orden de compra**, con los pasos de Dolibarr (lo pidió así): por autorizar → autorizada → pedida al proveedor (cuándo, cómo y con qué
  número de pedido de él) → llegó una parte → recibida, o cancelada con su motivo. Lo autorizado ya no se cambia. Si alguien la
  cambia mientras otra persona la ve, no se autoriza lo que no se vio. Lo que se escribe por primera vez (proveedor o
  producto) se registra solo.
- **Solicitud de compra**, para que el flujo empiece donde nace la necesidad (la persona lo aprobó ese día): el área dice qué y para qué, la
  orden sale de ahí sin volver a capturar, y lo confirma al llegar quien lo pidió.
- **Permisos:** `usa_compras` (pedir y confirmar lo suyo), `maneja_compras` (hacer las órdenes) y `autoriza_compras` (autorizar, y
  cancelar lo ya autorizado). Nadie autoriza lo que él mismo pidió, hizo o cambió, salvo el administrador. Por lo mismo, con una orden
  autorizada los datos del proveedor solo los cambia quien autoriza.

**Quién hace qué** (100 trabajadores; administran tres personas):

| Persona | Le toca |
|---|---|
| Jefes de área | Pedir y confirmar que llegó |
| Contadora | Hacer las órdenes, guardar la factura, pagar y conciliar con el banco |
| Secretario administrativo | Autorizar todas las compras, sin importar el monto: una sola vez, para pedirlas y para pagarlas |
| Secretaria de caja | Validar lo que pagan los alumnos y los externos |

**Factura y pago del proveedor**, hecho. La persona lo decidió el 26 de diciembre de 2026: **la compra la aprueba una sola persona, y con eso
se pide y se paga**; al pagar no hay otra autorización. De cada factura se guardan **el PDF y el XML** (lo pidió ese día); los datos salen del XML. **No todas se pagan igual**
(lo explicó ese día): unas son de contado (PUE) y otras se hacen al entregar y se pagan después o en parcialidades (PPD); en estas, cada pago
espera el complemento que manda el proveedor, y se concilia con su factura. **Cada factura lleva
su comprobante de vigencia del SAT**, porque se lo piden (lo dijo ese día): lo saca una persona, con la página ya llena, y se guarda con la factura. **A veces se paga antes
de que manden la factura** (también lo dijo ese día): el pago se registra en la orden, se puede conciliar, y queda pendiente su factura, que al llegar se liga sola. Por lo mismo, lo facturado no pasa de lo autorizado sin quien autoriza, y pagar
antes de que llegue lleva su motivo. La factura y el pago no se borran: se anulan.

**Conciliar con el banco esos pagos**, hecho (sección 9). **La pantalla del secretario**, hecha: «Entradas y salidas», dentro de Pagos
(`backend/pagos/entradas_y_salidas.py`): qué falta autorizar, qué entró, qué salió y qué no cuadra. Solo se consulta y lleva su permiso aparte
(`ve_cuentas`): quien autoriza no valida ni concilia, y no ve qué alumno pagó en esos totales.

**Se dejó fuera, por ahora:** preguntarle al SAT sin una persona, comprobar que el papel que se sube sea de esa factura, el comprobante de vigencia de los complementos de pago, los días de crédito, registrar de una vez un pago que cubre varias facturas (se anota en cada una con la misma clave), existencias de lo que no es insumo (sección 3), comprar una misma cosa pedida en dos órdenes, cambiar una solicitud ya enviada (se
cierra y se hace otra) y avisarle por correo a quien pidió.

**Por confirmar:** a qué RFC tienen que venir las facturas, para no aceptar la de otro; si la Universidad pide su propio formato o folio; si hay cosas con IVA y sin IVA en una misma orden.

## 11. Protección de datos personales

La persona pidió el 26 de diciembre de 2026 irlo pensando, «porque me lo van a pedir», y el 27, seguir con ella.

La Universidad es pública, así que le tocan la [Ley General de Protección de Datos Personales en Posesión de Sujetos
Obligados](https://www.diputados.gob.mx/LeyesBiblio/pdf/LGPDPPSO.pdf), nueva desde el 20 de marzo de 2025, y la
[de Coahuila](https://www.congresocoahuila.gob.mx/transparencia/03/Leyes_Coahuila/coa251.pdf). Los textos legales los da la Universidad;
el sistema los enseña y guarda la prueba.

**La Universidad sí tiene aviso**, aunque la persona creía que no: [el general](https://www.uadec.mx/aviso-de-privacidad/) y [el integral y el
simplificado](https://www.uadec.mx/transparencia/acceso-a-la-informacion/53-aviso-de-privacidad-y-derechos-arco/), que su página de transparencia marca «en ajuste
y actualización». Según el buscador (no se pudieron abrir desde aquí), el general cita una ley estatal anterior a la de protección de datos de 2017, y los derechos ARCO
se piden en persona, en la Unidad de Transparencia o en la dependencia.

**Ya ayudaba:** permisos por persona, entrada en dos pasos, bitácora de cambios, y cuentas y dirección aparte para los alumnos.

**Hecho, falta su visto bueno** (módulo «Protección de datos», apagado):

1. **Aviso de privacidad** en `/privacidad`, en la página del alumno y donde un externo valida o paga su ficha; queda quién lo leyó, cuándo y qué
   versión. El texto es una propuesta nuestra: no se pudo comprobar aquí qué exige la ley nueva para el aviso simplificado.
2. **Derechos ARCO:** el alumno pide desde su página ver, corregir o borrar sus datos, u oponerse a un uso; una persona contesta y queda la
   fecha y la respuesta. Los 20 días hábiles para contestar se tomaron de un resumen de la ley (artículo 45).
3. **Quién vio los datos de quién:** la bitácora ya anota quién abre lo de una persona.

**Falta:**

4. **Cuánto se guarda cada cosa** (fotos, tickets, alumnos que ya no están) y borrarlo al vencer: necesita los plazos de la Universidad.
5. **Respaldos cifrados:** el sistema ya se respalda solo cada día, en la misma computadora. Falta guardar una copia en otro lado, y
   esa sí cifrada: hoy quien se lleve una tiene todo. Hay que acordar quién guarda la clave: sin ella no hay respaldo.

**Por confirmar con la Unidad de Transparencia de la Universidad:** si ese aviso sigue vigente y alcanza para este
sistema o hace falta uno propio, si el texto propuesto está bien, quién atiende las solicitudes, los plazos para contestar, guardar
y borrar, y si pide un documento de seguridad del sistema.

## 12. Laboratorios y talleres

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Laboratorios», apagado; `backend/laboratorios/`, `/laboratorios` y `/laboratorios/material`).

- **Catálogo prestable** por taller o laboratorio (opcionalmente ligado a un equipo de Mantenimiento), con código único y disponibilidad calculada desde los préstamos abiertos.
- **Préstamos y devoluciones** a un alumno **o** a un empleado (nunca ambos): descuento atómico de disponibilidad, filtros por pendientes, vencidos, incidencias y devueltos.
- **Devolver en partes**: si de cinco regresan tres, esos quedan devueltos y los otros dos se siguen debiendo; igual si uno llega roto.
- **Daño o extravío**: si se devuelve dañado y se marca «Reportar falla», abre una solicitud automática en Mantenimiento (si ese módulo está encendido). Quien tiene `maneja_laboratorios` da por resuelta la incidencia.
- **No adeudo**: con el módulo encendido, cualquier préstamo abierto, dañado o extraviado bloquea la constancia de no adeudo tanto en Trámites como en Solicitudes en línea. Los préstamos también aparecen en el expediente 360°, en la página del alumno y en el Excel de Protección de datos.
- **Permisos:** `usa_laboratorios` (prestar, recibir y consultar) y `maneja_laboratorios` (administrar el catálogo y resolver incidencias).

**Por confirmar:** qué talleres usarán primero el módulo, qué herramientas requieren préstamo registrado y si los alumnos verán un catálogo público.

## 13. Calendario interno y avisos oficiales

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Calendario y avisos», apagado; `backend/comunicacion/`, `/calendario` y `/avisos`).

- **Calendario interno**: fechas con categoría (día inhábil, vacaciones, plazo de cuota, exámenes, academia, acreditación, evento) y público (`todos`, `personal`, `docentes`, `alumnos`). Se abre de hoy en adelante.
- **Días inhábiles y recesos**: con el módulo encendido, los `inhabil` y `vacaciones` se descuentan en `habiles_despues` (fichas de inscripción, Atención y Privacidad) y evitan que las rutinas de Mantenimiento cuenten atraso durante recesos (`/api/mantenimiento/rutinas/receso/`).
- **Avisos oficiales**: con vigencia (`desde`/`hasta`), prioridad (los `importante` se destacan arriba en `/alumnos` sin cambiar de pestaña) y segmentación por público, carrera y semestre. Aparecen en Inicio del personal y en la página de los alumnos.
- **Permisos:** `usa_comunicacion` (ver calendario y avisos) y `publica_comunicacion` (crear, editar y borrar).

**Por confirmar:** el calendario oficial del ciclo 2027 para precargar festivos y vacaciones, y quién publica avisos por área.

## 14. Capacitación y certificaciones

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Capacitación», apagado; `backend/capacitacion/`, `/capacitacion`).

- **Registros por empleado/docente**: cursos, certificaciones, perfil PRODEP, SNI, seguridad en talleres u otros, con institución, horas, fecha de obtención y vencimiento opcional.
- **Evidencia en PDF**: se sube y consulta la constancia (máximo 5 MB, validación `%PDF-`, nombre saneado y descarga segura).
- **Alertas y acreditaciones**: resumen con horas del año, personal capacitado, constancias vencidas y por vencer en 60 días (también en Inicio), y exportación a Excel para carpetas de CACEI/SEAES.
- **Permisos:** `usa_capacitacion` (consultar registros, resumen y constancias) y `maneja_capacitacion` (capturar, editar, borrar, subir/quitar PDF y descargar el Excel).

**Por confirmar:** qué tipos de certificación pide cada carrera para su acreditación y quién resguarda las constancias actuales.

## 15. Atención a alumnos

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Atención», apagado; `backend/atencion/`, `/atencion` y pestaña «Atención» en `/alumnos`).

- **Buzón con folio (`AT-XXXX`)**: los alumnos abren dudas, quejas o sugerencias (máximo 5 sin contestar por alumno) eligiendo tipo (`duda`, `queja`, `sugerencia`) y tema (`tramites`, `pagos`, `horarios`, `infraestructura`, `becas`, `otro`).
- **Hilo bidireccional y plazo**: SLA interno de 5 días hábiles (`habiles_despues`, respetando recesos si «Calendario y avisos» está encendido). Al responder el personal pasa a `respondida` y registra `respondido`; si el alumno replica, vuelve a `en_atencion` y el plazo empieza otra vez. No se cierra un caso sin haberlo contestado.
- **Canalización institucional**: aviso visible tanto en `/alumnos` como en `/atencion` indicando que las denuncias por acoso, violencia o discriminación **no** se atienden por este medio y deben canalizarse a la Defensoría / Protocolo de la UAdeC.
- **Integraciones**: buscador universal (`AT-`), expediente 360° del alumno, KPI de abiertos/vencidos en Inicio, hoja «Atención» en el Excel ARCO (`privacidad/expediente.py`) y limpieza en `vaciar_documentos` (borra respuestas y casos antes de `Alumno`).
- **Permisos:** `usa_atencion` (consultar bandeja, resumen y responsables) y `atiende_atencion` (asignar responsable, responder y cerrar).

**Por confirmar:** quién atiende cada tema, si el plazo de 5 días hábiles se ajusta, y si más adelante se agrega agenda de citas para ventanilla.

## 16. Tablero de la dirección

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Tablero», apagado; `backend/tablero/`, `/tablero`).

- **Resumen consolidado (`GET /api/tablero/resumen/`)**: agrupa solo los módulos encendidos (`tramites`, `pagos`, `mantenimiento`, `compras`, `laboratorios`, `atencion`, `capacitacion`) y compara contra el periodo previo de la misma duración.
- **Pagos**: lo cobrado sale del corte de caja, para que Dirección y caja digan lo mismo.
- **Mantenimiento y talleres**: incluye desglose de reportes e inversión registrada por taller/lugar y porcentaje de cumplimiento de rutinas TPM en los últimos 30 días.
- **Informe ejecutivo PDF (`GET /api/tablero/informe.pdf`)**: hoja membretada lista para junta o archivo, con `Cache-Control: private, no-store`.
- **Permisos:** `usa_tablero` (ver el tablero y descargar el informe en PDF).

**Por confirmar:** si Dirección desea destacar 5 o 6 indicadores fijos al principio o programar envío mensual del informe.

## 17. Oficios y minutas

**Hecho (27–28 de diciembre de 2026), falta su visto bueno** (módulo «Oficios y minutas», apagado; `backend/oficios/`, `/oficios`, `/minutas`, `/acuerdos`).

- **Series y folio consecutivo anual**: siembra cuatro series iniciales (`FIME/DIR`, `FIME/SA`, `FIME/SADM`, `FIME/REC`) y genera folios `{prefijo}/{consecutivo:04d}/{anio}` de forma atómica con bloqueo de la serie (`select_for_update`), reiniciando el consecutivo cada año.
- **Redactor de oficios libres tipo Word (`EditorOficio.tsx`, `HojaOficio.tsx`)**:
  - **Borradores sin folio**: los borradores (`folio=None`, `consecutivo=None`) se editan y eliminan libremente sin consumir folio; solo al pulsar **«Emitir oficio»** / **«Emitir y asignar folio»** se asigna el consecutivo atómico.
  - **Formato rico seguro**: barra de herramientas con negritas (`Ctrl+B`), cursivas (`Ctrl+I`), subrayado (`Ctrl+U`), alineaciones (`[izquierda]`, `[centro]`, `[derecha]`), sangría (`[sangria]`), subtítulos (`## `), listas con viñetas/numeradas, tablas pipe (`|...|`), regla divisoria (`---`), salto de página (`[salto]`) y frases rápidas. Renderizado en React puro (`formatoOficio.ts`) y convertido a ReportLab/OOXML (`formato.py`) sin `dangerouslySetInnerHTML`.
  - **Múltiples firmantes / Vo. Bo. / comisiones (`OficioFirmante`)**: permite agregar, reordenar y quitar cualquier cantidad de firmantes (1 centrado; 2+ en cuadrícula de 2 columnas con el último impar centrado) con encabezado opcional (`Vo. Bo.`, `Autorizó`, `Por la Comisión`).
  - **Firmas digitales opcionales (`FirmaPuesto`)**: carga PNG/JPG saneado con Pillow (opción para quitar fondo blanco, recorte de bordes transparentes, máx. 2 MB). Al emitir se congela la instantánea PNG en `OficioFirmante.firma_imagen`.
  - **Validación pública QR + HMAC**: al activar `con_validacion`, al emitir se asigna código aleatorio, se congela el PDF en `ArchivoPdfOficio`, se sella con SHA-256 + `SELLO_CLAVE` HMAC y se verifica en `/verificar/<codigo>/` (y bloquea edición posterior del contenido).
  - **PDF oficial multipágina y Word `.docx`**: `oficio_en_pdf` usa el membrete oficial de `constancias/pdf.py` con paginación y marcas de agua de borrador/cancelado; `oficio_en_docx` exporta OOXML editable sin dependencias externas.
  - **Machotes y duplicado**: 5 plantillas iniciales (`PlantillaOficio`), CRUD completo de machotes, guardado desde el redactor, autocompletado de destinatarios recientes y acción «Duplicar como borrador».
- **Oficios emitidos y recibidos**: ciclo de vida (`borrador`, `emitido`, `enviado`, `respondido`, `cancelado` con motivo), acuse en PDF (máximo 10 MB, validación `%PDF-`, nombre saneado) y exportación a Excel sin caché.
- **Minutas de juntas** (mejoradas el 28 de diciembre de 2026): folio anual `MIN-XXXX/YYYY` con bloqueo atómico. Se convoca (`convocada`: día, hora, lugar, asunto, orden del día, a quién, comentarios de qué llevar y de qué junta es continuación), cada quien contesta si va, ese día se empieza la minuta (`borrador`) y al aprobarla (`aprobada`) queda cerrada: solo se mueve el avance de sus acuerdos. Los asistentes salen de la lista de empleados (`AsistenteMinuta`, con quién faltó) o son invitados; lo que se dijo y los acuerdos van en cada punto (`PuntoMinuta`). Trae lo pendiente de juntas anteriores del mismo tipo. Al cancelar una, sus acuerdos abiertos ya no se piden.
  - **Se propone, falta que lo elija:** guardar la minuta firmada escaneada, código QR para comprobarla y avisar por WhatsApp a cada responsable de su acuerdo.
  - **Quién ve qué** (lo decidió el 28 de diciembre de 2026): quien solo entra ve los oficios que hizo y las juntas a las que está convocado, a las que asistió o donde tiene un acuerdo; quien gestiona, todo. **Falta que diga** si también debe ver el oficio que se le turna (hoy no).
- **Seguimiento de acuerdos**: cada acuerdo ligado a una minuta tiene responsable, fecha límite, estado (`pendiente`, `en_proceso`, `cumplido`, `cancelado`), nota de avance y marca de vencido cuando sigue abierto tras la fecha límite. La persona responsable asignada puede actualizar el estado y su nota de avance aunque no tenga `maneja_oficios`. Exportación a Excel sin caché.
- **Integraciones**: bitácora legible (`oficio-*`, `minuta-*`, `acuerdo-*`, `oficio-serie-*`, `oficio-plantilla-*`, `oficio-firma`), verificación pública `/api/verificar/<codigo>/`, buscador universal, tarjeta de acuerdos en Inicio, sección en el Tablero de la dirección (y su PDF) y limpieza en `vaciar_documentos` (conserva series, machotes y firmas digitales).
- **Permisos:** `usa_oficios` (consultar los oficios que hizo, sus minutas y acuerdos, machotes, firmas, resumen y descargar PDF/DOCX) y `maneja_oficios` (administrar series/machotes/firmas, redactar, emitir, duplicar, editar, cambiar estado, cancelar, subir/quitar acuse y descargar Excel).

**Por confirmar:** si la Facultad requiere series adicionales por departamento o carrera, y machotes institucionales extra para áreas específicas.

## 18. Reservas de espacios y recursos

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Reservas», apagado; `backend/reservas/`, `/reservas`, `/espacios-recursos`).

- **Catálogo de espacios y recursos**: siembra 4 iniciales (`Auditorio FIME`, `Sala de juntas Dirección`, `Proyector portátil 1`, `Equipo de sonido portátil`), permite vincular un espacio a un `horarios.Salon` (hereda capacidad si está vacía) o a un `mantenimiento.Equipo`, indica si requiere autorización y muestra en vivo quién lo tiene en uso actualmente.
- **Validación contra Horarios y Calendario**: consulta las clases puestas a mano (y las automáticas si el semestre ya está publicado) del periodo escolar correspondiente (o verano `AAAA-1V` en julio) y bloquea cualquier empalme; respeta días inhábiles y vacaciones de `comunicacion`.
- **Ciclo de reserva y control de entregas**: bloqueo atómico del recurso (`select_for_update`), estados `pendiente`, `aprobada`, `en_uso`, `devuelta`, `rechazada` y `cancelada` (motivo obligatorio en rechazo/cancelación), detección automática de devoluciones retrasadas y auto-aprobación cuando quien captura administra o el recurso no requiere autorización.
- **Comprobante PDF y Excel**: folio `RES-XXXX`, comprobante membretado en PDF con firmas y exportación a Excel sin caché (`Cache-Control: private, no-store`).
- **Integraciones**: bitácora legible (`reserva-*`, `reserva-recurso-*`), buscador universal (`RES-`), indicador en Inicio, sección en el Tablero de la dirección (y su PDF) y limpieza en `vaciar_documentos` (conservando el catálogo `Recurso`).
- **Permisos:** `usa_reservas` (consultar disponibilidad y catálogo, apartar espacios/recursos y editar o cancelar sus propias reservas) y `maneja_reservas` (administrar catálogo, autorizar/rechazar, entregar, recibir devoluciones y descargar Excel).

**Por confirmar:** qué salones/laboratorios se reservan con autorización, quién autoriza cada uno y si se requiere horario límite para entregas/devoluciones de equipo portátil.

## 19. Evidencias de PTC

**Hecho (27 de diciembre de 2026), falta su visto bueno** (módulo «Evidencias de PTC», apagado; `backend/evidencias/`, `/mis-evidencias`,
`/evidencias`). Lo pidió ese día: que todos los PTC puedan armar lo de Perfil Deseable, SNII y el estímulo docente de la UAdeC, que vayan
guardando sus evidencias y vean qué les falta, para que Vinculación se los busque.

- **Una evidencia es** qué es (con las palabras de las convocatorias), su nombre, su fecha y su PDF; si dura (una tesis, un comité), cuándo
  empezó y cuándo terminó. Se guarda una vez y sirve para las tres. Las planeaciones terminadas, los cursos de Capacitación con su
  constancia y las reuniones de academia a las que fue cuentan solos.
- **Qué le falta**, por convocatoria: Perfil Deseable, SNII Candidatura, SNII Nivel 1 y estímulo docente. Se distingue lo indispensable, lo que
  solo suma puntos y lo que es de un año que no ha empezado. **Cuenta papeles; no dice si se lo van a dar.**
- **La carpeta** (ZIP): una por requisito, cada papel una sola vez, y un índice en Excel con lo que lleva y lo que se pide.
- **Vinculación** (`ve_evidencias`) dice quiénes son PTC, ve a quiénes les falta cada cosa y abre lo de cada uno, sin cambiarlo.
- **No se guardan exámenes ni su material**, aunque el estímulo los pida: lo decidió la persona, para que no se filtren.

**De dónde salen los requisitos**, para revisarlos cuando salga cada convocatoria (están en `convocatorias.py`):
[Perfil Deseable 2026](https://dgesui.ses.sep.gob.mx/sites/default/files/2026-03/Reconocimiento_Perfil_Deseable_2026.pdf),
[SNII 2026](https://secihti.mx/wp-content/uploads/snii/convocatorias/2026/Convocatoria_2026_Reconocimiento_SNII.pdf) y sus
[Criterios](https://secihti.mx/wp-content/uploads/2026/04/Criterios-Especificos-de-Evaluacion-del-Sistema-Nacional-de-Investigadoras-e-Investigadores.pdf)
(área de Ingenierías y Desarrollo Tecnológico). Los del **estímulo de la UAdeC no se leyeron completos**: el 27 de diciembre de 2026 su sitio tenía
el certificado vencido y solo se vieron partes de sus guías.

**Por confirmar:** el instrumento del estímulo de la UAdeC (con él se podrían contar sus puntos); quiénes son PTC; si Vinculación debe poder subir
evidencias a nombre del docente, y si alguno va por otra área del SNII o por su perfil tecnológico, que pide otra cosa.

## Cuándo está terminado un módulo

- Llega apagado, con sus permisos y sin dárselos a nadie.
- Sus acciones se leen bien en la bitácora.
- Tiene pruebas de sus reglas y de quién puede entrar, y pasa toda la revisión de GitHub.
- Se ve bien en celular y con el estilo del sistema.
- Está en el manual y en este plan.
- La persona lo probó y dijo que le gusta. Sin eso se puede seguir con otro, pero no pasa a producción.

La receta para agregar uno está en el [README](../README.md#módulos-y-permisos).
