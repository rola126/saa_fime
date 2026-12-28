"""Lógica de negocio del módulo Cursos y diplomados."""

import io
import os
import re
import zipfile
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from acceso.modulos import encendidos
from constancias.models import Alumno
from pagos.models import Pago, TipoPersona, perfil_de
from pagos.services import crear_ficha

from .models import (
    MAX_MATERIAL,
    MAX_PDF,
    AsistenciaSesion,
    AvanceLeccion,
    CuentaExterna,
    Curso,
    EntregaCurso,
    Evaluacion,
    InscripcionCurso,
    IntentoEvaluacion,
    Leccion,
    MaterialLeccion,
    ModuloCurso,
    Pregunta,
    SesionCurso,
    validar_url_segura,
)

NOMBRE_SEGURO = re.compile(r"[^A-Za-z0-9._-]+")
MAX_IMAGEN_PIXELES = 15_000_000
MAX_ZIP_DESCOMPRIMIDO = 50 * 1024 * 1024
MIME_OOXML = {
    ".pptx": (
        "ppt/presentation.xml",
        MaterialLeccion.TipoMaterial.PRESENTACION,
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ),
    ".docx": (
        "word/document.xml",
        MaterialLeccion.TipoMaterial.DOCUMENTO,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".xlsx": (
        "xl/workbook.xml",
        MaterialLeccion.TipoMaterial.HOJA,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
}
EXTENSIONES_PERMITIDAS = (
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".pptx",
    ".docx",
    ".xlsx",
    ".zip",
    ".txt",
    ".csv",
)


def _limpiar_nombre_pdf(nombre: str) -> str:
    base = os.path.basename(nombre or "documento.pdf")
    limpio = NOMBRE_SEGURO.sub("_", base).strip("._") or "documento"
    if not limpio.lower().endswith(".pdf"):
        limpio = f"{limpio}.pdf"
    return limpio[:180]


def _limpiar_nombre_archivo(nombre: str, ext: str) -> str:
    base = os.path.basename(nombre or f"material{ext}")
    raiz, _ = os.path.splitext(base)
    limpio = NOMBRE_SEGURO.sub("_", raiz).strip("._") or "material"
    largo_max = 180 - len(ext)
    return f"{limpio[:largo_max]}{ext}"


def _validar_imagen(datos: bytes, fmt: str, mime: str) -> tuple[bytes, str]:
    try:
        with Image.open(io.BytesIO(datos), formats=(fmt,)) as original:
            ancho, alto = original.size
            if ancho * alto > MAX_IMAGEN_PIXELES:
                raise ValidationError(
                    {"archivo": "La imagen es demasiado grande; redúcela primero."}
                )
            transpuesta = ImageOps.exif_transpose(original)
            salida = io.BytesIO()
            if fmt == "JPEG":
                limpia = transpuesta.convert("RGB")
                limpia.save(salida, "JPEG", quality=88, optimize=True)
            else:
                limpia = transpuesta.convert("RGBA")
                limpia.save(salida, fmt, optimize=True)
            return salida.getvalue(), mime
    except ValidationError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
    ) as error:
        raise ValidationError(
            {"archivo": f"La imagen no es un archivo {fmt} válido."}
        ) from error


def _validar_zip(datos: bytes, *, requerido: str | None = None) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(datos), "r") as zf:
            infos = zf.infolist()
            total_descomprimido = sum(info.file_size for info in infos)
            if total_descomprimido > MAX_ZIP_DESCOMPRIMIDO:
                raise ValidationError(
                    {"archivo": "El archivo comprimido excede el tamaño permitido."}
                )
            nombres = set(zf.namelist())
            if requerido is not None and requerido not in nombres:
                raise ValidationError(
                    {"archivo": "El archivo no corresponde al formato indicado."}
                )
            if zf.testzip() is not None:
                raise ValidationError({"archivo": "El archivo comprimido está dañado."})
    except ValidationError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError) as error:
        raise ValidationError(
            {"archivo": "El archivo comprimido o de Office no es válido."}
        ) from error


def validar_pdf_subido(archivo) -> tuple[bytes, str]:
    """Valida que un archivo subido sea PDF real y no rebase ``MAX_PDF``."""
    if archivo is None:
        raise ValidationError({"archivo": "Selecciona un archivo PDF."})
    if getattr(archivo, "size", 0) > MAX_PDF:
        mb = MAX_PDF // (1024 * 1024)
        raise ValidationError({"archivo": f"El PDF no debe pesar más de {mb} MB."})
    datos = archivo.read()
    if len(datos) > MAX_PDF:
        mb = MAX_PDF // (1024 * 1024)
        raise ValidationError({"archivo": f"El PDF no debe pesar más de {mb} MB."})
    if not datos.startswith(b"%PDF-"):
        raise ValidationError({"archivo": "El archivo debe ser un PDF válido."})
    return datos, _limpiar_nombre_pdf(getattr(archivo, "name", "archivo.pdf"))


def validar_material_subido(archivo) -> dict:
    """Valida extensión y firma real de un material de apoyo para lección."""
    if archivo is None:
        raise ValidationError({"archivo": "Selecciona un archivo para subir."})
    mb = MAX_MATERIAL // (1024 * 1024)
    if getattr(archivo, "size", 0) > MAX_MATERIAL:
        raise ValidationError(
            {"archivo": f"Cada archivo no debe pesar más de {mb} MB."}
        )
    nombre_crudo = getattr(archivo, "name", "") or "material"
    _, ext = os.path.splitext(nombre_crudo)
    ext = ext.lower()
    if ext not in EXTENSIONES_PERMITIDAS:
        permitidos = ", ".join(EXTENSIONES_PERMITIDAS)
        raise ValidationError({"archivo": f"Formato no permitido. Usa: {permitidos}."})
    datos = archivo.read()
    if not datos:
        raise ValidationError({"archivo": "El archivo está vacío."})
    if len(datos) > MAX_MATERIAL:
        raise ValidationError(
            {"archivo": f"Cada archivo no debe pesar más de {mb} MB."}
        )

    nombre = _limpiar_nombre_archivo(nombre_crudo, ext)
    if ext == ".pdf":
        if not datos.startswith(b"%PDF-"):
            raise ValidationError({"archivo": "El archivo no es un PDF válido."})
        tipo, mime = MaterialLeccion.TipoMaterial.PDF, "application/pdf"
    elif ext == ".png":
        datos, mime = _validar_imagen(datos, "PNG", "image/png")
        tipo = MaterialLeccion.TipoMaterial.IMAGEN
    elif ext in (".jpg", ".jpeg"):
        datos, mime = _validar_imagen(datos, "JPEG", "image/jpeg")
        tipo = MaterialLeccion.TipoMaterial.IMAGEN
    elif ext == ".webp":
        datos, mime = _validar_imagen(datos, "WEBP", "image/webp")
        tipo = MaterialLeccion.TipoMaterial.IMAGEN
    elif ext in MIME_OOXML:
        requerido, tipo, mime = MIME_OOXML[ext]
        _validar_zip(datos, requerido=requerido)
    elif ext == ".zip":
        _validar_zip(datos)
        tipo, mime = MaterialLeccion.TipoMaterial.ARCHIVO, "application/zip"
    else:
        if b"\x00" in datos:
            raise ValidationError(
                {"archivo": "El archivo de texto contiene datos no válidos."}
            )
        try:
            datos.decode("utf-8")
        except UnicodeDecodeError:
            datos.decode("latin-1")
        tipo = MaterialLeccion.TipoMaterial.ARCHIVO
        mime = (
            "text/csv; charset=utf-8" if ext == ".csv" else "text/plain; charset=utf-8"
        )

    return {
        "contenido": datos,
        "nombre_archivo": nombre,
        "tipo": tipo,
        "mime": mime,
        "tamano": len(datos),
    }


def sincronizar_pago(inscripcion: InscripcionCurso) -> InscripcionCurso:
    """Activa una inscripción ``pendiente_pago`` en cuanto su ficha queda pagada."""
    if inscripcion.estado != InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO:
        return inscripcion
    pagada = False
    if inscripcion.ficha_id is None:
        concepto = inscripcion.curso.concepto_para(
            es_externo=bool(inscripcion.cuenta_externa_id)
        )
        pagada = concepto is None
    else:
        pagada = Pago.objects.filter(
            ficha_id=inscripcion.ficha_id, anulado=None
        ).exists()
    if pagada:
        inscripcion.estado = InscripcionCurso.EstadoInscripcion.ACTIVA
        inscripcion.save(update_fields=["estado"])
    return inscripcion


def liberar_vencidas(*, curso: Curso | None = None) -> int:
    """Cancela inscripciones con ficha vencida y sin aviso para liberar su cupo."""
    ahora = timezone.now()
    qs = InscripcionCurso.objects.filter(
        estado=InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO,
        ficha__isnull=False,
        ficha__avisada__isnull=True,
        ficha__vence__lte=ahora,
    ).exclude(ficha__pagos__in=Pago.objects.filter(anulado=None))
    if curso is not None:
        qs = qs.filter(curso=curso)
    return qs.update(
        estado=InscripcionCurso.EstadoInscripcion.CANCELADA,
        cancelada_en=ahora,
        motivo_cancelacion="Ficha de pago vencida sin cubrir.",
    )


def cupo_ocupado(curso: Curso) -> int:
    """Inscripciones no canceladas de un curso."""
    return curso.inscripciones.exclude(
        estado=InscripcionCurso.EstadoInscripcion.CANCELADA
    ).count()


def inscribir(
    *,
    curso: Curso,
    alumno: Alumno | None = None,
    cuenta_externa: CuentaExterna | None = None,
    usuario=None,
    permitir_no_publicado: bool = False,
) -> InscripcionCurso:
    """Inscribe a un alumno o externo; genera ficha en ``pagos`` si tiene costo."""
    if bool(alumno) == bool(cuenta_externa):
        raise ValidationError("Indica exactamente un alumno o una cuenta externa.")

    with transaction.atomic():
        curso = (
            Curso.objects.select_for_update(of=("self",))
            .select_related("concepto", "concepto_externo")
            .get(pk=curso.pk)
        )
        if not curso.activo:
            raise ValidationError({"curso": "Este curso no está disponible."})
        if not permitir_no_publicado and not curso.publicado:
            raise ValidationError({"curso": "Este curso aún no está publicado."})

        filtro = {"curso": curso}
        if alumno:
            filtro["alumno"] = alumno
        else:
            filtro["cuenta_externa"] = cuenta_externa

        existente = (
            InscripcionCurso.objects.filter(**filtro)
            .exclude(estado=InscripcionCurso.EstadoInscripcion.CANCELADA)
            .first()
        )
        if existente is not None:
            sincronizar_pago(existente)
            return existente

        if curso.cupo is not None and cupo_ocupado(curso) >= curso.cupo:
            liberar_vencidas(curso=curso)
            if cupo_ocupado(curso) >= curso.cupo:
                raise ValidationError({"curso": "Este curso ya llenó su cupo."})

        es_externo = cuenta_externa is not None
        concepto = curso.concepto_para(es_externo=es_externo)
        ficha = None
        estado = InscripcionCurso.EstadoInscripcion.ACTIVA
        if concepto is not None:
            tipo = perfil_de(alumno) if alumno else TipoPersona.EXTERNO
            ficha = crear_ficha(
                usuario,
                tipo=tipo,
                renglones=[{"concepto": concepto, "cantidad": 1}],
                alumno=alumno,
                cliente="" if alumno else cuenta_externa.tercero.nombre,
            )
            estado = InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO

        return InscripcionCurso.objects.create(
            curso=curso,
            alumno=alumno,
            cuenta_externa=cuenta_externa,
            ficha=ficha,
            estado=estado,
        )


def regenerar_ficha(inscripcion: InscripcionCurso) -> InscripcionCurso:
    """Genera una nueva ficha en ``pagos`` cuando la anterior venció sin aviso."""
    with transaction.atomic():
        inscripcion = (
            InscripcionCurso.objects.select_for_update(of=("self",))
            .select_related(
                "curso",
                "curso__concepto",
                "curso__concepto_externo",
                "alumno",
                "cuenta_externa",
                "cuenta_externa__tercero",
                "ficha",
            )
            .get(pk=inscripcion.pk)
        )
        sincronizar_pago(inscripcion)
        if inscripcion.estado in (
            InscripcionCurso.EstadoInscripcion.ACTIVA,
            InscripcionCurso.EstadoInscripcion.COMPLETADA,
        ):
            return inscripcion
        if inscripcion.estado != InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO:
            raise ValidationError("Esta inscripción no está pendiente de pago.")
        if not inscripcion.ficha_vencida:
            raise ValidationError(
                "La ficha actual sigue vigente o ya tiene un aviso de pago."
            )
        es_externo = bool(inscripcion.cuenta_externa_id)
        concepto = inscripcion.curso.concepto_para(es_externo=es_externo)
        if concepto is None:
            inscripcion.estado = InscripcionCurso.EstadoInscripcion.ACTIVA
            inscripcion.save(update_fields=["estado"])
            return inscripcion
        tipo = perfil_de(inscripcion.alumno) if not es_externo else TipoPersona.EXTERNO
        nueva = crear_ficha(
            None,
            tipo=tipo,
            renglones=[{"concepto": concepto, "cantidad": 1}],
            alumno=inscripcion.alumno,
            cliente="" if not es_externo else inscripcion.cuenta_externa.tercero.nombre,
        )
        inscripcion.ficha = nueva
        inscripcion.save(update_fields=["ficha"])
        return inscripcion


def duplicar_curso(
    curso: Curso, *, usuario, clave: str = "", titulo: str = ""
) -> Curso:
    """Clona un curso como borrador con módulos, lecciones (y PDFs) y evaluaciones."""
    base_clave = re.sub(r"[^a-z0-9-]+", "-", (clave or f"{curso.clave}-copia").lower())
    base_clave = base_clave.strip("-")[:50] or "curso-copia"
    clave_final = base_clave
    if Curso.objects.filter(clave=clave_final).exists():
        if clave:
            raise ValidationError({"clave": "Ya existe un curso con esa clave."})
        n = 2
        while Curso.objects.filter(clave=f"{base_clave[:54]}-{n}").exists():
            n += 1
        clave_final = f"{base_clave[:54]}-{n}"

    with transaction.atomic():
        nuevo = Curso.objects.create(
            clave=clave_final,
            titulo=(titulo or f"{curso.titulo} (Copia)")[:180],
            tipo=curso.tipo,
            modalidad=curso.modalidad,
            descripcion=curso.descripcion,
            objetivos=curso.objetivos,
            instructor_nombre=curso.instructor_nombre,
            instructor_usuario=curso.instructor_usuario,
            duracion_horas=curso.duracion_horas,
            fecha_inicio=curso.fecha_inicio,
            fecha_fin=curso.fecha_fin,
            cupo=curso.cupo,
            concepto=curso.concepto,
            concepto_externo=curso.concepto_externo,
            insignia=curso.insignia,
            requiere_proyecto=curso.requiere_proyecto,
            instrucciones_proyecto=curso.instrucciones_proyecto,
            requiere_asistencia=curso.requiere_asistencia,
            asistencia_minima_pct=curso.asistencia_minima_pct,
            publicado=False,
            activo=True,
            creado_por=usuario,
        )
        mapa_modulos: dict[int, ModuloCurso] = {}
        for mod in curso.modulos.all().order_by("orden", "id"):
            nuevo_mod = ModuloCurso.objects.create(
                curso=nuevo,
                titulo=mod.titulo,
                descripcion=mod.descripcion,
                orden=mod.orden,
            )
            mapa_modulos[mod.id] = nuevo_mod
            for lec in mod.lecciones.all().order_by("orden", "id"):
                nueva_lec = Leccion.objects.create(
                    modulo=nuevo_mod,
                    titulo=lec.titulo,
                    contenido=lec.contenido,
                    video_url=lec.video_url,
                    enlace_url=lec.enlace_url,
                    archivo_pdf=lec.archivo_pdf,
                    archivo_nombre=lec.archivo_nombre,
                    duracion_min=lec.duracion_min,
                    orden=lec.orden,
                    obligatoria=lec.obligatoria,
                )
                for mat in lec.materiales.all().order_by("orden", "id"):
                    MaterialLeccion.objects.create(
                        leccion=nueva_lec,
                        titulo=mat.titulo,
                        nombre_archivo=mat.nombre_archivo,
                        tipo=mat.tipo,
                        mime=mat.mime,
                        tamano=mat.tamano,
                        contenido=mat.contenido,
                        orden=mat.orden,
                    )
        for ev in curso.evaluaciones.all().order_by("orden", "id"):
            nueva_ev = Evaluacion.objects.create(
                curso=nuevo,
                modulo=mapa_modulos.get(ev.modulo_id) if ev.modulo_id else None,
                titulo=ev.titulo,
                instrucciones=ev.instrucciones,
                calificacion_minima=ev.calificacion_minima,
                intentos_maximos=ev.intentos_maximos,
                activa=ev.activa,
                orden=ev.orden,
            )
            for preg in ev.preguntas.all().order_by("orden", "id"):
                Pregunta.objects.create(
                    evaluacion=nueva_ev,
                    enunciado=preg.enunciado,
                    opciones=list(preg.opciones),
                    correcta=preg.correcta,
                    explicacion=preg.explicacion,
                    orden=preg.orden,
                )
        return nuevo


def calcular_progreso(inscripcion: InscripcionCurso) -> dict:
    """Calcula avance de lecciones, evaluaciones, proyecto, asistencia y cierre."""
    curso = inscripcion.curso
    lecciones_qs = Leccion.objects.sin_pdf().filter(
        modulo__curso=curso, obligatoria=True
    )
    ids_obligatorias = list(lecciones_qs.values_list("id", flat=True))
    total_lecciones = len(ids_obligatorias)
    completadas_ids = set(
        AvanceLeccion.objects.filter(inscripcion=inscripcion).values_list(
            "leccion_id", flat=True
        )
    )
    lecciones_hechas = sum(1 for lid in ids_obligatorias if lid in completadas_ids)
    porcentaje_lecciones = (
        round((lecciones_hechas / total_lecciones) * 100)
        if total_lecciones > 0
        else 100
    )

    evaluaciones = list(
        Evaluacion.objects.filter(curso=curso, activa=True).prefetch_related(
            "preguntas"
        )
    )
    evals_con_preguntas = [e for e in evaluaciones if e.preguntas.all()]
    mejores: dict[int, IntentoEvaluacion] = {}
    for intento in IntentoEvaluacion.objects.filter(
        inscripcion=inscripcion, evaluacion__in=evals_con_preguntas
    ).order_by("-calificacion", "-id"):
        if intento.evaluacion_id not in mejores:
            mejores[intento.evaluacion_id] = intento

    evals_aprobadas = sum(
        1 for e in evals_con_preguntas if mejores.get(e.id) and mejores[e.id].aprobado
    )
    total_evals = len(evals_con_preguntas)
    calificacion_promedio: Decimal | None = None
    if total_evals > 0 and len(mejores) == total_evals:
        suma = sum(
            (mejores[e.id].calificacion for e in evals_con_preguntas), Decimal(0)
        )
        calificacion_promedio = (suma / Decimal(total_evals)).quantize(Decimal("0.01"))
    elif mejores:
        suma = sum((m.calificacion for m in mejores.values()), Decimal(0))
        calificacion_promedio = (suma / Decimal(len(mejores))).quantize(Decimal("0.01"))

    entrega = EntregaCurso.objects.sin_pdf().filter(inscripcion=inscripcion).first()
    proyecto_ok = (not curso.requiere_proyecto) or (
        entrega is not None and entrega.estado == EntregaCurso.EstadoEntrega.APROBADA
    )
    asistencia_ok = (not curso.requiere_asistencia) or (
        inscripcion.asistencia_pct >= curso.asistencia_minima_pct
    )
    lecciones_ok = lecciones_hechas >= total_lecciones
    evaluaciones_ok = evals_aprobadas >= total_evals

    pago_ok = inscripcion.pago_cubierto
    tiene_requisitos = (
        total_lecciones > 0
        or total_evals > 0
        or curso.requiere_proyecto
        or curso.requiere_asistencia
    )
    requisitos_cumplidos = (
        pago_ok
        and tiene_requisitos
        and lecciones_ok
        and evaluaciones_ok
        and proyecto_ok
        and asistencia_ok
    )

    return {
        "pago_cubierto": pago_ok,
        "lecciones_completadas": lecciones_hechas,
        "lecciones_totales": total_lecciones,
        "porcentaje_lecciones": porcentaje_lecciones,
        "evaluaciones_aprobadas": evals_aprobadas,
        "evaluaciones_totales": total_evals,
        "calificacion_promedio": (
            float(calificacion_promedio) if calificacion_promedio is not None else None
        ),
        "proyecto_requerido": curso.requiere_proyecto,
        "proyecto_estado": entrega.estado if entrega else None,
        "proyecto_ok": proyecto_ok,
        "asistencia_requerida": curso.requiere_asistencia,
        "asistencia_minima_pct": curso.asistencia_minima_pct,
        "asistencia_pct": inscripcion.asistencia_pct,
        "asistencia_ok": asistencia_ok,
        "requisitos_cumplidos": requisitos_cumplidos,
        "lecciones_completadas_ids": sorted(completadas_ids),
    }


def _buscar_credencial_vigente(inscripcion: InscripcionCurso):
    from badges.models import Credencial

    ahora = timezone.now()
    qs = Credencial.objects.filter(
        insignia_id=inscripcion.curso.insignia_id, revocada_en__isnull=True
    ).filter(Q(vence_en__isnull=True) | Q(vence_en__gte=ahora))
    if inscripcion.alumno_id:
        return qs.filter(alumno_id=inscripcion.alumno_id).first()
    correo = inscripcion.participante_correo
    if correo:
        return qs.filter(
            alumno__isnull=True,
            empleado__isnull=True,
            receptor_correo__iexact=correo,
        ).first()
    return None


def emitir_badge_inscripcion(
    inscripcion: InscripcionCurso, *, usuario_emisor=None, base_url: str = ""
):
    """Emite o vincula la insignia Open Badges 3.0 al completar el curso."""
    if inscripcion.estado != InscripcionCurso.EstadoInscripcion.COMPLETADA:
        raise ValidationError(
            "La insignia solo puede emitirse cuando el curso está completado."
        )
    if inscripcion.credencial_badge_id:
        return inscripcion.credencial_badge
    insignia = inscripcion.curso.insignia
    if insignia is None or not insignia.activa or "badges" not in encendidos():
        return None

    existente = _buscar_credencial_vigente(inscripcion)
    if existente is not None:
        inscripcion.credencial_badge = existente
        inscripcion.save(update_fields=["credencial_badge"])
        return existente

    from badges.crypto import base_url_publica
    from badges.services import emitir_credencial

    emisor = (
        usuario_emisor
        or inscripcion.curso.instructor_usuario
        or inscripcion.curso.creado_por
    )
    url_base = (base_url or base_url_publica()).rstrip("/")
    evidencia = f"{url_base}/constancia-curso/{inscripcion.codigo}" if url_base else ""
    cred = emitir_credencial(
        insignia=insignia,
        usuario=emisor,
        base_url=url_base or "https://fime.uadec.mx",
        alumno=inscripcion.alumno,
        receptor_nombre=inscripcion.participante_nombre,
        receptor_correo=inscripcion.participante_correo,
        evidencia_url=evidencia,
        evidencia_nota=(
            f"Acreditación del {inscripcion.curso.get_tipo_display().lower()} "
            f"«{inscripcion.curso.titulo}» (folio {inscripcion.folio})."
        ),
    )
    inscripcion.credencial_badge = cred
    inscripcion.save(update_fields=["credencial_badge"])
    return cred


def evaluar_cierre(
    inscripcion: InscripcionCurso,
    *,
    usuario_emisor=None,
    base_url: str = "",
    forzar: bool = False,
) -> tuple[InscripcionCurso, dict]:
    """Evalúa si la inscripción cumplió requisitos para marcarse como completada."""
    sincronizar_pago(inscripcion)
    progreso = calcular_progreso(inscripcion)
    if inscripcion.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
        return inscripcion, progreso
    if inscripcion.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA:
        if (
            inscripcion.credencial_badge_id is None
            and inscripcion.curso.insignia_id
            and inscripcion.curso.insignia.activa
            and "badges" in encendidos()
        ):
            emitir_badge_inscripcion(
                inscripcion, usuario_emisor=usuario_emisor, base_url=base_url
            )
        return inscripcion, progreso

    if forzar and not inscripcion.pago_cubierto:
        raise ValidationError("No se puede concluir mientras el pago siga pendiente.")

    if forzar or progreso["requisitos_cumplidos"]:
        inscripcion.estado = InscripcionCurso.EstadoInscripcion.COMPLETADA
        inscripcion.completada_en = timezone.now()
        if progreso["calificacion_promedio"] is not None:
            inscripcion.calificacion_final = Decimal(
                str(progreso["calificacion_promedio"])
            ).quantize(Decimal("0.01"))
        inscripcion.save(
            update_fields=["estado", "completada_en", "calificacion_final"]
        )
        if (
            inscripcion.curso.insignia_id
            and inscripcion.curso.insignia.activa
            and "badges" in encendidos()
        ):
            emitir_badge_inscripcion(
                inscripcion, usuario_emisor=usuario_emisor, base_url=base_url
            )
    return inscripcion, progreso


def calificar_intento(
    inscripcion: InscripcionCurso,
    evaluacion: Evaluacion,
    respuestas: dict,
    *,
    base_url: str = "",
) -> dict:
    """Califica un intento en el servidor sin exponer respuestas correctas antes."""
    sincronizar_pago(inscripcion)
    if not inscripcion.pago_cubierto:
        raise ValidationError(
            "Cubre primero el pago del curso para presentar exámenes."
        )
    if inscripcion.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
        raise ValidationError("Esta inscripción está cancelada.")
    if evaluacion.curso_id != inscripcion.curso_id or not evaluacion.activa:
        raise ValidationError("Esta evaluación no está disponible para este curso.")

    preguntas = list(evaluacion.preguntas.all().order_by("orden", "id"))
    if not preguntas:
        raise ValidationError("Esta evaluación aún no tiene preguntas.")

    realizados = IntentoEvaluacion.objects.filter(
        inscripcion=inscripcion, evaluacion=evaluacion
    ).count()
    if realizados >= evaluacion.intentos_maximos:
        raise ValidationError(
            "Ya alcanzaste el número máximo de intentos para esta evaluación."
        )

    aciertos = 0
    normalizadas: dict[str, int | None] = {}
    detalles_base: list[tuple[Pregunta, bool]] = []
    for p in preguntas:
        raw = respuestas.get(str(p.id), respuestas.get(p.id))
        elegida = None
        if isinstance(raw, int) and not isinstance(raw, bool):
            elegida = raw
        elif isinstance(raw, str) and raw.isdigit():
            elegida = int(raw)
        ok = elegida is not None and elegida == p.correcta
        if ok:
            aciertos += 1
        normalizadas[str(p.id)] = elegida
        detalles_base.append((p, ok))

    total = len(preguntas)
    calificacion = (Decimal(aciertos) * Decimal(100) / Decimal(total)).quantize(
        Decimal("0.01")
    )
    aprobado = calificacion >= Decimal(evaluacion.calificacion_minima)
    restantes = max(0, evaluacion.intentos_maximos - (realizados + 1))
    revelar = aprobado or restantes == 0
    detalles = [
        {
            "pregunta": p.id,
            "correcta": ok,
            "explicacion": p.explicacion if revelar else "",
        }
        for p, ok in detalles_base
    ]

    intento = IntentoEvaluacion.objects.create(
        inscripcion=inscripcion,
        evaluacion=evaluacion,
        respuestas=normalizadas,
        aciertos=aciertos,
        total=total,
        calificacion=calificacion,
        aprobado=aprobado,
    )
    inscripcion, progreso = evaluar_cierre(inscripcion, base_url=base_url)
    return {
        "intento": {
            "id": intento.id,
            "aciertos": intento.aciertos,
            "total": intento.total,
            "calificacion": float(intento.calificacion),
            "aprobado": intento.aprobado,
            "enviado_en": intento.enviado_en,
            "detalles": detalles,
        },
        "intentos_restantes": restantes,
        "estado_inscripcion": inscripcion.estado,
        "progreso": progreso,
    }


def detalle_ultimo_intento(
    evaluacion: Evaluacion,
    intento: IntentoEvaluacion,
    *,
    revelar_explicacion: bool,
) -> list[dict]:
    """Reconstruye el resultado por pregunta del último intento guardado."""
    respuestas = intento.respuestas or {}
    detalles = []
    for p in evaluacion.preguntas.all():
        raw = respuestas.get(str(p.id), respuestas.get(p.id))
        elegida = raw if isinstance(raw, int) and not isinstance(raw, bool) else None
        ok = elegida is not None and elegida == p.correcta
        detalles.append(
            {
                "pregunta": p.id,
                "correcta": ok,
                "explicacion": p.explicacion if revelar_explicacion else "",
            }
        )
    return detalles


def guardar_entrega(
    inscripcion: InscripcionCurso,
    *,
    url_entrega: str = "",
    archivo_pdf: bytes | None = None,
    archivo_nombre: str = "",
    nota: str = "",
) -> EntregaCurso:
    """Registra o actualiza la entrega de proyecto de un participante."""
    sincronizar_pago(inscripcion)
    if not inscripcion.pago_cubierto:
        raise ValidationError(
            "Cubre primero el pago del curso para enviar tu proyecto."
        )
    if inscripcion.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
        raise ValidationError("Esta inscripción está cancelada.")
    if not inscripcion.curso.requiere_proyecto:
        raise ValidationError("Este curso no solicita entrega de proyecto.")

    url_limpia = (url_entrega or "").strip()
    if url_limpia:
        try:
            validar_url_segura(url_limpia)
        except DjangoValidationError as err:
            raise ValidationError({"url_entrega": err.messages[0]}) from err

    entrega = EntregaCurso.objects.filter(inscripcion=inscripcion).first()
    tiene_pdf = archivo_pdf is not None or (entrega is not None and entrega.con_pdf)
    if not url_limpia and not tiene_pdf:
        raise ValidationError(
            "Adjunta un archivo PDF o escribe un enlace válido a tu proyecto."
        )

    if entrega is None:
        return EntregaCurso.objects.create(
            inscripcion=inscripcion,
            url_entrega=url_limpia,
            archivo_pdf=archivo_pdf,
            archivo_nombre=archivo_nombre,
            nota=(nota or "").strip()[:2000],
            estado=EntregaCurso.EstadoEntrega.ENVIADA,
        )

    entrega.url_entrega = url_limpia
    if archivo_pdf is not None:
        entrega.archivo_pdf = archivo_pdf
        entrega.archivo_nombre = archivo_nombre
    entrega.nota = (nota or "").strip()[:2000]
    entrega.estado = EntregaCurso.EstadoEntrega.ENVIADA
    entrega.enviada_en = timezone.now()
    entrega.save()
    return entrega


def revisar_entrega(
    entrega: EntregaCurso,
    *,
    estado: str,
    retroalimentacion: str,
    usuario,
    base_url: str = "",
) -> tuple[EntregaCurso, InscripcionCurso]:
    """Aprueba o devuelve con observaciones un proyecto entregado."""
    if estado not in (
        EntregaCurso.EstadoEntrega.APROBADA,
        EntregaCurso.EstadoEntrega.OBSERVACIONES,
    ):
        raise ValidationError({"estado": "Elige «Aprobada» o «Con observaciones»."})
    entrega.estado = estado
    entrega.retroalimentacion = (retroalimentacion or "").strip()[:2000]
    entrega.revisada_por = usuario
    entrega.revisada_en = timezone.now()
    entrega.save(
        update_fields=["estado", "retroalimentacion", "revisada_por", "revisada_en"]
    )
    inscripcion = entrega.inscripcion
    if estado == EntregaCurso.EstadoEntrega.APROBADA:
        inscripcion, _ = evaluar_cierre(
            inscripcion, usuario_emisor=usuario, base_url=base_url
        )
    return entrega, inscripcion


def cancelar_inscripcion(
    inscripcion: InscripcionCurso, motivo: str
) -> InscripcionCurso:
    """Cancela una inscripción conservando el historial."""
    if inscripcion.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
        raise ValidationError("Esta inscripción ya está cancelada.")
    inscripcion.estado = InscripcionCurso.EstadoInscripcion.CANCELADA
    inscripcion.cancelada_en = timezone.now()
    inscripcion.motivo_cancelacion = (motivo or "").strip()[:300]
    inscripcion.save(update_fields=["estado", "cancelada_en", "motivo_cancelacion"])
    return inscripcion


def resumen_modulo() -> dict:
    """Indicadores rápidos para portada y encabezados."""
    return {
        "cursos_total": Curso.objects.filter(activo=True).count(),
        "cursos_publicados": Curso.objects.filter(activo=True, publicado=True).count(),
        "inscripciones_activas": InscripcionCurso.objects.filter(
            estado=InscripcionCurso.EstadoInscripcion.ACTIVA
        ).count(),
        "pendientes_pago": InscripcionCurso.objects.filter(
            estado=InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO
        ).count(),
        "completadas": InscripcionCurso.objects.filter(
            estado=InscripcionCurso.EstadoInscripcion.COMPLETADA
        ).count(),
        "entregas_por_revisar": EntregaCurso.objects.filter(
            estado=EntregaCurso.EstadoEntrega.ENVIADA
        ).count(),
    }


def para_portal(alumno: Alumno) -> dict:
    """Resumen de cursos inscritos y oferta abierta para ``/alumnos``."""
    inscripciones = (
        InscripcionCurso.objects.filter(alumno=alumno)
        .exclude(estado=InscripcionCurso.EstadoInscripcion.CANCELADA)
        .select_related(
            "curso",
            "curso__concepto",
            "curso__concepto_externo",
            "ficha",
            "credencial_badge",
        )
        .prefetch_related("ficha__pagos")
        .order_by("-inscrita_en", "-id")[:20]
    )
    mis_cursos = []
    for ins in inscripciones:
        sincronizar_pago(ins)
        prog = calcular_progreso(ins)
        mis_cursos.append(
            {
                "id": ins.id,
                "folio": ins.folio,
                "curso_clave": ins.curso.clave,
                "curso_titulo": ins.curso.titulo,
                "curso_tipo": ins.curso.get_tipo_display(),
                "modalidad": ins.curso.get_modalidad_display(),
                "estado": ins.estado,
                "pago_cubierto": ins.pago_cubierto,
                "ficha_codigo": ins.ficha.codigo if ins.ficha_id else None,
                "ficha_vencida": ins.ficha_vencida,
                "ficha_vence": ins.ficha.vence if ins.ficha_id else None,
                "porcentaje": prog["porcentaje_lecciones"],
                "codigo_constancia": (
                    ins.codigo
                    if ins.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA
                    else None
                ),
                "badge_codigo": (
                    ins.credencial_badge.codigo if ins.credencial_badge_id else None
                ),
            }
        )
    disponibles = Curso.objects.filter(activo=True, publicado=True).select_related(
        "concepto", "concepto_externo"
    )[:12]
    return {
        "inscripciones": mis_cursos,
        "disponibles": [
            {
                "clave": c.clave,
                "titulo": c.titulo,
                "tipo": c.get_tipo_display(),
                "modalidad": c.get_modalidad_display(),
                "duracion_horas": c.duracion_horas,
                "es_gratuito": c.concepto_para(es_externo=False) is None,
                "precio": (
                    f"{c.precio_alumno:.2f}" if c.precio_alumno is not None else None
                ),
                "precio_alumno": (
                    f"{c.precio_alumno:.2f}" if c.precio_alumno is not None else None
                ),
                "precio_externo": (
                    f"{c.precio_externo:.2f}" if c.precio_externo is not None else None
                ),
            }
            for c in disponibles
        ],
    }


def recalcular_asistencia_curso(
    curso: Curso, *, usuario=None, base_url: str = ""
) -> int:
    """Recalcula el % de asistencia según las sesiones registradas del curso."""
    total = curso.sesiones.count()
    if total == 0:
        return 0
    inscripciones = list(
        InscripcionCurso.objects.filter(
            curso=curso,
            estado__in=(
                InscripcionCurso.EstadoInscripcion.ACTIVA,
                InscripcionCurso.EstadoInscripcion.COMPLETADA,
            ),
        )
    )
    actualizadas = 0
    for ins in inscripciones:
        presentes = AsistenciaSesion.objects.filter(
            sesion__curso=curso, inscripcion=ins, presente=True
        ).count()
        pct = round((presentes / total) * 100)
        if ins.asistencia_pct != pct:
            ins.asistencia_pct = pct
            ins.save(update_fields=["asistencia_pct"])
            actualizadas += 1
        if ins.estado == InscripcionCurso.EstadoInscripcion.ACTIVA:
            evaluar_cierre(ins, usuario_emisor=usuario, base_url=base_url)
    return actualizadas


def registrar_asistencia_sesion(
    sesion: SesionCurso, *, presentes_ids: list[int], usuario, base_url: str = ""
) -> dict:
    """Guarda el pase de lista de una sesión ignorando IDs ajenos al curso."""
    elegidos = set(presentes_ids)
    with transaction.atomic():
        inscripciones = list(
            InscripcionCurso.objects.filter(
                curso=sesion.curso,
                estado__in=(
                    InscripcionCurso.EstadoInscripcion.ACTIVA,
                    InscripcionCurso.EstadoInscripcion.COMPLETADA,
                ),
            )
        )
        presentes_count = 0
        for ins in inscripciones:
            presente = ins.id in elegidos
            if presente:
                presentes_count += 1
            AsistenciaSesion.objects.update_or_create(
                sesion=sesion,
                inscripcion=ins,
                defaults={"presente": presente, "registrada_por": usuario},
            )
        recalcular_asistencia_curso(sesion.curso, usuario=usuario, base_url=base_url)
    return {"total_inscritos": len(inscripciones), "presentes": presentes_count}


def inscribir_masivo(*, curso: Curso, matriculas: list[str], usuario) -> dict:
    """Inscribe en lote a múltiples alumnos por matrícula sin abortar todo el lote."""
    limpias: list[str] = []
    vistas: set[str] = set()
    for raw in matriculas:
        m = raw.strip()
        if m and m not in vistas:
            vistas.add(m)
            limpias.append(m)

    alumnos_por_mat = {
        a.matricula: a for a in Alumno.objects.filter(matricula__in=limpias)
    }
    ya_ids = set(
        InscripcionCurso.objects.filter(curso=curso, alumno__matricula__in=limpias)
        .exclude(estado=InscripcionCurso.EstadoInscripcion.CANCELADA)
        .values_list("alumno__matricula", flat=True)
    )
    inscritos = 0
    ya_inscritos = 0
    errores: list[dict[str, str]] = []
    for m in limpias:
        alumno = alumnos_por_mat.get(m)
        if alumno is None:
            errores.append({"matricula": m, "motivo": "Matrícula no encontrada."})
            continue
        if m in ya_ids:
            ya_inscritos += 1
            continue
        try:
            inscribir(
                curso=curso,
                alumno=alumno,
                usuario=usuario,
                permitir_no_publicado=True,
            )
            inscritos += 1
            ya_ids.add(m)
        except ValidationError as err:
            detalle = (
                next(iter(err.detail.values()))
                if isinstance(err.detail, dict)
                else err.detail
            )
            msg = str(detalle[0] if isinstance(detalle, list) else detalle)
            errores.append({"matricula": m, "motivo": msg})
    return {
        "inscritos": inscritos,
        "ya_inscritos": ya_inscritos,
        "errores": errores,
    }


def estadisticas_curso(curso: Curso) -> dict:
    """Indicadores consolidados de desempeño e inscripciones de un curso."""
    inscripciones = list(
        InscripcionCurso.objects.filter(curso=curso)
        .select_related("curso", "curso__concepto", "curso__concepto_externo", "ficha")
        .prefetch_related("ficha__pagos")
    )
    for ins in inscripciones:
        sincronizar_pago(ins)

    activas = 0
    pendientes_pago = 0
    fichas_vencidas = 0
    completadas = 0
    canceladas = 0
    badges_emitidas = 0
    calificaciones: list[Decimal] = []
    avances: list[int] = []

    for ins in inscripciones:
        if ins.estado == InscripcionCurso.EstadoInscripcion.CANCELADA:
            canceladas += 1
            continue
        if ins.estado == InscripcionCurso.EstadoInscripcion.PENDIENTE_PAGO:
            pendientes_pago += 1
            if ins.ficha_vencida:
                fichas_vencidas += 1
        elif ins.estado == InscripcionCurso.EstadoInscripcion.ACTIVA:
            activas += 1
            avances.append(calcular_progreso(ins)["porcentaje_lecciones"])
        elif ins.estado == InscripcionCurso.EstadoInscripcion.COMPLETADA:
            completadas += 1
            avances.append(calcular_progreso(ins)["porcentaje_lecciones"])
        if ins.calificacion_final is not None:
            calificaciones.append(ins.calificacion_final)
        if ins.credencial_badge_id:
            badges_emitidas += 1

    total_inscritos = activas + pendientes_pago + completadas
    tasa = round((completadas * 100) / total_inscritos) if total_inscritos > 0 else 0
    promedio_cal = (
        float(
            (sum(calificaciones) / Decimal(len(calificaciones))).quantize(
                Decimal("0.01")
            )
        )
        if calificaciones
        else None
    )
    avance_prom = round(sum(avances) / len(avances)) if avances else 0
    entregas_pend = EntregaCurso.objects.filter(
        inscripcion__curso=curso, estado=EntregaCurso.EstadoEntrega.ENVIADA
    ).count()

    return {
        "total_inscritos": total_inscritos,
        "activas": activas,
        "pendientes_pago": pendientes_pago,
        "fichas_vencidas": fichas_vencidas,
        "completadas": completadas,
        "canceladas": canceladas,
        "tasa_completado_pct": tasa,
        "promedio_calificacion": promedio_cal,
        "avance_promedio_pct": avance_prom,
        "entregas_por_revisar": entregas_pend,
        "badges_emitidas": badges_emitidas,
    }
