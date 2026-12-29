/** Qué hace una sección y cómo se usa. */
export interface Guia {
  para: string
  pasos: string[]
  /** Lo que conviene saber antes de que pase. */
  saber?: string[]
}

/**
 * El manual: una guía por cada pantalla del menú, con su misma ruta que en `modulos.ts`.
 * Hay una prueba que lo exige: una pantalla nueva llega con la suya.
 */
export const GUIAS: Record<string, Guia> = {
  '/': {
    para: 'Lo que tienes pendiente hoy, en una sola pantalla.',
    pasos: [
      'Cada número es algo que falta atender: documentos sin pagar, pagos por validar, fallas y limpieza, compras por autorizar, material en préstamo, certificaciones por revisar, casos de atención, acuerdos pendientes o, si das clases, planeaciones por terminar.',
      'Toca un número y te lleva a su lista.',
      'Arriba puedes usar el buscador universal (o presionar Ctrl+K) para encontrar alumnos, documentos, fichas, compras, fallas, casos de atención, actividades extracurriculares, oficios o minutas desde cualquier pantalla.',
    ],
    saber: [
      'Se actualiza solo cada minuto. Cada quien ve nada más lo de sus módulos.',
      'El administrador ve también la «Lista de arranque» que se palomea sola al preparar el ciclo.',
      'Si «Calendario y avisos» está encendido, aquí aparecen los avisos oficiales y las próximas fechas de la Facultad.',
      'El sistema se respalda solo cada día y antes de actualizarse, y guarda las copias de 14 días. El administrador ve en «Días sin respaldo» si algo falló; el motivo queda en la Bitácora.',
      'Las copias que salgan de la computadora pueden cifrarse con AES-256 (RESPALDO_CLAVE_CIFRADO). Guarda la clave en un gestor de contraseñas: sin ella no se pueden restaurar.',
    ],
  },
  '/documentos': {
    para: 'Todos los documentos que se han hecho, para buscarlos, entregarlos o cancelarlos.',
    pasos: [
      'Búscalo por nombre, matrícula, folio o código. Puedes filtrar por tipo y por pago.',
      'Ábrelo con su folio. Ahí está su PDF, su pago y cómo enviarlo por correo o WhatsApp.',
      'Si no está pagado, usa «Hacer su ficha de pago»: ya trae al alumno y el documento. Al validarse el pago, el documento se libera solo.',
      'Si salió con un error, «Cancelar documento» y luego «Hacer otro con estos datos», sin volver a capturar.',
    ],
    saber: [
      'Un documento «No pagado» no se puede descargar ni enviar. Con beca o sin costo, sí.',
      'Lo ya hecho no se edita ni se borra: se cancela y queda registrado.',
    ],
  },
  '/emitir': {
    para: 'Hacer una constancia u otro documento.',
    pasos: [
      'Elige el documento y escribe la matrícula: el nombre y lo que trae el padrón salen solos. Los de un empleado piden su expediente.',
      'Llena lo que falte y di si ya pagó, si falta o si es beca.',
      '«Revisar la hoja» te enseña cómo va a quedar.',
      'Si está bien, «Generar documento».',
    ],
    saber: [
      'Con una cuota interna vencida no se le puede hacer ningún documento hasta que la pague.',
      'Si al alumno ya se le hizo uno igual en los últimos 30 días, te avisa.',
      'La de no adeudo es solo para egresados que no deben nada; la de estudios parciales, solo para quien causó baja.',
    ],
  },
  '/reportes': {
    para: 'Cuántos documentos se han hecho, de qué tipo, de qué carrera y quién los hizo.',
    pasos: [
      'Elige las fechas, o un atajo: este mes, el mes anterior, este año.',
      'Si quieres, escoge un solo tipo de documento.',
      '«Descargar Excel» baja los totales y la lista completa.',
    ],
    saber: ['Aquí no hay dinero. Lo cobrado está en Pagos, Corte de caja.'],
  },
  '/administracion/tipos': {
    para: 'Qué documentos se pueden hacer, qué dicen y con qué reglas.',
    pasos: [
      'Los interruptores dicen si se puede hacer, si lleva pago, si se pide en línea y para quién es: alumnos, egresados o bajas.',
      '«Texto y campos» cambia lo que dice la hoja y lo que se pregunta al hacerla, con vista previa.',
      '«Configurar» cambia su nombre, su folio y quién lo firma.',
      '«Nuevo documento» crea otro, en blanco o copiando uno. Nace apagado: enciéndelo cuando esté listo.',
    ],
    saber: ['Un cambio vale para los que se hagan desde ese momento. Los ya hechos no cambian.'],
  },
  '/administracion/vacaciones': {
    para: 'Los periodos vacacionales que salen en las constancias.',
    pasos: ['Agrega el primer y el último día.', 'Valídalo: solo los validados salen en la hoja.'],
  },
  '/administracion/puestos': {
    para: 'Quién firma los documentos.',
    pasos: [
      'Escribe el nombre de quien ocupa cada puesto.',
      'Si cambia la persona, cámbiala aquí: sale en los documentos que se hagan desde entonces.',
      'Qué puesto firma cada documento se elige en Tipos de documento.',
    ],
  },
  '/mantenimiento': {
    para: 'Reportar lo que no funciona y pedir limpieza, y seguirlo hasta que se haga.',
    pasos: [
      '«Reportar una falla»: qué es, dónde y si es urgente.',
      '«Pedir limpieza»: qué hay que limpiar, dónde y, si importa, para cuándo.',
      'Los alumnos también pueden reportar fallas desde su página (con foto opcional o escaneando el QR del equipo); en el detalle aparece el enlace a su expediente.',
      'Quien reporta o pide ve en qué va lo suyo. Quien atiende ve lo de todos, y puede ver solo la limpieza o solo las fallas.',
      'Quien atiende la abre y registra cada avance, con su costo si lo hubo.',
      'Para terminarla o descartarla hay que escribir qué se hizo o por qué.',
    ],
    saber: [
      'Primero sale lo urgente y lo más antiguo.',
      'Los docentes entran con el grupo «Docentes»: solo reportan fallas y piden limpieza. Cada quien ve solo lo suyo.',
    ],
  },
  '/rutinas': {
    para: 'Limpiar y revisar cada tanto, antes de que algo falle (TPM), y saber si de verdad se hace.',
    pasos: [
      '«Programar una rutina»: qué se hace, dónde, qué se revisa, cada cuánto y quién. «Empezar con» trae cinco ya escritas: aula, taller (5S), máquina, clima y extintores.',
      'Para la de una máquina, ábrela en «Equipo y talleres» y usa «Programar una rutina».',
      '«Hoja para taller» descarga la lista de revisión en PDF para imprimir y pegar en el área.',
      'A quien le toca le sale en su Inicio. La abre y marca cada punto: bien o mal.',
      'De lo que está mal escribe qué tiene, y queda reportado en «Fallas y limpieza» sin hacer nada más.',
      '«Quedó hecha» programa la siguiente.',
    ],
    saber: [
      'Encárgale a cada docente la rutina de su taller: solo ve las suyas. Si no pones a nadie, es de quien atiende mantenimiento.',
      'Lo que ya está reportado no se reporta otra vez mientras no se arregle.',
      'Arriba sale, por lugar, cuántas van atrasadas y qué tanto se hicieron a tiempo en los últimos 30 días.',
      'En vacaciones, usa «Pausar». Si «Calendario y avisos» está encendido, las rutinas en días inhábiles o vacaciones no se cuentan como atrasadas.',
    ],
  },
  '/equipos': {
    para: 'Qué equipo hay en cada taller, si sirve y cuánto ha costado repararlo.',
    pasos: [
      'Agrega el equipo con su taller, o súbelo en lote con «Cargar desde Excel» usando el machote.',
      '«QR para reportar» genera el cartel imprimible con código QR para pegar en la máquina; al escanearlo, el alumno abre el reporte ya lleno.',
      'Si algo falla, ábrelo y usa «Reportar una falla».',
      'Sale «Por reparar» mientras tenga una falla abierta: no se marca aparte.',
      'Si ya no se usa, «Dar de baja» con su motivo.',
    ],
    saber: ['El inventario oficial y sus responsables los sigue llevando Activo Fijo.'],
  },
  '/insumos': {
    para: 'Saber cuánto hay de lo que se gasta en limpieza y mantenimiento, quién se lo llevó y qué falta pedir. Trabaja como Dolibarr.',
    pasos: [
      '«Agregar insumo», o súbelos juntos con «Cargar desde Excel» usando el machote: qué es, tipo (limpieza o mantenimiento), unidad, almacén, existencia inicial, mínimo y deseado.',
      'Cuando alguien se lleve algo, ábrelo y anota cuánto y para qué. Ahí mismo se anota lo que entró sin pasar por Compras o lo que se cambió de almacén.',
      'Al llegar al límite sale en tu Inicio y arriba de la lista. «Pedir lo que falta» llena la solicitud de compra con lo que conviene pedir de cada uno: revísala y mándala.',
      'Cuando se confirma en Compras que llegó, entra solo a su almacén.',
      '«Hacer inventario»: cuenta lo que hay de verdad en un almacén y escríbelo. Queda lo contado y cuánto faltaba o sobraba.',
    ],
    saber: [
      'Solo lo ve quien atiende mantenimiento.',
      'Lo que ya se pidió cuenta como «en camino», para no pedirlo dos veces.',
      'Si se compra por caja y se gasta por pieza, no se suma solo: al llegar sale en sus movimientos para que anotes cuántas son.',
      'Un movimiento no se borra. Si te equivocaste, usa «Se contó y se corrige».',
      'Es la misma lista de Productos y servicios de Compras: el nombre se cambia allá.',
    ],
  },
  '/pagos': {
    para: 'Hacer las fichas con las que se paga y validar que ya se pagaron.',
    pasos: [
      '«Nueva ficha»: escribe la matrícula, o el nombre si es alguien de fuera, y elige uno o varios servicios.',
      'Imprímela, o «Mandarle su enlace» por WhatsApp o correo.',
      'Quien paga avisa desde su celular con el código de la ficha. También puedes anotar su aviso tú, en ventanilla.',
      'Caja abre «Por validar», compara con el ticket (puedes acercarlo y rotarlo) o la clave de rastreo y valida. En «Validar varios» puedes filtrar Solo SPEI o Solo ticket y rechazar sin salir.',
      'Si no cuadra, se rechaza con un motivo: el alumno lo lee y también puedes usar el botón rápido de WhatsApp.',
      'En «Por entregar» está lo que ya se pagó y falta darle a cada quien; primero, quien lleva más tiempo esperando. Abre su ficha y usa «Hacer el documento»: ya trae sus datos y su pago. Al generarlo sale solo de la lista y el alumno lo descarga con su código.',
      'Lo que no se hace en Trámites, como una credencial, se anota ahí mismo con «Ya se le entregó».',
      'Si pagaron por el camino de siempre, sin avisar aquí: abajo, en «Los que ya pagaron sin avisar aquí», descarga el machote. Ya trae a todos los que deben; ponle la fecha y el folio a quien ya pagó y súbelo.',
      'Guarda ahí el recibo oficial de la Universidad: su número y su PDF. «Sin recibo» dice cuáles faltan.',
    ],
    saber: [
      'La ficha vence a las 72 horas. La de la cuota interna sirve todo su plazo.',
      'Desde cualquier ficha de alumno puedes abrir su «Ver expediente» completo.',
      'Cuotas, exámenes, bajas y reingresos se cobran desde Adeudos, no con una ficha suelta.',
      'Validar no es conciliar: validar es que alguien revisó que se pagó; conciliar, que el dinero ya está en el banco.',
      'Si alguien pagó dos constancias en una ficha, hay que hacer las dos. Con su código descarga la primera; la otra se la das tú.',
      'No le quites el número de ficha al recibo del documento: con ese número se sabe qué pago lo cubre.',
      'Una validación equivocada se anula con su motivo. No se borra.',
    ],
  },
  '/adeudos': {
    para: 'Lo que debe cada alumno de cada ciclo, y cobrárselo.',
    pasos: [
      'La cuota interna se carga sola a todos los activos al empezar enero y agosto.',
      '«Imprimir las fichas de una carrera» saca de una vez la ficha de la cuota de cada alumno, ocho por hoja y por semestre, para recortarlas y repartirlas.',
      '«Cobrar a varios» carga lo mismo a todos o a los de una lista de matrículas, como un examen especial. Antes de guardar dice a quiénes y cuánto suma.',
      'Para uno solo, búscalo, abre su cuenta (ahí está también «Ver expediente completo») y usa «Cargarle algo».',
      'Si te equivocaste de lista o de precio, «Deshacer algo que se cargó mal» lo quita a todos de una vez, y lo vuelves a cargar bien.',
      'Toca un cobro para ver quién falta de pagarlo, y elige la carrera para ver solo a los suyos. Esa lista se descarga en Excel.',
      'Si alguien causó baja o reingresó y no se le ha cobrado, sale un aviso. «Cobrar la baja» ya trae la lista puesta; «No le toca» quita el aviso.',
      'Para cobrar, en su cuenta marca qué va a pagar y «Hacer su ficha». Al validarse el pago queda pagado solo.',
      '«Abrir su estado de cuenta» da la hoja en PDF con lo que debe y lo que ha pagado.',
    ],
    saber: [
      'Lo que deben de antes se carga a mano o desde Excel. Al terminar, «Ya cargué a todos los que deben» pone a los demás al corriente.',
      'Pasado el plazo, a quien deba la cuota no se le da otro servicio. Los días los pone el secretario administrativo aquí mismo. Si da más, las fichas que ya se repartieron siguen sirviendo.',
      'Si llegan alumnos nuevos, vuelve a imprimir: solo salen los que no tienen ficha.',
      'Deshacer se puede durante una semana. Cada quien deshace lo suyo, y el administrador, lo de todos. A quien ya tiene su ficha no se le quita.',
      'Quitar es para lo que no debía. Condonar, perdonar lo que sí debe, solo lo hace el administrador.',
      'Si un precio sube, lo que ya se debía vale igual.',
    ],
  },
  '/conciliacion': {
    para: 'Comparar lo que se cobró y se pagó con lo que de verdad pasó en la cuenta del banco, subiendo archivo o conciliando a mano.',
    pasos: [
      'Baja del banco los movimientos en Excel o texto (el PDF no sirve) y súbelos aquí, o registra movimientos a mano con «Registrar depósito manual» / «Registrar salida manual».',
      'En «Lo que entró» el sistema propone de quién es cada depósito. Si es suyo, «Conciliar»; si no, busca de quién es.',
      'En «Solo validados» (o «Pagos que no han salido» en «Lo que salió») puedes pulsar «Conciliar manual» para confirmar un pago visto en banca en línea sin subir archivo.',
      'Si ya buscaste y no aparece, en «Buscar de quién es» elige «Ya busqué y no se sabe de quién es». Pasa a «Sin identificar», donde se queda a la vista aunque cambies las fechas.',
      'Si hay que regresarlo (pagó dos veces, o no era para la Facultad), elige «Hay que devolverlo» y escribe a quién y por qué. Cuando el dinero salga del banco y registres los movimientos, lígalo con su salida.',
      'En «Lo que salió», cada salida se liga con el pago de una orden de compra.',
    ],
    saber: [
      'Puedes subir las mismas fechas varias veces: no se repite nada.',
      'Los movimientos capturados a mano llevan la etiqueta «Manual». Si no están conciliados puedes eliminarlos; si se conciliaron directo y deshaces, el renglón manual se borra y el pago vuelve a quedar pendiente.',
      'Una conciliación equivocada se deshace, y la ficha o pago sigue registrado.',
      'Lo que está sin identificar se sigue comparando solo: si alguien avisa que pagó o le hacen su ficha y coincide, el sistema lo propone ahí.',
      'Si el depósito trae la matrícula de un alumno que no tiene ficha, te dice quién es para que se la hagan.',
      'El sistema no mueve dinero: la devolución se hace en el banco. Lo que está por devolver no se le puede acreditar a nadie hasta que digas que ya no se devuelve.',
    ],
  },
  '/corte': {
    para: 'Cuánto se cobró en un periodo, para caja y contabilidad.',
    pasos: [
      'Elige las fechas.',
      'Sale por concepto, por quién pagó, por mes y por día, con lo conciliado aparte de lo solo validado.',
      'Usa «Descargar carpeta de auditoría (ZIP)» para bajar el índice en Excel junto con las fichas, tickets y recibos oficiales del periodo.',
    ],
    saber: ['Cuenta la fecha del depósito, no la del día en que se validó.'],
  },
  '/entradas-y-salidas': {
    para: 'Para el secretario administrativo: qué falta autorizar, qué entró, qué salió y qué no cuadra.',
    pasos: [
      'Arriba están las compras que esperan autorización. Abre una para revisarla y autorizarla.',
      'Elige las fechas: dice cuánto entró al banco y de qué, y cuánto salió y a quién.',
      '«Lo que no cuadra» dice qué está pendiente, desde cuándo y quién lo arregla. Si puedes abrirlo, su nombre lleva a la lista.',
      'Usa «Descargar carpeta de auditoría (ZIP)» para bajar todas las evidencias de ingresos y egresos con su índice en Excel.',
    ],
    saber: [
      'Aquí no se cambia nada: conciliar lo hace contabilidad, y validar, caja.',
      'Entró y salió es lo que dice el banco. Mientras contabilidad no suba los movimientos, no aparece.',
      'No dice qué alumno pagó, solo de qué fue.',
    ],
  },
  '/administracion/conceptos': {
    para: 'Lo que se cobra, cuánto cuesta y a quién.',
    pasos: [
      'Arriba se proponen los que faltan, como cuota interna, baja o reingreso: solo escribe su precio.',
      '«Nuevo concepto» agrega otro. Di a quién se le cobra: alumnos, exalumnos o externos.',
      'Marca «Todos la pagan cada ciclo» solo en la cuota interna.',
      'Marca «Se puede pagar en parcialidades» en los que lo permitan.',
      'Marca «Se entrega algo al pagarlo» en las constancias, credenciales y diplomas: así salen en «Por entregar» hasta que se den. Las constancias ya vienen marcadas.',
    ],
    saber: [
      'Si un precio va a subir, cámbialo antes de que empiece el ciclo.',
      'Lo que ya no se cobra se apaga, no se borra.',
      'La quinta oportunidad se cobra como «Examen especial»: es lo mismo, no agregues otro.',
    ],
  },
  '/administracion/cuenta-de-banco': {
    para: 'La cuenta a la que pagan los alumnos.',
    pasos: [
      'Escribe a nombre de quién está, el número de cuenta y la CLABE.',
      'Escribe el código de la app con la que entras y guarda.',
    ],
    saber: [
      'Solo la ve y la cambia el administrador. La bitácora guarda quién la cambió y cuál era la anterior.',
      'El código es para que nadie la cambie si dejas tu sesión abierta. Cada código sirve una vez: si no lo acepta, espera el siguiente.',
      'Sin la cuenta no se puede imprimir ninguna ficha.',
      'Si la cambias, las fichas que ya se imprimieron traen la anterior: vuelve a imprimirlas y repártelas. En la carpeta de auditoría, las fichas salen con la cuenta de hoy.',
    ],
  },
  '/solicitudes': {
    para: 'Atender lo que piden los alumnos desde su página y darles su código para entrar.',
    pasos: [
      'Abre una solicitud y usa «Hacer el documento»: ya viene lleno. Revisa la hoja y genérala.',
      'Si no se puede, recházala con un motivo: el alumno lo lee en su página.',
      'Cuando ya esté lista o rechazada, puedes usar «Avisar por WhatsApp» con el mensaje listo (el celular no se guarda).',
      '«Dar su código a un alumno» sirve para crear su contraseña o cambiarla si la olvidó. Revisa antes su credencial.',
      '«Hojas de códigos» saca los papelitos de toda una carrera, para repartirlos.',
    ],
    saber: [
      'Si se cancela un documento que ya estaba pagado, la solicitud vuelve a la lista. Al hacerlo otra vez ya sale pagado: no se le cobra dos veces.',
      'Con el código se entra a esa cuenta: entrégalo en mano. El de ventanilla dura 30 minutos; el de las hojas, 15 días.',
    ],
  },
  '/datos-personales': {
    para: 'El aviso de privacidad y lo que las personas piden sobre sus datos.',
    pasos: [
      'Primero publica el «Aviso de privacidad»: ya viene una propuesta. Que la revise la Unidad de Transparencia de la Universidad.',
      'Desde entonces cada alumno lo lee al entrar a su página, y queda registrado quién lo leyó y cuándo.',
      'El alumno pide desde su página ver, corregir o borrar sus datos. Si alguien viene en persona, usa «Anotar una petición».',
      'Abre la petición, haz lo que pide y contéstale. Para quien pide ver sus datos, «Descargar todo lo que hay de esta persona» baja un Excel.',
    ],
    saber: [
      'Cada petición trae su día límite: 20 días hábiles. Si «Calendario y avisos» está encendido, descuenta solos los días inhábiles y vacaciones.',
      'Contestar no cambia ningún dato: eso se hace en Alumnos. El nombre que corrijas ahí se queda; el correo y el semestre vienen del padrón, así que también hay que corregirlos en la Universidad.',
      'Si cambias el aviso, todos lo leen otra vez. El anterior se conserva.',
      'El aviso lo publica solo el administrador.',
    ],
  },
  '/laboratorios': {
    para: 'Prestar herramienta y equipo de talleres a alumnos o docentes y vigilar que regrese.',
    pasos: [
      '«Registrar préstamo»: elige el material disponible, cantidad, matrícula o expediente y fecha límite.',
      'Cuando regrese, ábrelo y registra si llegó bien, dañado o extraviado. Si llegó dañado puedes abrir de una vez la falla en Mantenimiento.',
      'Si prestaste varios y regresa solo una parte, escribe cuántos: los demás se siguen debiendo. Así también se anota si de cinco uno se rompió.',
      'Si quedó dañado o extraviado, quien administra el módulo lo marca como resuelto con su motivo.',
    ],
    saber: [
      'Mientras un alumno tenga material en préstamo, dañado o extraviado, no se le puede emitir la constancia de no adeudo ni en ventanilla ni en su página.',
      'Arriba sale lo que vence antes. El alumno ve en su página lo que tiene y si ya se le pasó la fecha.',
    ],
  },
  '/laboratorios/material': {
    para: 'Catálogo de herramientas, kits y equipo que se prestan en los talleres.',
    pasos: [
      'Quien administra laboratorios agrega el material con su taller, cantidad total y código opcional.',
      'La columna «Disponibles» se calcula sola restando lo que está en préstamo o pendiente de resolver.',
    ],
    saber: [
      'Lo que ya no se presta se desactiva, no se borra, para conservar el historial.',
      'Al marcar como resuelto algo extraviado, vuelve a contar como disponible. Si no se repuso, baja aquí la cantidad total.',
    ],
  },
  '/calendario': {
    para: 'Un solo calendario interno con días inhábiles, vacaciones, cuotas, exámenes, academias y acreditación.',
    pasos: [
      'Quien publica agrega o edita fechas indicando su categoría y a quién van dirigidas.',
      'Se ve de hoy en adelante; con «Todas» salen también las que ya pasaron.',
      'Las próximas fechas salen en el Inicio del personal y en la página de los alumnos.',
      'Cada docente ve aquí, arriba, las reuniones de su academia y dice si va.',
    ],
    saber: [
      'Los días marcados como «Día inhábil» o «Vacaciones» no cuentan en los plazos por días hábiles: las fichas de inscripción, Atención y Protección de datos. Tampoco dejan que las rutinas salgan atrasadas en receso.',
    ],
  },
  '/avisos': {
    para: 'Publicar avisos oficiales con vigencia, prioridad y destinatarios específicos.',
    pasos: [
      '«Publicar aviso»: escribe título, mensaje, fechas de vigencia y si va para todos, alumnos, personal o docentes.',
      'Para alumnos puedes limitarlo a una carrera o a un semestre.',
      'Si le pones una fecha que no ha llegado, espera en «Programados» y aparece por sí mismo cuando llega el día.',
      'Los avisos marcados como «Importante» aparecen destacados arriba en la portada.',
    ],
    saber: [
      'Los avisos vencidos o pausados dejan de mostrarse solos pero se conservan en el historial.',
    ],
  },
  '/capacitacion': {
    para: 'Llevar cursos, certificaciones, perfil PRODEP, SNI y capacitaciones de seguridad del personal y docentes.',
    pasos: [
      '«Registrar capacitación»: elige al empleado, el tipo, las horas y las fechas de obtención y vencimiento opcional.',
      'Abre cualquier registro para subir o consultar su constancia en PDF (máximo 5 MB).',
      'Usa «Descargar Excel» para armar rápido las carpetas de acreditación (CACEI / SEAES).',
    ],
    saber: [
      'Las certificaciones vencidas o que vencen en los próximos 60 días se avisan en Inicio y en los filtros de arriba.',
    ],
  },
  '/atencion': {
    para: 'Atender dudas, quejas y sugerencias de los alumnos con folio y plazo de respuesta.',
    pasos: [
      'Arriba sale lo que falta contestar, y de eso, lo que vence antes. También puedes filtrar o buscar por folio, asunto, nombre o matrícula.',
      'Abre un caso (folio AT-XXXX) para asignar a quien lo atiende, responder en el hilo y cerrarlo al concluir.',
      'Desde la ficha puedes ir directo al expediente del alumno.',
    ],
    saber: [
      'El plazo interno de respuesta es de 5 días hábiles; si pasa sin respuesta, aparece como vencido. Si el alumno vuelve a escribir después de que le contestaron, empieza otra vez.',
      'Un caso no se cierra sin contestar: el alumno no sabría en qué quedó.',
      'Un alumno puede tener hasta 5 casos esperando respuesta.',
      'Las denuncias por acoso, violencia o discriminación no se atienden por este medio: deben canalizarse a la Defensoría o al Protocolo de la UAdeC.',
      'Solo quien tiene el permiso «Atender» puede asignar, responder y cerrar; los demás usuarios del módulo solo consultan.',
    ],
  },
  '/tablero': {
    para: 'Una sola pantalla ejecutiva con indicadores de los módulos encendidos y comparativo contra el periodo anterior.',
    pasos: [
      'Elige las fechas o usa los atajos: Este mes, Mes anterior, Este semestre o Este año.',
      'Cada indicador muestra el periodo actual y, cuando aplica, la diferencia frente al periodo previo de la misma duración.',
      'Usa «Descargar informe ejecutivo (PDF)» para bajar el resumen listo para junta o archivo.',
    ],
    saber: [
      'Solo incluye información de los módulos que estén encendidos.',
      'Lo cobrado es lo mismo que dice el corte de caja en esas fechas.',
      'En Mantenimiento muestra también el desglose de reportes e inversión por taller y el cumplimiento de rutinas TPM.',
    ],
  },
  '/requisiciones': {
    para: 'Pedir lo que tu área necesita y saber en qué va.',
    pasos: [
      '«Pedir una compra»: para qué se necesita, qué y cuánto.',
      'Ahí mismo ves si ya se hizo la orden, si se autorizó y si ya se pidió.',
      'Cuando llegue, ábrela y confirma cuánto llegó. Puedes poner fotos.',
      'Si ya no hace falta, ciérrala con su motivo.',
    ],
    saber: ['Quien solo pide no ve costos ni lo que piden otros.'],
  },
  '/compras': {
    para: 'Las órdenes de compra, desde que se hacen hasta que se pagan.',
    pasos: [
      'Quien compra hace la orden, desde una solicitud o con «Nueva orden»: proveedor, qué, cuánto y su costo sin IVA.',
      'Otra persona la autoriza. Esa autorización vale para pedirla y para pagarla.',
      'Se manda su hoja en PDF al proveedor y se marca como pedida.',
      'Al llegar se confirma producto por producto, aunque llegue en partes.',
      'Se guarda la factura (su XML y su PDF). Con «Verificar en el SAT» se abre la página del SAT ya con sus datos: copia el código que te pide y guarda aquí el comprobante de que está vigente.',
      'Se registra el pago con su comprobante. Si la factura se paga después, se guarda también el complemento que manda el proveedor.',
    ],
    saber: [
      'Nadie autoriza lo que pidió, hizo o cambió, salvo el administrador.',
      'Si se paga antes de que llegue la factura, queda en «Sin factura» hasta guardarla.',
      'Las listas de arriba dicen qué le falta a cada orden.',
    ],
  },
  '/productos': {
    para: 'Todo lo que se vende y lo que se compra, en una sola lista.',
    pasos: [
      'Cada cosa dice si se vende, si se compra o las dos.',
      'Ábrela para ver su número de parte, a quién se le ha comprado y a cuánto.',
    ],
    saber: [
      'Lo que se escribe por primera vez en una orden se agrega solo.',
      'Lo que se vende es lo mismo que en Conceptos y precios.',
    ],
  },
  '/proveedores': {
    para: 'A quién se le compra, con sus datos.',
    pasos: [
      'Agrégalo aquí, o escríbelo en una orden y se registra solo.',
      'Completa su RFC, teléfono y correo: salen en la hoja que se le manda.',
    ],
  },
  '/grupos': {
    para: 'Los grupos del semestre, con sus materias y quién da cada una.',
    pasos: [
      '«Abrir grupos»: elige la carrera y escribe qué grupos hay en cada semestre, separados por comas.',
      'Se abren ya con sus materias. Si hay optativas, pregunta cuáles llevan.',
      'Revisa cuántos alumnos se esperan en cada semestre: lo propone el padrón y tú lo corriges. Se reparten entre sus grupos.',
      'Abre un grupo y elige quién da cada materia. Se guarda solo.',
      'Para que el sistema ponga los días, las horas y los salones, ve a «Armar el horario». También puedes ponerlos a mano, con «Ver su horario».',
    ],
    saber: [
      'No deja darle una materia a un docente que a esa hora ya está con otro grupo.',
      'Cada materia dice qué otros grupos la llevan, aunque sean de otra carrera, y con quién. Cuando ya hay horario, dice si se empalma con lo demás del grupo: así sabes qué alumno la puede llevar con otro docente.',
      'Los alumnos que en el padrón no tienen carrera anotada no se cuentan en los esperados: el sistema dice cuántos son.',
      'Para quitar un grupo o una de sus materias, primero déjala sin docente y sin horas.',
    ],
  },
  '/horario': {
    para: 'Qué día, a qué hora y en qué salón es cada clase, sin que choquen el grupo, el docente ni el salón.',
    pasos: [
      'Elige el semestre y el grupo. En la lista se ve cuántas horas le faltan a cada uno.',
      'Elige la materia y el salón, y toca las horas marcadas con «+»: cada una se guarda sola.',
      'Donde no se puede, dice por qué: qué docente o qué salón está ocupado, y con qué grupo.',
      'Para quitar una hora, elige su materia y pulsa «Quitar». Para cambiarla de salón, elige el otro salón y pulsa «Pasar a este salón».',
      'En «Horario de» también puedes ver el de un docente o el de un salón.',
    ],
    saber: [
      'Cada clase es de 50 minutos, seguidas desde las 7:00. «Ver las de la tarde» muestra las demás.',
      'No deja poner más horas de las que lleva la materia a la semana.',
      'Dos grupos pueden tomar juntos una clase si es la misma materia o una equivalente, con el mismo docente, a la misma hora y en el mismo salón. Al docente esas horas se le cuentan una sola vez.',
      'Se pueden poner las horas sin salón y elegirlo después.',
    ],
  },
  '/armar': {
    para: 'El sistema arma el horario de todo el semestre: qué día, a qué hora y en qué salón va cada materia de cada grupo.',
    pasos: [
      'Primero di en Grupos quién da cada materia: el sistema no elige ni cambia docentes. Si solo uno la tiene anotada en Docentes, entiende que es él.',
      'En «Turnos» están las horas ideales de cada uno: 7:00, 12:00 y 17:00. Puedes cambiarlas, y pueden empalmarse.',
      'En «Grupos» di cuántos alumnos se esperan y, si quieres, en qué turno va. Si no, el sistema los reparte parejos.',
      '«Antes de armarlo» dice qué falta: materias sin docente, docentes que no han dicho a qué horas pueden o que llevan horas de más, y prácticas sin laboratorio. Toca cada una para corregirla.',
      'Pulsa «Armar el horario». Tarda unos dos minutos y puedes seguir en otra pantalla.',
      '«Cómo quedó» dice qué horas no se pudieron poner y por qué, qué materias toman juntos varios grupos, qué grupos se salen un poco de su turno y cuánto se usan las aulas.',
      'Corrige lo que quieras en Horario. Si vuelves a armarlo, lo que pusiste a mano se queda.',
      'Pulsa «Publicarlo a los docentes»: cada uno ve el suyo con su cuenta. Si a algo le falta docente u horas, ahí mismo te lo dice. También puedes imprimir las hojas de todos.',
    ],
    saber: [
      'Nunca choca un grupo, un docente ni un salón, y a nadie se le ponen horas en que no puede. Un docente puede tener turno partido: en la mañana y otra vez en la tarde.',
      'Lo primero es que no falte ninguna materia. Si no caben todas en su turno, un grupo entra hasta dos clases antes o sale hasta dos después, nunca más: uno de la noche no entra en la mañana.',
      'Se busca que cada grupo tenga una hora libre para comer, sin que sea obligatorio.',
      'También se busca que cada materia se pueda llevar con otro docente, en otro grupo, sin que se empalme con las demás. Si no se acomoda, no pasa nada.',
      'Lo que prefieren los docentes se busca, pero no es seguro. Al terminar dice a quién no se le pudo cumplir.',
      'Cada materia puede ir en ratos de una, dos, tres o más horas seguidas: manda el límite de la materia, luego lo que quiere su docente, y si nadie dice nada decide el sistema.',
      'Los grupos cambian de salón para que las aulas grandes sean de los grupos grandes. Las prácticas van en su laboratorio y de corrido.',
      'Para saber si conviene tener tres turnos, ármalo con dos y luego con tres, y compara cuánto se usan las aulas.',
      'Junta solo a grupos de distintas carreras cuando su materia es equivalente, la da el mismo docente, van en el mismo turno y caben. Si no caben en el laboratorio, la práctica va aparte. Los que ya van juntos a mano se quedan así.',
      'Para que cada docente vea el suyo, en Configuración, Grupos, dale al grupo «Docentes» el permiso de entrar a Docentes. Con ese solo ve lo suyo.',
      'Publicado ya no se puede volver a armar, para no cambiarle el horario a nadie sin querer. Primero deja de publicarlo.',
    ],
  },
  '/mi-horario': {
    para: 'Tu horario de clases, y lo que dices para que te lo armen.',
    pasos: [
      'Cuando se publica, tu horario sale aquí. Con «Mi horario en PDF» lo imprimes.',
      'Si das una intrasemestral, sale junto con lo demás. Las intersemestrales están en «Semestre», en Verano o Invierno.',
      'En «A qué horas puedes» marca las horas en que no puedes y las que prefieres.',
      'En cada materia que das, di si la quieres de una hora cada vez o de varias seguidas.',
      'Pulsa «Guardar».',
    ],
    saber: [
      'A las horas en que no puedes no se te pone nada. Lo que prefieres se busca, pero no es seguro.',
      'Si puedes en la mañana y otra vez en la tarde, marca como «No puedo» solo lo de en medio.',
      'Se toma en cuenta la próxima vez que se arme el horario: lo que ya se publicó no cambia.',
      'Qué materias das lo anota quien coordina a los docentes.',
    ],
  },
  '/planeaciones': {
    para: 'Pedir a los docentes la carta descriptiva y la planeación de clase de sus materias, y ver quién ya terminó.',
    pasos: [
      'Elige el semestre y pulsa «Pedir las planeaciones»: el último día y cuántas semanas de clase son.',
      'A cada docente le sale en su Inicio y en «Mis planeaciones», una vez por cada materia que da.',
      'Toca el nombre de un docente para ver cómo va cada materia. Con «Ver PDF» la abres.',
      'Con «Les falta algo» ves solo a quienes no han terminado.',
    ],
    saber: [
      'Las horas que se planean salen solas: las de la semana por las semanas de clase.',
      'Lleva lo que pide el syllabus de PRODEP, en cada hora: objetivo, tema, cómo se aprende, cómo se evalúa y recursos.',
      'Lo pide quien coordina a los docentes. La escribe solo su docente; la ve también quien ve lo de todos.',
      'Si da la materia en varios grupos, o una equivalente en otra carrera, es una sola.',
      'Pasado el último día sale con atraso, pero todavía puede escribir.',
      'Aquí no se piden exámenes ni otros materiales, y no se aprueba nada: si algo está mal, dile al docente y lo cambia.',
      'Si fue el sistema quien le dio una materia a alguien, no se le pide mientras no se publique el horario.',
    ],
  },
  '/academias': {
    para: 'Convocar a las reuniones de cada academia, saber quién va, pasar lista y sacar la minuta para firmar.',
    pasos: [
      'Quien coordina a los docentes agrega cada academia: su nombre, quién la coordina y quiénes la forman.',
      'Cada semestre tiene sus miembros. Al empezar uno nuevo, elígelo arriba y pulsa «Traer las del semestre anterior»: vienen con su gente, y con «Cambiar» quitas o agregas a quien haga falta.',
      'Quien coordina pulsa «Convocar»: día, hora, dónde y qué se va a tratar. Luego, «Avisar por WhatsApp» lleva el mensaje listo al grupo que elijas.',
      'Cada docente, al entrar, ve sus próximas reuniones aquí y en Inicio, y marca «Sí voy» o «No puedo».',
      'Ese día, o después, quien coordina pulsa «Pasar lista»: quiénes fueron y qué se acordó. Sale la minuta con su folio, con un renglón de firma por persona.',
    ],
    saber: [
      'Cambiar a los miembros de un semestre no toca los anteriores: ahí queda quiénes eran, sus reuniones y sus minutas.',
      'Se convoca a los miembros del semestre en que cae ese día. Para una junta antes de empezar el semestre, convoca desde el semestre nuevo.',
      'Al convocar, abre la reunión: te dice quién da clase a esa hora y si el día es inhábil. No lo impide, por si así conviene.',
      'Si cambias el día o la hora, todos vuelven a contestar. Si la cancelas, les sale cancelada.',
      'La minuta es la misma de «Oficios y minutas». Se puede corregir hasta que ahí la aprueben; ahí también se le da responsable y fecha a cada acuerdo.',
      'A los profesores de tiempo completo, haber ido les cuenta solo en «Mis evidencias», con su hoja de participación.',
      'Cada docente ve solo sus academias. Todas las ve quien coordina a los docentes o tiene permiso de verlos.',
      'No escribas preguntas de exámenes: lo leen todos los de la academia y queda en la minuta.',
      'No aparta el lugar. Si es en un salón o en el auditorio, apártalo en Reservas.',
      'La que ya tuvo reuniones no se quita, para conservar sus minutas.',
    ],
  },
  '/asistencia': {
    para: 'Saber qué clases no tienen registro, cuáles empezaron tarde y qué se justificó, sin pasar una lista.',
    pasos: [
      'Una vez por semestre pulsa «Días de clase»: el primer día, el último y los minutos de tolerancia. Desde ese día se cuenta.',
      'En «Por día» ves cada clase de hoy, o del día que elijas, y cómo quedó. Se pone al día sola.',
      'Si alguien dio su clase y no se registró, pulsa «Sí la dio»: sustituye a la lista que se firma. Si te equivocas, «Quitar lo anotado».',
      'Arriba salen las justificaciones por revisar: «Aceptar», o «No aceptar» y dices por qué. También puedes ponerla tú con «Justificar».',
      'En «Por docente» ves cuántas lleva cada quien en los días que elijas, y las bajas en Excel.',
      'Los registros del checador llegan solos. Si tienes otro que no se conecta, abre «Reloj checador» y sube el archivo que se baja de él.',
    ],
    saber: [
      'Las clases salen solas del horario publicado. Si el horario cambia a medio semestre, lo de antes no se mueve.',
      'Un registro al llegar vale para todas las clases seguidas. Si hay más de una hora libre, se registra otra vez. Cuenta desde dos horas antes; la salida no se revisa.',
      'Los días inhábiles y las vacaciones no cuentan si están en el calendario y «Calendario y avisos» está encendido.',
      'Nadie anota ni justifica lo suyo, salvo el administrador. Queda quién lo hizo.',
      'En el reloj, el número de cada quien debe ser su expediente. Los que no se reconocen se te dicen. Puedes subir el archivo completo: no se repite.',
      'No descuenta ni sanciona: solo dice qué hay registrado.',
    ],
  },
  '/checadores': {
    para: 'Conectar el checador al sistema, para que mande solo cada registro.',
    pasos: [
      'Escribe dónde va a estar y su número de serie, que viene en su etiqueta, y pulsa «Agregar checador».',
      'Abre «Cómo conectar un checador» y pon en el aparato lo que ahí dice. Es una sola vez.',
      'En un minuto debe decir «Conectado». Desde entonces, cada registro llega solo a «Asistencia».',
      'En el aparato, da de alta a cada persona con su número de expediente. Si no coincide, aquí sale el número que hay que corregir.',
    ],
    saber: [
      'Al comprarlo, pide que sea de asistencia (no solo de control de acceso), con «ADMS», también llamado servidor en la nube, y con HTTPS. Así vienen muchos modelos de ZKTeco.',
      'Si se va la red, el checador guarda los registros y los manda al volver. En «Asistencia» sale un aviso si deja de responder.',
      'La huella y el rostro se quedan en el aparato: el sistema solo recibe quién y a qué hora. Aun así son datos delicados: pregunta a la Unidad de Transparencia, o usa tarjeta.',
      'La hora se la pone el sistema. Si llega adelantada, sale un aviso.',
      'Cuando corrijas un número, apaga y prende el checador para que mande todo otra vez. Si no llega, baja su archivo y súbelo en «Asistencia».',
      'No compartas su número de serie: es con lo que el sistema lo reconoce.',
      'Si un día falla, una tableta sirve de repuesto: agrégala sin número de serie, abre ahí su enlace y los docentes escanean con su celular el código que muestra.',
      'El enlace de una tableta se muestra una vez y es como una llave. Si lo tuvo quien no debía, usa «Otro enlace».',
    ],
  },
  '/mi-asistencia': {
    para: 'Ver a qué hora llegaste, cómo vas y justificar.',
    pasos: [
      'Al llegar, regístrate en el checador. Aquí ves a qué hora quedaste y tus clases de hoy.',
      'Si te faltó un registro, pulsa «Justificar» en esa clase, elige el motivo y mándalo. También sirve para avisar antes.',
      'Abajo ves si la aceptaron y, si no, por qué. Mientras nadie la revise, puedes retirarla.',
    ],
    saber: [
      'Una vez basta para las clases seguidas. Si tienes más de una hora libre o vuelves en la tarde, regístrate otra vez.',
      'Si el checador no te reconoció, avísale a quien lleva la asistencia: puede anotarte.',
      'Si el checador es una tableta, te registras con tu celular: abre ahí esta página, pulsa «Usar este celular» una sola vez y, al llegar, escanea el código. Solo puede ser un celular.',
      'El sistema no guarda tu ubicación, tu huella ni tu cara. No escribas datos de salud: con «Permiso» basta.',
    ],
  },
  '/mis-planeaciones': {
    para: 'Escribir la carta descriptiva y la planeación, hora por hora, de cada materia que das.',
    pasos: [
      'Pulsa «Empezar» en una materia. Primero va la carta descriptiva: objetivos, metodología, qué se evalúa y cuánto cuenta, y recursos.',
      'Luego cada hora: tócala, escribe y pulsa «Guardar y seguir» para pasar a la que sigue.',
      'Si se parece a la anterior, usa «Copiar lo de la hora…» y cambia lo que sea distinto.',
      'Cuando acabes, «Ver PDF», imprímela y fírmala.',
    ],
    saber: [
      'Está terminada cuando la evaluación suma 100 % y ninguna hora tiene huecos. Puedes guardar a medias y seguir otro día.',
      'Es más rápido en Excel: en «Cargar desde Excel» descarga el machote, que trae un renglón por hora y lo que ya escribiste, llénalo y súbelo.',
      'Para no empezar de cero, sube el Excel del semestre pasado o el que te pase otro docente de la misma materia.',
      'El nombre de la materia, la carrera, el semestre, tu nombre y las horas se ponen solos en el PDF.',
      'Tiene la forma del syllabus que pide PRODEP para el Perfil Deseable.',
      'Aunque des la materia en varios grupos, es una sola. Si dejas de darla, lo que escribiste se conserva.',
      'Entras con tu número de expediente. Si dice que tu cuenta no es de un docente, avisa al administrador.',
    ],
  },
  '/salones': {
    para: 'Las aulas, los laboratorios y las salas de cómputo donde se dan las clases.',
    pasos: [
      '«Agregar salón»: su nombre, qué es y cuántos lugares tiene.',
      'Tócalo para corregirlo.',
    ],
    saber: [
      'El que ya tuvo clases no se borra: desmarca «Se usa» y ya no sale al armar un horario.',
    ],
  },
  '/docentes': {
    para: 'Qué da cada docente, cuántas horas suma y a qué horas puede.',
    pasos: [
      'Elige el semestre y busca por nombre. Al buscar salen todos los empleados, también quienes todavía no dan nada.',
      'Toca su nombre y anota qué materias da, cómo quiere cada una (de una hora o de varias seguidas) y lo más que da a la semana. Las que ya le diste en un grupo salen solas.',
      'Elige «No puede» o «Prefiere» y toca las horas. Con el día o la hora marcas todo el renglón.',
      'Pulsa «Guardar». Con «Su horario» ves el del semestre.',
    ],
    saber: [
      'Los docentes salen de Personas, Empleados.',
      'Cada docente también puede decir sus horas en «Mi horario», con su cuenta.',
      'Si da una materia, también da las equivalentes de otros planes.',
      'Si puede en la mañana y otra vez en la tarde, marca «No puede» solo en lo de en medio.',
      'Si lleva más horas de las que da, se avisa antes de armar el horario, pero no lo impide.',
    ],
  },
  '/materias': {
    para: 'Las materias de cada plan de estudios.',
    pasos: [
      'Elige la carrera y el plan.',
      'Cárgalas desde Excel, con el formato de la Facultad o el machote, o una por una con «Agregar materia».',
      'Marca las optativas.',
      'Si lleva horas de práctica, di en qué laboratorios puede ser. Si no conviene que vaya tan seguida, pon cuántas horas al día como máximo.',
      'Si una materia se llama igual en otro plan, sale un aviso: ábrelo y di si es la misma.',
    ],
    saber: ['Cambiar el plan no cambia los grupos que ya se abrieron.'],
  },
  '/equivalentes': {
    para: 'La misma materia en los planes de varias carreras, para saber qué grupos podrían tomarla juntos.',
    pasos: [
      'En «Por revisar» salen solas las que se llaman igual en otro plan. No importan los acentos, ni que una diga «II» y otra «2».',
      'Deja marcadas las que de verdad son la misma y pulsa «Son la misma». Si ninguna lo es, «No son la misma»: no se vuelve a preguntar.',
      'Si son la misma y no se llaman igual, usa «Juntar materias» y elige una de cada plan.',
      'Si te equivocaste, búscala en «Ya confirmadas» y quítala. Si dijiste que no y sí eran, júntalas en «Juntar materias».',
    ],
    saber: [
      'Avisa si no tienen las mismas horas a la semana, pero no lo impide.',
      'Solo puede ir una materia de cada plan.',
      'Al cargar un plan nuevo, o si una materia cambia de nombre, vuelve a preguntar por ella.',
      'Al armar el horario, el sistema junta solo a los que puede.',
      'Al abrir un grupo, cada materia dice qué otros grupos la llevan ese semestre y con qué docente.',
      'Para que la tomen juntos, ponles en Horario el mismo docente, la misma hora y el mismo salón.',
    ],
  },
  '/encuesta-de-materias': {
    para: 'Avisar a los alumnos de las materias con costo que se van a abrir, saber cuántos llevarían cada una, y que se apunten y las paguen.',
    pasos: [
      'Elige el semestre y cuáles son: «Intrasemestrales», durante el semestre, o «Intersemestrales», al terminar: las de verano se abren en enero – junio. Cada una es su propia encuesta.',
      'Pulsa «Abrir la encuesta», pon el último día para contestar y con qué se cobra cada materia. Desde ese momento les sale en su página.',
      'Cada alumno marca las de su plan que llevaría. Aquí salen primero las más pedidas; toca cuántos son para ver quiénes.',
      'Cuando una sea segura, marca «Ya es seguro que se abre»: los alumnos de esa carrera lo ven, con su precio, y a quien la eligió le sale arriba en su página.',
      'Al marcarla se abre sola su grupo, uno para todas sus carreras. Ahí mismo pulsa «Poner docente» y luego «Poner horas y salón»: donde no se puede, dice por qué.',
      'Lo que pones lo ven en ese momento los alumnos en su página y el docente en «Mi horario».',
      'Desde ahí el alumno pulsa «Apuntarme»: le queda por pagar, hace su ficha y paga como todo lo demás. Cuando caja valida su pago, su lugar es seguro.',
      'Aquí ves de cada materia cuántos se apuntaron y cuántos ya tienen su lugar seguro; al tocar cuántos son, cómo va cada uno. «Copiar la lista» la deja lista para pegarla en Excel o en un correo.',
      'Si alguien se apuntó y no pagó, ahí mismo pulsa «Quitar a quienes no pagaron»: deja de deberla.',
    ],
    saber: [
      'Contestar no inscribe ni cobra nada, y el alumno puede cambiar lo que eligió hasta el último día. Apuntarse sí le cobra: es otro botón, y solo sale en las que ya es seguro que se abren.',
      'El alumno se puede quitar solo mientras no haga su ficha. Si la hizo y no la paga, se vence y entonces ya se puede quitar.',
      'Quien debe una cuota interna vencida no se puede apuntar hasta que la pague.',
      'No la cobres también en Adeudos: la debería dos veces.',
      'Si una materia ya no se va a abrir, quita la marca: a los apuntados se les quita el cobro. Si alguien ya pagó o tiene su ficha, el sistema no deja: a quien pagó, caja primero le anula su pago, para devolvérselo.',
      'El sistema no exige un mínimo de alumnos: dice cuántos van y la Facultad decide.',
      'De intrasemestrales solo salen las que no lleva ningún grupo ese semestre, ni en otra carrera si es equivalente. De intersemestrales salen todas.',
      'Si algún día se autorizan en invierno, es lo mismo: se abre la de agosto – diciembre.',
      'La misma materia en varias carreras se cuenta junta, si ya se dijo que es equivalente.',
      'Si nadie ha elegido una materia y de todos modos se va a abrir, búscala por su nombre.',
      'El precio se pone en Pagos, en «Conceptos y precios», con «Se carga en la cuenta del alumno» marcado; uno para las intrasemestrales y otro para las intersemestrales. Mientras no se elija, el alumno lee que tienen costo, sin decir cuánto, y no se puede apuntar.',
      'Solo la ven los alumnos activos. A quien no tiene anotados su carrera y su plan se le pide que vaya con su secretaria.',
      'Una intrasemestral no puede chocar con las demás clases del semestre. Las intersemestrales van aparte, en «Verano» o «Invierno», y solo pueden chocar entre ellas.',
      'En las intersemestrales pones las horas que quieras a la semana, porque son pocas semanas. En las intrasemestrales, las que lleva la materia.',
      'Las horas en que un docente dijo que no puede también se respetan en vacaciones.',
      'Si quitas la marca de «Ya es seguro que se abre», también se borran su docente y su horario.',
      'El sistema no avisa a los alumnos si cambias el horario, ni si dos materias a las que se apuntaron son a la misma hora.',
      'Si marcaste una antes de que se le pudiera poner docente, quita la marca y vuelve a ponerla.',
    ],
  },
  '/extracurriculares': {
    para: 'Actividades extracurriculares de las 6 áreas oficiales (40 h por área), con aprobación, programa PDF, sesiones, inscritos y pase de lista.',
    pasos: [
      '«Proponer actividad» crea una propuesta pendiente de aprobación con área, periodo (YYYY-1 o YYYY-2), valor de 1 a 40 h, modalidad, fechas, cupo y carreras.',
      'El administrador, secretario académico o coordinador aprueba, rechaza (con motivo) o cancela la actividad, y ajusta topes desde «Áreas y topes».',
      'Quien creó la actividad, un encargado o coordinación sube el programa en PDF (máx. 10 MB), agrega sesiones, inscribe alumnos y pasa lista.',
    ],
    saber: [
      'Las horas válidas se acumulan entre todas las áreas; cada 40 h válidas acreditan el siguiente nivel AE1 a AE6 (máximo 240 h).',
      'Cada área tiene un tope de 40 h. Si un alumno ya cubrió un área, puede inscribirse, pero el sistema le avisa que las horas adicionales se pierden.',
      'Solo cuentan las asistencias marcadas en actividades aprobadas e inscripciones activas.',
    ],
  },
  '/liberacion-ae': {
    para: 'Liberar materias AE1 a AE6 (individual o masivamente) y descargar las constancias en PDF.',
    pasos: [
      'Elige el periodo (ej. 2027-1) y revisa la lista de alumnos con horas válidas suficientes.',
      'Quien tiene permiso de liberar marca uno o varios alumnos, elige 1 o 2 materias AE si les alcanzan las horas y pulsa «Liberar seleccionadas».',
      'En el historial inferior descarga la constancia PDF de cada liberación (folio AE-XXXX).',
    ],
    saber: [
      'La liberación es secuencial (AE1, luego AE2, hasta AE6) y permite máximo 2 liberaciones por semestre por alumno.',
      'El excedente de horas en un área cubierta no se suma para liberar el siguiente nivel.',
    ],
  },
  '/reportes-ae': {
    para: 'Avance por área y por carrera, y alumnos activos en rezago de actividades extracurriculares.',
    pasos: [
      'En «Avance» revisa totales de horas válidas, perdidas, alumnos cubiertos por área y promedio por carrera.',
      'En «Rezago» consulta alumnos activos con más de 15 días sin actividad o sin horas acreditadas.',
      'Usa «Descargar Excel» para exportar cualquiera de los dos reportes.',
    ],
  },
  '/oficios': {
    para: 'Redactor tipo Word para oficios libres con hoja membretada oficial, borradores sin folio, varios firmantes o comisiones, firma digital opcional, código QR, PDF, Word (.docx) y archivo de acuses.',
    pasos: [
      'Pulsa «Nuevo oficio» para abrir el redactor con vista previa en vivo. Puedes empezar desde cero o elegir un machote en «Cargar machote».',
      'Usa la barra de formato para aplicar negritas (Ctrl+B), cursivas (Ctrl+I), subrayado (Ctrl+U), alineación, sangría, subtítulos, listas, tablas simples, líneas y saltos de página.',
      'En «Firmantes» agrega uno, varios o toda una comisión (con encabezados como «Vo. Bo.» o «Por la Comisión»), reordénalos y activa la firma digital PNG si el puesto ya la tiene registrada.',
      'Guarda como «Borrador» si quieres revisarlo después sin gastar número. Cuando esté listo, pulsa «Emitir oficio» para asignar el folio anual automático (y sellar con código QR si activaste esa opción).',
      'Desde cualquier oficio puedes abrir el PDF oficial, descargar el Word (.docx) editable, duplicarlo como borrador, subir el acuse PDF escaneado (máx. 10 MB), marcarlo enviado/respondido o cancelarlo con motivo.',
      'Usa «Machotes» para editar o borrar plantillas reutilizables, «Firmas digitales» para subir rúbricas PNG/JPG (con opción de quitar fondo blanco) y «Series» para administrar los prefijos.',
    ],
    saber: [
      'Quien solo entra ve únicamente los oficios que él hizo; quien gestiona Oficios y minutas los ve todos.',
      'Un borrador no consume folio; solo se asigna al emitir. Un oficio cancelado conserva su número y su motivo.',
      'Si activas el código QR, el texto y las firmas quedan sellados al emitir y cualquier persona puede verificar su autenticidad en /verificar. Para corregir un oficio sellado, usa «Duplicar como borrador».',
      'Al emitir con firma digital se guarda una copia exacta de la rúbrica en ese oficio: cambiarla después no altera oficios anteriores.',
    ],
  },
  '/minutas': {
    para: 'Convocar a una junta y dejar escrito qué se trató y qué se acordó, con su hoja para firmar.',
    pasos: [
      '«Convocar junta» pone día, hora, lugar, asunto, orden del día y a quién se convoca. En «Comentarios» va lo que deben llevar o preparar, y en «Es continuación de», la junta anterior, si viene de otra. Cada quien contesta aquí, en Inicio o en Calendario si va, y «Avisar por WhatsApp» lleva el mensaje ya escrito.',
      'El día de la junta toca «Empezar la minuta»: llegan marcados los que dijeron que sí. Si no se convocó, usa «Nueva minuta».',
      'En «Escribir o corregir» marca quién fue y anota qué se dijo de cada punto. Después agrega los acuerdos en su punto, con responsable y fecha límite.',
      'Arriba salen los pendientes de juntas anteriores del mismo tipo: ahí mismo se marca «Ya se cumplió».',
      '«Aprobar» la cierra y se descarga su PDF para firmar; si ocupa varias hojas, cada una lleva el título y su número de página. Ya aprobada solo se mueve el avance de sus acuerdos.',
      'Si la junta no se hizo o la minuta está mal, cancélala: queda guardada con su número y sus acuerdos abiertos ya no se piden.',
    ],
    saber: [
      'Cada quien ve solo las juntas a las que está convocado, a las que asistió o donde tiene un acuerdo; quien faltó no ve la minuta. Quien gestiona Oficios y minutas las ve todas.',
      'Para verlas y contestar aquí, la persona necesita su cuenta, con su número de expediente como usuario, y permiso de entrar a Oficios y minutas. A los invitados de fuera se les agrega solo con su nombre.',
      'Si cambias el día o la hora de una junta convocada, todos vuelven a contestar.',
      'La minuta de una academia nace al pasar lista en Academias: su gente, su día y su lugar se cambian allá.',
    ],
  },
  '/acuerdos': {
    para: 'En qué va cada acuerdo de todas las juntas, y cuáles ya se pasaron de su fecha.',
    pasos: [
      'Usa los filtros para ver acuerdos abiertos, vencidos o solo los asignados a ti.',
      'Toca un acuerdo para actualizar su estado y nota de avance.',
    ],
    saber: [
      'Quien solo tiene permiso de entrada puede actualizar el avance de los acuerdos donde es responsable.',
      'Quien gestiona Oficios y minutas puede descargar el seguimiento completo en Excel.',
    ],
  },
  '/mis-evidencias': {
    para: 'Que cada profesor de tiempo completo junte, durante el año, lo que le piden en Perfil Deseable (PRODEP), SNII y el estímulo docente de la UAdeC.',
    pasos: [
      'En cuanto te den una constancia, pulsa «Agregar evidencia»: qué es, su nombre, su fecha y el PDF.',
      'Abre una convocatoria para ver qué está listo y qué falta. «Agregar», junto a lo que falta, ya trae solo lo que sirve para eso.',
      'Cuando abra la convocatoria, «Bajar la carpeta» te da todo en orden: una carpeta por requisito y un índice en Excel.',
    ],
    saber: [
      'Tus planeaciones terminadas, tus cursos de Capacitación con constancia en PDF y las reuniones de academia a las que fuiste salen solos: no los subas.',
      'La misma evidencia sirve para las tres: súbela una vez.',
      'De lo que dura (una tesis, un comité, un proyecto) se pide cuándo empezó y cuándo terminó. Si sigue, deja vacío el final.',
      '«Falta» es indispensable. «Suma puntos» no lo es, pero te sube el estímulo. «Es de ese año» todavía no se puede juntar.',
      'El sistema cuenta papeles; no dice si te lo van a dar. Los requisitos cambian cada año: revisa siempre la convocatoria en la página oficial.',
      'Los ves tú y Vinculación, que puede abrirlos para ayudarte, pero no cambiarlos.',
      'No guardes aquí exámenes ni su material, para que no se filtren.',
      'De julio en adelante se prepara la convocatoria del año que sigue.',
    ],
  },
  '/evidencias': {
    para: 'Que Vinculación vea qué le falta a cada profesor de tiempo completo y se lo busque.',
    pasos: [
      'La primera vez, abajo, en «Quiénes son PTC», marca a cada uno.',
      'Elige la convocatoria. Cada renglón es un requisito: tócalo para ver a quiénes les falta y cuánto llevan.',
      'Toca un nombre para ver lo suyo, abrir sus documentos o bajar su carpeta.',
    ],
    saber: [
      'Si a varios les falta lo mismo, conviene buscarlo junto: un curso para todos, un comité, un proyecto con una empresa.',
      'Cada docente entra con su número de expediente y el permiso «Entrar» de este módulo. Solo él agrega, cambia o quita lo suyo.',
      'Al quitar a alguien de la lista, lo que guardó se conserva.',
    ],
  },
  '/reservas': {
    para: 'Apartar espacios (auditorio, salas, aulas) y recursos (proyectores, sonido) evitando empalmes con las clases del horario.',
    pasos: [
      '«Nueva reserva» muestra en vivo las clases y reservas ocupadas de ese espacio y fecha antes de guardar.',
      'Usa los filtros para ver reservas activas, pendientes de autorizar, en uso, retrasadas o solo las tuyas.',
      'Abre cualquier folio para descargar el comprobante PDF; quien administra puede aprobar, rechazar con motivo, entregar o recibir la devolución.',
    ],
    saber: [
      'Si el espacio está ligado a un salón de Horarios, el sistema bloquea automáticamente cualquier empalme con clases.',
      'Las fechas marcadas como inhábiles o vacaciones en Calendario liberan los salones de clases.',
    ],
  },
  '/espacios-recursos': {
    para: 'Catálogo de espacios físicos y equipo reservable, mostrando quién los tiene en uso actualmente.',
    pasos: [
      'Filtra por espacios o equipos para consultar ubicación, capacidad, si requiere autorización y si está en uso.',
      'Quien administra Reservas agrega o edita recursos y los vincula a un salón de Horarios o a un equipo de Mantenimiento.',
    ],
  },
  '/contabilidad': {
    para: 'Estado de ingresos y egresos por rubro y centro de costo, flujo bancario y cierres mensuales.',
    pasos: [
      'Elige el periodo o usa los atajos (Este mes, Mes anterior, Este semestre, Este año) para ver el resultado neto.',
      'Descarga el estado financiero en PDF o en Excel (4 hojas: Resumen, Por rubro, Por centro y Gastos directos).',
      'En «Cierres mensuales», Contabilidad cierra un mes para proteger sus cifras; quien autoriza puede reabrirlo con motivo.',
    ],
    saber: [
      'Un mes cerrado bloquea nuevas capturas, ediciones o anulaciones de gastos con fecha dentro de ese mes.',
    ],
  },
  '/gastos-contables': {
    para: 'Registro de gastos fuera de compras (comisiones bancarias, servicios, viáticos) y conciliación con salidas del banco.',
    pasos: [
      '«Nuevo gasto o comisión» registra el movimiento asignándole rubro de egreso y centro de costo (nunca en efectivo).',
      'Las comisiones bancarias quedan autorizadas al registrarse; otros gastos esperan autorización de una persona distinta.',
      'Abre cualquier folio para subir o ver su comprobante PDF y ligarlo con una salida bancaria sin conciliar del mismo monto, o usa «Conciliar manual» si no se ha subido el archivo del banco.',
    ],
  },
  '/clasificacion-contable': {
    para: 'Asignar rubros contables a conceptos de ingreso y órdenes de compra, y mantener el catálogo de rubros y centros de costo.',
    pasos: [
      'En «Órdenes de compra» asigna rubro de egreso y centro de costo a cada compra autorizada.',
      'En «Conceptos de ingresos» asigna rubro de ingreso a cada concepto activo de Pagos.',
      'En «Rubros contables» y «Centros de costo» administra las claves que alimentan los reportes.',
    ],
  },
  '/badges': {
    para: 'Controlar y revocar insignias digitales verificables (Open Badges 3.0) firmadas criptográficamente con Ed25519.',
    pasos: [
      'Consulta las cifras de vigentes, emitidas este mes, activas en catálogo y revocadas.',
      'Pulsa «Emitir insignia» para otorgar una a un alumno (por matrícula), empleado (por expediente) o persona externa, con evidencia opcional.',
      'Usa «Emisión masiva» para emitir un lote pegando una matrícula, expediente o «Nombre, correo» por línea; omite duplicados vigentes y reporta errores.',
      'Abre el detalle de cualquier folio BG-XXXX para ver su página pública (/insignia/<código>), descargar PNG horneado (OB 3.0), certificado PDF con QR o compartir en LinkedIn.',
      'Para invalidar una insignia usa «Revocar credencial» con motivo obligatorio: nunca se borra y aparece en la lista pública 1EdTechRevocationList.',
    ],
  },
  '/catalogo-badges': {
    para: 'Definir los logros (Achievement) que se podrán otorgar como Open Badges 3.0.',
    pasos: [
      'El catálogo arranca limpio hasta que definas tu estrategia (por ejemplo, «Programador Jr. en Python»).',
      'Crea una insignia indicando nombre, tipo OB 3.0, descripción, criterios, habilidades/etiquetas, vigencia opcional y color de acento.',
      'Si no subes una imagen PNG, el sistema genera un emblema FIME automático; también puedes subir un PNG/JPG/WebP (máx. 2 MB) que se limpia y ajusta a 512×512.',
      'En «Identidad Open Badges 3.0» revisa el emisor did:web, /.well-known/did.json, el perfil del emisor y la lista de revocaciones.',
      'En producción ejecuta «python manage.py generar_llave_badges» y guarda el valor en BADGES_LLAVE_PRIVADA antes de emitir insignias públicas.',
    ],
  },
  '/gestion-cursos': {
    para: 'Crear y publicar cursos, talleres y diplomados con módulos, lecciones en Markdown seguro (con vista previa), materiales múltiples (PDF, PowerPoint, Word, Excel, imágenes, ZIP o texto), vista previa como alumno, evaluaciones autocalificables con explicación, sesiones con pase de lista, avisos, foro de dudas, estadísticas y vínculo opcional a Pagos y Badges.',
    pasos: [
      'El catálogo arranca vacío hasta que des de alta tu primer curso, taller o diplomado.',
      'Asigna título, clave única, modalidad, horas, cupo opcional, concepto de cobro para alumnos/exalumnos y concepto distinto opcional para externos (si no se define, se usa el primero), e insignia Open Badges 3.0 opcional.',
      'Pulsa «Contenido y lecciones» en la fila del curso para abrir el editor (si aún no tiene módulos verás una guía de 3 pasos).',
      'Agrega o edita módulos y lecciones en Markdown (con botón «Vista previa»), enlace de video o reunión externa (https://) y múltiples archivos de apoyo: PDF, PPTX, DOCX, XLSX, PNG, JPG, WEBP, ZIP, TXT o CSV (máx. 5 MB c/u y 15 por lección). Puedes adjuntarlos al crear o editar la lección, o con «+ Subir archivos» en su fila.',
      'Pulsa «Ver como alumno» para revisar cómo se muestran las lecciones, la galería de imágenes y el visor PDF integrado antes de publicar.',
      'Crea o edita evaluaciones (asociadas a un módulo o generales) y preguntas con explicación opcional que solo se muestra al participante cuando aprueba o agota intentos.',
      'Dentro del curso consulta las estadísticas (tasa de terminación, avance promedio, calificación media), programa sesiones para pasar lista (recalcula asistencia y concluye automáticamente), publica avisos y responde dudas del foro.',
      'Usa «Duplicar» para clonar un curso como borrador (módulos, lecciones con PDF y materiales adjuntos, evaluaciones y preguntas con explicación) sin copiar inscripciones, avisos, mensajes ni sesiones.',
      'Publica el curso para que aparezca en /cursos y en el portal de alumnos.',
    ],
  },
  '/inscripciones-cursos': {
    para: 'Dar seguimiento paginado a alumnos y participantes externos inscritos, inscribir por lote, revisar proyectos con su nota, liberar fichas vencidas, generar códigos de acceso, ajustar asistencia exacta y emitir constancias PDF o insignias.',
    pasos: [
      'Filtra por búsqueda, curso, origen (alumno o externo), estado o entregas por revisar; el Excel descargado respeta todos los filtros e incluye columnas de avance y proyecto.',
      'Inscribe manualmente a un alumno por matrícula, usa «Inscripción masiva» pegando una lista de matrículas (salta ya inscritos y reporta errores) o pulsa «Liberar fichas vencidas».',
      'Revisa entregas de proyecto (viendo la nota del participante, PDF o enlace), devuelve observaciones o aprueba para cerrar automáticamente el curso si se cumplen los requisitos.',
      'Para externos que olvidaron su contraseña, genera un «Código de acceso» de 8 dígitos (vigente 24 h) desde su inscripción.',
      'Ajusta el porcentaje exacto de asistencia (0–100 %), cancela con motivo confirmado, concluye inscripciones pagadas y descarga la constancia PDF con QR.',
    ],
  },
  '/administracion/alumnos': {
    para: 'El padrón: quién es alumno, quién egresó y quién causó baja.',
    pasos: [
      '«Actualizar padrón» sube el Excel completo del sistema escolar.',
      'Antes de guardar dice quiénes son nuevos, quiénes cambian y quiénes ya no vienen.',
      'A los que ya no vienen, márcalos como egresados o bajas: ahí mismo o después, uno por uno o varios juntos.',
      'Si alguien que se había ido vuelve a venir, márcalo para reactivarlo: es un reingreso.',
      'Para poner o corregir la carrera, elige a uno o a varios, escoge su carrera y su plan y pulsa «Cambiar carrera».',
    ],
    saber: [
      'El padrón no trae la carrera. En «Sin carrera» están los activos a los que les falta: sin ella, sus fichas de la cuota no salen con las de su carrera.',
      'Control Escolar y Secretaría Académica cambian la carrera y si es activo, egresado o baja; el padrón solo lo sube el administrador.',
      'Cambiar la carrera no modifica los documentos ya hechos. La bitácora guarda la que tenían antes.',
      'Mantenlo al día: de aquí salen la cuota de cada ciclo, las bajas y los reingresos por cobrar.',
      'Sube siempre la lista completa, no solo los nuevos.',
      'Nadie se borra: sus documentos y sus pagos se conservan.',
      'Pulsa «Expediente» en un alumno para ver en una sola pantalla sus adeudos, pagos, documentos, solicitudes, préstamos, casos de atención y extracurriculares: lo que te toque ver.',
    ],
  },
  '/administracion/empleados': {
    para: 'Los trabajadores: para sus constancias, para elegir docentes y para darles acceso.',
    pasos: [
      '«Descargar machote», llénalo y súbelo.',
      'Para corregir a uno, vuelve a subir su renglón: se actualiza por su expediente.',
      '«Crear cuentas de docentes» genera las cuentas del grupo «Docentes» que faltan, con contraseña inicial única para imprimir o bajar en CSV.',
    ],
    saber: ['Las contraseñas iniciales solo se muestran al crearlas: entrégalas en mano.'],
  },
  '/administracion/carreras': {
    para: 'Las carreras y sus planes de estudio.',
    pasos: [
      'Agrega una carrera o un plan, con cuántos semestres dura.',
      'Apaga un plan solo cuando ya no tenga alumnos en curso.',
    ],
  },
  '/administracion/modulos': {
    para: 'Encender y apagar las partes del sistema.',
    pasos: ['Cada módulo tiene su interruptor. Apagado, desaparece del menú de todos.'],
    saber: ['Apagarlo no borra nada: al encenderlo vuelve como estaba.'],
  },
  '/administracion/usuarios': {
    para: 'Quién entra al sistema y qué puede hacer.',
    pasos: [
      '«Nuevo usuario»: su nombre de usuario, contraseña inicial y su grupo (puesto).',
      'También puedes elegir «Copiar permisos de otra persona» para clonar en un clic el puesto de un compañero.',
      'Revisa el bloque «Acceso resultante» para confirmar qué módulos tendrá.',
      'Si esa persona necesita una excepción, abre «Ajustar permisos uno por uno» (o usa «Quitar ajustes individuales» para volver solo a sus grupos).',
      'Si alguien cambió de celular, «Quitar su app de códigos»: la configura al volver a entrar.',
      'Si alguien se va, apaga su cuenta. Lo que hizo se conserva.',
    ],
    saber: [
      'Una cuenta nueva nace sin acceso hasta que le asignes un grupo o un permiso.',
      'En la lista de usuarios ves los grupos de cada persona y puedes buscar también por nombre de grupo.',
    ],
  },
  '/administracion/grupos': {
    para: 'Puestos de la Facultad: permisos iguales para varias personas.',
    pasos: [
      'Abre «Guía de grupos recomendados» para revisar los 13 puestos óptimos FIME (con segregación de funciones) y crear los que falten o ajustar los existentes en un clic.',
      'Pulsa «Personas» en un grupo para marcar o quitar a varios integrantes de golpe.',
      'Al crear un grupo nuevo puedes elegir una plantilla recomendada y luego ajustar cada módulo con «Sin acceso», «Solo entrar» o «Todo».',
    ],
    saber: [
      'Si cambias el grupo, cambia para todos los que están en él.',
      'Los grupos ya sembrados (Secretarias, Mantenimiento, Docentes, Control Escolar y Secretaría Académica) no se sobrescriben solos: tú decides si aplicas el perfil recomendado.',
    ],
  },
  '/administracion/bitacora': {
    para: 'Quién entró, qué cambió y quién vio los datos de alguien, con fecha y hora.',
    pasos: [
      'Busca por persona, por folio o por lo que se hizo.',
      'Para saber quién vio los datos de un alumno, elige «También quién vio datos» y busca su matrícula.',
    ],
    saber: ['No se puede editar ni borrar.'],
  },
}

/** Lo que no está en el menú y le sirve a todos. */
export const ENTRAR: Guia = {
  para: 'Cada persona tiene su usuario. No lo compartas: todo queda a su nombre.',
  pasos: [
    'Escribe tu usuario y tu contraseña.',
    'La primera vez, escanea el cuadro con una app de códigos en tu celular, como Google Authenticator.',
    'Desde entonces, cada vez que entres escribe el código de 6 dígitos que da la app.',
  ],
  saber: [
    'Si olvidas tu contraseña o cambias de celular, el administrador lo arregla en Usuarios.',
    'Si se cierra tu sesión a medio trabajo, vuelve a entrar: lo que escribías sigue ahí.',
  ],
}

/** Las páginas que usan los de afuera, sin entrar al sistema. */
export const AFUERA: (Guia & { a: string; titulo: string })[] = [
  {
    a: '/alumnos',
    titulo: 'La página de los alumnos',
    para: 'Cada alumno entra con su matrícula para pedir documentos, ver lo que debe y pagarlo.',
    pasos: [
      'La primera vez crea su contraseña con el código que le da su secretaria. Si el sistema ya manda correos, también puede pulsar «Mandarme el código por correo».',
      'En la pestaña «Por pagar» ve lo que debe: elige qué va a pagar y hace su ficha.',
      'En «Mis trámites» pide su constancia, abre su ficha y la descarga ahí mismo cuando se valida su pago.',
      'Si están encendidos, en «Avisos y talleres» consulta avisos oficiales, fechas próximas, el material de laboratorio prestado y puede reportar fallas (con foto opcional o escaneando el QR del equipo).',
      'En «Atención» (si está encendido) envía dudas, quejas o sugerencias con folio AT-XXXX y sigue la respuesta; acoso, violencia o discriminación se canalizan a la Defensoría / Protocolo de la UAdeC.',
      'En «Materias» (cuando la Facultad lo abre) ve cuánto cuestan las intrasemestrales o las intersemestrales y marca cuáles llevaría. En las que ya es seguro que se abren pulsa «Apuntarme»: le queda en «Por pagar», y su lugar es seguro cuando se valida su pago. Ahí mismo ve quién la da, qué días, a qué hora y en qué salón.',
      'En «Extracurriculares» (si está encendido) ve su avance en las 6 áreas (tope 40 h c/u), sus constancias AE y se inscribe a actividades aprobadas; si un área ya se cubrió, se le avisa sin bloquearlo.',
      'En «Mis datos» descarga todo lo que hay de él o pide que se corrija o se borre algo.',
      'Para una beca acude con su secretaria y lleva la convocatoria.',
    ],
    saber: [
      'Quien egresa o causa baja conserva su cuenta, con las condiciones de un exalumno.',
      'Los avisos marcados como importantes aparecen arriba, sin cambiar de pestaña.',
      'Se puede agregar a la pantalla de inicio del celular como app web.',
      'Necesita encendido el módulo «Solicitudes en línea».',
    ],
  },
  {
    a: '/avisar',
    titulo: 'Avisar que ya pagué',
    para: 'Con el código de su ficha, quien pagó lo avisa desde su celular, sin cuenta.',
    pasos: [
      'Escanea el QR de la ficha o escribe su código.',
      'Dice si lo que se le cobra está bien.',
      'Para transferir por SPEI usa «Copiar CLABE» y «Copiar monto exacto».',
      'Escribe la clave de rastreo de su SPEI, o sube la foto de su ticket con su nombre o su firma.',
      'Ve «En revisión» hasta que caja lo valida. Si se rechaza, ahí lee por qué.',
    ],
  },
  {
    a: '/servicios',
    titulo: 'Servicios para exalumnos y externos',
    para: 'Lo que se les ofrece, con su precio.',
    pasos: [
      'Sale lo que se marcó «Se ve en la página de alumnos y externos» en Conceptos y precios.',
    ],
  },
  {
    a: '/privacidad',
    titulo: 'Aviso de privacidad',
    para: 'Cualquiera lee qué datos se usan y para qué.',
    pasos: ['Sale el que se publicó en Datos personales.'],
  },
  {
    a: '/verificar',
    titulo: 'Verificar un documento',
    para: 'Cualquiera comprueba que un documento es auténtico.',
    pasos: [
      'Escanea el QR del documento o escribe su código, y compara los datos.',
      'Si dice que está cancelado o que tiene inconsistencias, no lo aceptes y avisa a la Facultad.',
    ],
  },
  {
    a: '/insignia',
    titulo: 'Verificar una insignia (Open Badges 3.0)',
    para: 'Cualquiera comprueba la firma Ed25519 de una insignia emitida por la Facultad.',
    pasos: [
      'Escribe el código de verificación, comprueba un archivo PNG horneado o pega un token VC-JWT.',
      'Si está vigente, ofrece el botón «Agregar a LinkedIn», descarga en PNG OB 3.0, certificado PDF con QR, JSON-LD y VC-JWT.',
    ],
  },
  {
    a: '/cursos',
    titulo: 'Catálogo y aula de cursos y diplomados',
    para: 'Alumnos y personas externas consultan la oferta publicada, ven su estante «Mis cursos», se inscriben, estudian lección por lección y descargan constancias.',
    pasos: [
      'Los alumnos con sesión en /alumnos entran directo; las personas externas crean su cuenta con correo y contraseña, pueden recuperarla con un código de 8 dígitos («Olvidé mi contraseña», por correo o entregado por coordinación) y cambiarla dentro del aula.',
      'Los cursos pueden mostrar tarifa diferenciada para alumnos/exalumnos y para personas externas. Los cursos con costo generan una ficha en Pagos; el contenido (incluyendo avisos, sesiones y foro) se desbloquea en cuanto Caja valida el pago. Si una ficha vence sin pagarse ni avisarse, puede regenerarse desde el aula.',
      'El aula muestra avisos fijados, barra de progreso, índice lateral por módulo, sesiones y asistencia, foro de dudas (general y por lección), lecciones en Markdown seguro con enlaces etiquetados de video/reunión y PDF de apoyo, navegación Anterior / Completar y siguiente / Siguiente, e historial de exámenes con explicaciones al aprobar o agotar intentos.',
    ],
  },
  {
    a: '/constancia-curso',
    titulo: 'Verificar una constancia de curso o diplomado',
    para: 'Cualquiera comprueba por código QR la validez de una constancia expedida al concluir un curso.',
    pasos: [
      'Escanea el código QR del PDF o escribe el código para revisar folio, curso, duración y fecha de acreditación.',
    ],
  },
]

/** Para la dirección: quién hace qué y con qué permisos. */
export const PERSONAS: { quien: string; hace: string; permisos: string }[] = [
  {
    quien: 'Secretarias',
    hace: 'Hacen constancias, fichas de pago y lo que piden los alumnos en línea; reportan fallas.',
    permisos:
      'Grupo «Secretarias» (o aplicar su perfil recomendado en Grupos de permisos). Trámites, fichas, solicitudes, atención, oficios (consulta), reservas y mantenimiento.',
  },
  {
    quien: 'Control Escolar y Secretaría Académica',
    hace: 'Ponen y corrigen la carrera y estado de los alumnos; Control Escolar también lleva constancias, adeudos y liberación AE; Secretaría Académica coordina además horarios, docentes, cursos, badges y capacitación.',
    permisos:
      'Grupos «Control Escolar» y «Secretaría Académica» (disponibles y ajustables con un clic desde Guía de grupos recomendados).',
  },
  {
    quien: 'Caja',
    hace: 'Valida los pagos, guarda el recibo oficial y saca el corte. No concilia el banco ni cambia precios.',
    permisos: 'Grupo «Caja»: Pagos (entrar y caja), Trámites (entrar y caja).',
  },
  {
    quien: 'Quien lleva los adeudos',
    hace: 'Carga exámenes, bajas, reingresos y lo que deben de antes.',
    permisos: 'Incluido en «Control Escolar» (o Pagos: entrar y adeudos).',
  },
  {
    quien: 'Contadora',
    hace: 'Concilia con el banco, hace las órdenes de compra, guarda facturas, paga, clasifica gastos y cierra mes. No valida caja ni autoriza sus propias compras/gastos.',
    permisos: 'Grupo «Contabilidad y Compras».',
  },
  {
    quien: 'Secretario administrativo',
    hace: 'Autoriza las compras y gastos, revisa qué entró, qué salió y qué no cuadra, baja la carpeta de auditoría y pone los precios y los días para pagar la cuota.',
    permisos: 'Grupo «Secretario Administrativo».',
  },
  {
    quien: 'Coordinación de Carrera',
    hace: 'Arma materias, grupos y horarios, coordina y lleva la asistencia de docentes, aprueba actividades extracurriculares, publica avisos y atiende casos.',
    permisos: 'Grupo «Coordinación de Carrera».',
  },
  {
    quien: 'Docentes',
    hace: 'Reportan fallas, piden limpieza y hacen la rutina de su taller, si se les encarga. Ven su horario, dicen a qué horas pueden, planean sus clases, ven su asistencia y la justifican, y contestan si van a las reuniones de su academia. Quien coordina una, convoca y pasa lista. Si dan una extracurricular, la proponen y pasan lista. Ven solo lo suyo.',
    permisos: 'Grupo «Docentes» (perfil recomendado disponible en Guía de grupos recomendados).',
  },
  {
    quien: 'Quien arma los horarios',
    hace: 'Lleva las materias de cada plan, abre los grupos, pone quién da cada materia, arma y publica el horario, y abre las intra e intersemestrales.',
    permisos:
      'Materias y horarios: entrar y armar (incluido en «Coordinación de Carrera» y «Secretaría Académica»).',
  },
  {
    quien: 'Quien coordina a los docentes',
    hace: 'Anota qué materias da cada uno y a qué horas puede, pide las planeaciones y arma las academias.',
    permisos: 'Docentes: entrar y coordinar. Quien solo los consulta: entrar y ver a todos.',
  },
  {
    quien: 'Quien lleva la asistencia de los docentes',
    hace: 'Conecta los checadores, ve qué clases no tienen registro, anota a quien no pudo registrarse y revisa las justificaciones.',
    permisos: 'Docentes: entrar y asistencia.',
  },
  {
    quien: 'Quien atiende los datos personales',
    hace: 'Publica el aviso de privacidad y contesta, antes de su día límite, lo que cada persona pide sobre sus datos.',
    permisos: 'Grupo «Protección de Datos».',
  },
  {
    quien: 'Mantenimiento e intendencia',
    hace: 'Atienden las fallas y la limpieza que se pide, programan las rutinas y llevan el equipo de los talleres y los insumos.',
    permisos: 'Grupo «Mantenimiento».',
  },
  {
    quien: 'Encargados de talleres y laboratorios',
    hace: 'Prestan y reciben herramienta y equipo de talleres; quien administra lleva el catálogo y resuelve adeudos de material.',
    permisos: 'Grupo «Talleres y Laboratorios».',
  },
  {
    quien: 'Vinculación y Cursos',
    hace: 'Gestiona cursos y diplomados (LMS), insignias Open Badges 3.0, evidencias de todos los PTC y capacitación del personal.',
    permisos: 'Grupo «Vinculación y Cursos».',
  },
  {
    quien: 'Quien lleva la agenda y avisos',
    hace: 'Publica fechas del calendario interno (festivos y vacaciones incluidos) y avisos oficiales por carrera o área.',
    permisos: 'Agenda (Calendario y avisos): entrar y publicar.',
  },
  {
    quien: 'Quien lleva capacitación',
    hace: 'Registra cursos, certificaciones, PRODEP/SNI y constancias PDF del personal, y descarga el Excel para acreditaciones.',
    permisos: 'Capacitación: entrar y administrar (incluido en «Vinculación y Cursos»).',
  },
  {
    quien: 'Atención a alumnos',
    hace: 'Asigna, responde y cierra dudas, quejas y sugerencias con folio AT-XXXX y vigila que no se venzan.',
    permisos:
      'Atención: entrar y atender (incluido en «Secretarias», «Control Escolar» y «Coordinación de Carrera»).',
  },
  {
    quien: 'Coordinación y encargados de Extracurriculares',
    hace: 'Encargados proponen actividades y pasan lista; coordinación o secretario académico aprueban actividades, gestionan áreas y ven avance/rezago; quien libera acredita AE1–AE6 (máx. 2 por semestre) y descarga constancias.',
    permisos: 'Extracurriculares: entrar, coordinar y/o liberar.',
  },
  {
    quien: 'Profesores de tiempo completo y Vinculación',
    hace: 'Cada PTC guarda sus evidencias para Perfil Deseable, SNII y estímulo docente; Vinculación dice quiénes son PTC, ve qué les falta y se lo busca.',
    permisos:
      'Evidencias de PTC: entrar para los docentes y, para Vinculación, también ver las de todos.',
  },
  {
    quien: 'Secretaría de Dirección (Oficios y minutas)',
    hace: 'Redacta oficios libres tipo Word (borradores sin folio, machotes, múltiples firmantes/Vo. Bo./comisiones, firma digital PNG opcional, código QR verificable, PDF oficial y Word .docx), archiva acuses, convoca juntas, levanta sus minutas y da seguimiento a los acuerdos.',
    permisos:
      'Oficios y minutas: entrar (ver los oficios que hizo y sus juntas, y avanzar sus acuerdos) y gestionar (emitir y administrar).',
  },
  {
    quien: 'Encargado de espacios y recursos (Reservas)',
    hace: 'Administra el catálogo de espacios y equipos (vinculándolos con salones de Horarios), autoriza o rechaza apartados y registra entregas y devoluciones.',
    permisos: 'Reservas: entrar (apartar y ver disponibilidad) y administrar.',
  },
  {
    quien: 'Contabilidad y Secretaría Administrativa (Contabilidad)',
    hace: 'Contabilidad clasifica ingresos/compras en rubros y centros de costo, registra comisiones y gastos directos, concilia salidas y cierra el mes; otra persona con permiso de autorizar aprueba gastos y reabre meses cerrados.',
    permisos: 'Contabilidad: entrar, operar y/o autorizar.',
  },
  {
    quien: 'Coordinación de insignias (Badges)',
    hace: 'Define el catálogo Open Badges 3.0 (por ejemplo, «Programador Jr. en Python»), emite insignias individuales o en lote y revoca las que proceda con motivo.',
    permisos:
      'Badges: entrar (consultar y descargar) y administrar (catálogo, emitir, revocar y Excel).',
  },
  {
    quien: 'Coordinación e instructores de cursos y diplomados (LMS)',
    hace: 'Coordinación crea, duplica y publica cursos, define tarifas diferenciadas, inscribe por lote, libera fichas vencidas y genera códigos de acceso para externos; los instructores asignados editan módulos, lecciones y evaluaciones, programan sesiones y pasan lista, publican avisos, responden dudas del foro, revisan entregas, ven estadísticas y concluyen solo sus cursos.',
    permisos:
      'Cursos: entrar (consulta, reportes y gestión operativa solo de cursos donde esté asignado como instructor) y administrar (catálogo completo, publicación, duplicado, inscripción masiva, códigos externos y liberación de fichas vencidas).',
  },
  {
    quien: 'Dirección',
    hace: 'Ve el Tablero ejecutivo y reportes, supervisa finanzas y autoriza compras y gastos (sin tocar caja ni banco). El administrador total configura módulos y permisos.',
    permisos: 'Grupo «Dirección» (o cuenta Administrador para configuración técnica total).',
  },
]

/** Para la dirección: lo que hay que dejar listo antes de que empiece un ciclo. */
export const PARA_EMPEZAR: { que: string; a: string; donde: string }[] = [
  { que: 'Enciende Pagos y Solicitudes en línea.', a: '/administracion/modulos', donde: 'Módulos' },
  {
    que: 'Crea las cuentas de tu personal y dale a cada quien su grupo.',
    a: '/administracion/usuarios',
    donde: 'Usuarios',
  },
  { que: 'Sube el padrón más reciente.', a: '/administracion/alumnos', donde: 'Alumnos' },
  {
    que: 'Escribe la cuenta de banco donde pagan los alumnos.',
    a: '/administracion/cuenta-de-banco',
    donde: 'Cuenta de banco',
  },
  {
    que: 'Pon los precios y marca la cuota interna como «Todos la pagan cada ciclo».',
    a: '/administracion/conceptos',
    donde: 'Conceptos y precios',
  },
  {
    que: 'Pon los días para pagar la cuota y carga lo que deben de antes. Ya que se cargó la del ciclo, imprime las fichas por carrera.',
    a: '/adeudos',
    donde: 'Adeudos',
  },
  {
    que: 'Revisa los textos, enciende los documentos que se van a hacer y los que se piden en línea.',
    a: '/administracion/tipos',
    donde: 'Tipos de documento',
  },
  {
    que: 'Publica el aviso de privacidad, ya revisado.',
    a: '/datos-personales',
    donde: 'Datos personales',
  },
  { que: 'Escribe quién firma.', a: '/administracion/puestos', donde: 'Puestos y firmas' },
  {
    que: 'Si aquí se arman los horarios: abre los grupos, anota qué da cada docente y arma el horario.',
    a: '/grupos',
    donde: 'Grupos',
  },
  {
    que: 'Pide a los docentes la planeación de sus materias, con su último día.',
    a: '/planeaciones',
    donde: 'Planeaciones',
  },
]
