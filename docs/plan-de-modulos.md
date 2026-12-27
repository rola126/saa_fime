# Plan de los módulos

Uno a la vez, cada uno probado en la laptop antes de empezar el siguiente. Un módulo nuevo llega **apagado** y se enciende
en Configuración → Módulos, así que ninguno detiene el despliegue ([plan-de-despliegue.md](plan-de-despliegue.md)).

**Se queda en los sistemas de la UAdeC:** calificaciones, servicio social, prácticas, tutorías y el horario del alumno.

| Orden | Módulo | Para qué | Qué se aprovecha |
|---|---|---|---|
| Hecho | Trámites | Constancias y otros documentos | — |
| Hecho | Mantenimiento (fallas, limpieza y rutinas) | Reportar una falla o pedir limpieza, y seguirla; y las rutinas para que no falle (TPM) | — |
| **1** | **Pagos de alumnos** | Lo que deben de cada semestre, fichas, validar que se pagaron y conciliar con el banco. **Primero: se prueba en enero – junio 2027** | `servicios_alumnos-_fime` |
| **2** | **Materias y horarios** (sección 4) | Las materias de cada plan, quién da cada una y el horario de cada semestre. Para **agosto de 2027**, con pilotos desde mayo | `sistema-horarios` |
| 3 | Extracurriculares | Actividades, asistencia, horas y el reporte avanzado | `sistema-ae` |
| Hecho, falta su visto bueno | Equipo y talleres (sección 3) | Qué hay en cada taller, si sirve y cuánto ha costado repararlo | El módulo de fallas |
| 4 | Mantenimiento: preventivo e insumos (sección 3) | Lo que se programa sin que haya una falla, y las existencias | Equipo y talleres |
| 5 | Docentes | Sus materias, sus materiales, academias y asistencia | Sale del horario publicado |
| Hecho, falta su visto bueno | Portal de los alumnos (sección 6) | Que el alumno entre con su propia cuenta y pida su constancia | `servicios_alumnos-_fime` |
| Hecho, falta su visto bueno | Productos y compras (sección 10) | Lo que se vende y lo que se compra en una sola lista, proveedores y órdenes de compra | Pagos |
| 7 | Cursos en línea y diplomados | Inscribirse, estudiar y terminar con constancia | Pagos, Trámites y el portal |
| 8 | Badges | Insignias que cualquiera puede comprobar | La verificación con QR de Trámites |
| Por acordar | Atención y seguimiento (CRM) | Saber quién se interesa en los cursos y servicios de la FIME, y darle seguimiento | La lista de clientes de Pagos |
| Por acordar | Protección de datos (sección 11) | Aviso de privacidad, derechos ARCO y quién vio los datos | La bitácora y el portal |
| Por acordar | Contabilidad de la FIME | Conciliar los ingresos **y los egresos** de la cuenta, como el banco de Dolibarr | La conciliación de Pagos |

**Por qué este orden.** Pagos y Extracurriculares ya están resueltos en otros sistemas y no dependen de nada. Docentes va
después de Horarios porque de ahí sale qué materias da cada quien. El portal de los alumnos iba después, pero el
26 de diciembre de 2026 la persona pidió adelantarlo: que el alumno pida en línea su constancia. Extracurriculares sigue después.
Ese mismo día se adelantó Equipo y talleres, porque los alumnos se quejan de la infraestructura, y dijo qué espera de todo:
**un sistema integral, con la mejor administración de los cursos, las materias y todo lo que la Universidad no haga ya.** Por eso
Materias y horarios va antes que Extracurriculares: así lo decidió.

**Tableros (BI).** Cada módulo pone sus cifras en Inicio desde que se enciende. Un módulo propio de tableros tiene sentido
cuando haya tres o cuatro con datos reales.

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
| **Adeudos** | Lo que debe cada alumno de cada ciclo: cuota interna (se carga sola), quintas y especiales, reingresos, bajas y lo de antes; quién va al corriente, y qué ciclos ha pagado cada quien | Hecho; falta el visto bueno |
| 3 | Depósitos sin identificar o por devolver, y documentos por elaborar | Pendiente |

**Adeudos** (lo pidió la persona el 26 de diciembre de 2026: «eso es lo más importante», para poder arrancar enero – junio 2027; el 27
aclaró que en enero será una prueba en paralelo, todavía no definitiva).
Cada semestre todos los alumnos pagan su cuota interna (400 pesos, que después puede subir) para poder hacer su horario; las quintas
oportunidades, los exámenes especiales, los reingresos y las bajas se cobran a quien le toca. La secretaria hace el cargo y el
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

En pantalla, **ficha de pago** es la hoja que da la facultad y **ticket**, el papel que da el banco. Lo de abajo es lo que se
planeó al principio; donde dice «recibo» u «orden» es la ficha.

- **Recibos:** por matrícula, elegir el concepto y sacar la ficha en PDF con su referencia.
- **Confirmar pagos:** buscar por referencia o matrícula y cotejar fecha, monto y clave contra el estado de cuenta. Si algo no
  cuadra, pide el motivo. Se puede anular, y queda registrado.
- **Depósitos:** los del banco por día, con su total, y los que no corresponden a ninguna orden (duplicado, sin identificar,
  por devolver).
- **Sin pagar:** cuánto falta por cobrar, por concepto y por alumno. Ya está, en Adeudos.
- **Documentos por elaborar:** lo ya pagado que falta entregar.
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

- El paso 1 está en `backend/pagos/` y `frontend/src/pages/Pagos.tsx`. Para el 3, tomar del portal `apartar_deposito` y
  `depositos_por_dia` (`conciliacion.py`), `elaboracion.py` y `sin_pagar.py`, con sus pruebas.
- No hay campo de estado: «por pagar», «vencida» y «pagada» salen del pago y del plazo. Los días festivos no se descuentan.
- Usar el `Alumno` de este sistema (`constancias.Alumno`). Su matrícula admite 20 caracteres y la referencia solo 8 dígitos:
  si no cabe, avisar en lugar de fallar.
- Las fotos del ticket están en `FotoTicket`. La entrada propia del alumno es del portal (sección 6).
- La cuenta de banco va en variables de entorno (`CUENTA_BENEFICIARIO`, `CUENTA_NUMERO`, `CUENTA_CLABE`), nunca en el código.
- Propuesta, sin confirmar con la persona: si en Trámites se escribe **a mano** como recibo una referencia de este módulo,
  comprobar que esté pagada y que sea de ese alumno.

**Por confirmar:** qué más se guarda de un cliente (RFC, teléfono, correo); si hacen falta descuentos o un precio distinto
al del catálogo; si bastan 99 servicios (la clave va en dos dígitos del número de ficha); quién suple
a quien confirma los pagos.

## 2. Extracurriculares

**Primera versión:** actividades con aprobación y programa en PDF, inscritos, sesiones, asistencia, liberación y reportes.

- Son 6 materias, AE1 a AE6, de 40 horas cada una. Las horas salen de la asistencia a las sesiones.
- La liberación es masiva, respeta el orden de los niveles y permite una por semestre.
- **Reporte avanzado:** avance por carrera, rezago (más de 15 días sin actividad) e historial por periodo, en PDF y Excel.

**Notas técnicas:** es PHP con MySQL, así que se traducen las reglas y no el código. Leer `CONTEXTO_PROYECTO.md`,
`database/schema.sql`, `src/Services/ProgresoService.php` y los controladores `Reportes` y `Liberacion`.

**Por confirmar:** si ya se usa con datos reales que haya que traer, y si alguien más aprueba además del coordinador.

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
| 2 | Materias equivalentes: el sistema propone las que se llaman igual en otro plan y una persona lo confirma | Pendiente |
| 3 | Salones, y el horario a mano sin que choquen docente, salón ni grupo | Pendiente |
| 4 | Que el sistema lo arme solo, corregirlo a mano y publicarlo, con su hoja por grupo, docente y salón | Pendiente |
| 5 | En la página de los alumnos, las materias que no se abrieron: una encuesta de quién las llevaría, y solicitarlas como intrasemestral | Pendiente |

El 2 y el 5 los pidió la persona el 26 de diciembre de 2026, «para un futuro o tener en cuenta». Las equivalentes van antes que los
salones porque dicen qué grupos de distintas carreras podrían tomar juntos una clase. Una **intrasemestral** es una materia que no se
ofertó y que el alumno solicita porque no se abrió. Qué se oferta ya se sabe: es lo que llevan los grupos abiertos.

**Las materias a ofertar deben estar cargadas desde un principio** (lo pidió ese día). No se encontraron publicadas: falta que mande el
Excel de cada plan, para dejarlas ya puestas, o que las suba en Materias.

**Qué cambia respecto al otro:** allá se capturaba cada materia de cada grupo; aquí los grupos de una carrera se abren juntos y
ya traen las de su semestre. Los docentes son los de Empleados: no hay otra lista. El Excel es el mismo «Formato de plan de estudios».

**Notas técnicas:** el generador (`backend/app/services/optimizer.py`, con OR-Tools) ya cuida las horas de cada materia, que
las reparta en varios días, que no choquen docente, salón ni grupo, y la disponibilidad. Se toman sus reglas, pero decide a la vez
día, hora y salón de todo: conviene decidir primero día y hora, y luego el salón, para que no tarde tanto. No debe bloquear a los
demás usuarios.

**Límites:** una materia común a varias carreras se captura en cada plan. Al abrir, pregunta por las optativas de ese semestre; las
de otro semestre se agregan después, en el grupo.

**Por confirmar:** horas máximas de un docente (a la semana y por día), turnos, qué materias van en laboratorio, si se juntan
grupos de varias carreras en una clase; y de las intrasemestrales, quién las autoriza, si se cobran, si piden un mínimo de alumnos y si
la Universidad ya tiene un trámite para eso.

## 5. Docentes

**Primera versión:** cada docente entra y ve qué materias dará y su horario; sube sus materiales por materia; ve las reuniones
de academia en un calendario y confirma si va; y ve los días en que no tiene asistencia registrada.

**Por confirmar:** de dónde sale la asistencia (reloj checador, lista o captura), qué materiales se piden y con qué fecha
límite, y quién convoca a cada academia.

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

**Primera versión:** catálogo, inscripción con su pago, material por temas, avance y constancia o diploma al terminar.

También se venden a personas de fuera: la ficha de pago ya les sirve.

**Por confirmar:** si hay exámenes en línea y dónde se guardan los videos.

## 8. Badges

**Primera versión:** el administrador crea la insignia, se da al terminar un curso o una actividad, y tiene una página pública
para comprobarla, como los documentos con QR.

**Por confirmar:** qué insignias habrá y con qué criterio se da cada una.

## 9. Contabilidad de la FIME

Lo pidió la persona el 26 de diciembre de 2026: aquí se van a **conciliar los ingresos y los egresos** de la cuenta, como en el
banco de Dolibarr: cada movimiento que aparece en la cuenta se liga con lo que es.

- La conciliación de Pagos resuelve los ingresos y, desde el 26 de diciembre de 2026, también lo que sale
  (`backend/compras/conciliacion.py`): cada salida se liga con el pago de la factura de un proveedor.
- Regla de la persona (26 de diciembre de 2026): **de la cuenta no sale efectivo, solo pagos, y todo lo que sale lleva su factura**;
  lo que entra, no. Por eso al pagarle a un proveedor no se puede elegir efectivo, y una salida sin pago registrado se queda por conciliar:
  dice «Falta su factura».

**Por confirmar:** qué lugar le toca entre los módulos, qué gastos se registran además de las compras y
quién los autoriza; y qué se hace con las **comisiones que cobra el banco**: hoy se quedan por conciliar, hasta que tengan su orden y su factura.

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

## Cuándo está terminado un módulo

- Llega apagado, con sus permisos y sin dárselos a nadie.
- Sus acciones se leen bien en la bitácora.
- Tiene pruebas de sus reglas y de quién puede entrar, y pasa toda la revisión de GitHub.
- Se ve bien en celular y con el estilo del sistema.
- Se probó en la laptop y la persona lo aprobó.

La receta para agregar uno está en el [README](../README.md#módulos-y-permisos).
