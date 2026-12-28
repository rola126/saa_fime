"""Carpeta de auditoría en un clic: índice en Excel y evidencias en ZIP."""

import io
import re
import zipfile
from datetime import date

import openpyxl
from django.db.models import Max
from openpyxl.styles import Font

from compras.hoja import generar_orden
from compras.models import Complemento, Egreso, Factura, Orden, Salida
from constancias.reportes import _agregar

from .entradas_y_salidas import _no_cuadra
from .ficha import cuenta_de_banco, generar_ficha
from .models import Deposito, FotoTicket, Pago, ReciboOficial


def _nombre_seguro(texto: str) -> str:
    """Deja solo letras, dígitos, punto, guion y guion bajo (sin rutas)."""
    limpio = re.sub(r"[^A-Za-z0-9._-]+", "_", str(texto or "").strip()).strip("._")
    return limpio or "archivo"


def _extension(contenido: bytes) -> str:
    return "pdf" if contenido.startswith(b"%PDF-") else "jpg"


def _hoja(libro: openpyxl.Workbook, titulo: str, encabezados: list[str], filas: list):
    hoja = libro.create_sheet(title=titulo)
    hoja.append(encabezados)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    for fila in filas:
        _agregar(hoja, fila)
    hoja.freeze_panes = "A2"
    return hoja


def generar_carpeta(
    desde: date,
    hasta: date,
    *,
    incluir_compras: bool,
    url_aviso: str,
) -> bytes:
    """Arma el ZIP de auditoría con ``indice.xlsx`` y las evidencias del periodo."""
    pagos = list(
        Pago.objects.filter(anulado=None, fecha__range=(desde, hasta))
        .select_related("ficha__alumno", "ficha__tercero", "deposito", "recibo")
        .prefetch_related("ficha__renglones__concepto")
        .defer("recibo__pdf")
        .order_by("fecha", "id")
    )
    egresos = (
        list(
            Egreso.objects.filter(anulado=None, fecha__range=(desde, hasta))
            .select_related("orden__proveedor", "factura", "salida", "complemento")
            .order_by("fecha", "id")
        )
        if incluir_compras
        else []
    )
    dias = [m.objects.aggregate(d=Max("fecha"))["d"] for m in (Deposito, Salida)]
    ultimo = max(filter(None, dias), default=None)
    pendientes = _no_cuadra(ultimo, compras=incluir_compras)

    libro = openpyxl.Workbook()
    resumen = libro.active
    resumen.title = "Resumen"
    resumen.append(["Concepto", "Valor"])
    resumen["A1"].font = Font(bold=True)
    resumen["B1"].font = Font(bold=True)
    _agregar(resumen, ["Periodo desde", str(desde)])
    _agregar(resumen, ["Periodo hasta", str(hasta)])
    _agregar(resumen, ["Pagos validados (ingresos)", len(pagos)])
    _agregar(
        resumen,
        ["Total ingresos validados", f"{sum(p.monto for p in pagos):.2f}"],
    )
    if incluir_compras:
        _agregar(resumen, ["Pagos a proveedores (egresos)", len(egresos)])
        _agregar(
            resumen,
            ["Total egresos", f"{sum(e.monto for e in egresos):.2f}"],
        )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # shortcut: la hoja sale con la cuenta de hoy, aunque se haya pagado en otra;
        # usar la que valía entonces (CuentaDeBanco) si se cambia a medio periodo.
        con_ficha = cuenta_de_banco() is not None
        recibos_pdf = dict(
            ReciboOficial.objects.filter(pago__in=pagos, pdf__isnull=False).values_list(
                "pago_id", "pdf"
            )
        )
        fotos_por_ficha: dict[int, list[bytes]] = {}
        for foto in FotoTicket.objects.filter(
            ficha_id__in=[p.ficha_id for p in pagos]
        ).order_by("id"):
            fotos_por_ficha.setdefault(foto.ficha_id, []).append(bytes(foto.imagen))

        filas_ingresos = []
        for pago in pagos:
            ficha = pago.ficha
            carpeta = f"ingresos/{pago.fecha}_{_nombre_seguro(ficha.referencia)}"
            archivos = []
            if con_ficha:
                nombre = f"ficha-{_nombre_seguro(ficha.referencia)}.pdf"
                zf.writestr(f"{carpeta}/{nombre}", generar_ficha(ficha, url_aviso))
                archivos.append(nombre)
            if pdf_recibo := recibos_pdf.get(pago.pk):
                folio_r = _nombre_seguro(pago.recibo.folio)
                nombre = f"recibo-{folio_r}.pdf"
                zf.writestr(f"{carpeta}/{nombre}", bytes(pdf_recibo))
                archivos.append(nombre)
            for idx, img in enumerate(fotos_por_ficha.get(ficha.pk, []), start=1):
                nombre = f"ticket-{idx}.jpg"
                zf.writestr(f"{carpeta}/{nombre}", img)
                archivos.append(nombre)
            filas_ingresos.append(
                [
                    str(pago.fecha),
                    ficha.referencia,
                    ficha.pagador.matricula,
                    ficha.pagador.nombre,
                    ficha.concepto,
                    f"{pago.monto:.2f}",
                    pago.clave,
                    "Sí" if hasattr(pago, "deposito") else "No",
                    pago.recibo.folio if hasattr(pago, "recibo") else "",
                    ", ".join(archivos),
                ]
            )
        _hoja(
            libro,
            "Ingresos",
            [
                "Fecha",
                "Ficha",
                "Matrícula",
                "Pagador",
                "Concepto",
                "Monto",
                "Folio o clave",
                "Conciliado",
                "Recibo oficial",
                "Archivos",
            ],
            filas_ingresos,
        )

        if incluir_compras:
            ordenes_vistas: set[int] = set()
            facturas_vistas: set[int] = set()
            complementos_vistos: set[int] = set()
            orden_ids = {e.orden_id for e in egresos}
            ordenes_map = {
                o.pk: o
                for o in Orden.objects.filter(pk__in=orden_ids)
                .select_related("proveedor", "autorizada_por")
                .prefetch_related("renglones")
            }
            facturas_bytes = {
                f.pk: f
                for f in Factura.objects.filter(
                    pk__in=[e.factura_id for e in egresos if e.factura_id]
                ).only("id", "archivo", "xml", "vigencia")
            }
            egresos_bytes = dict(
                Egreso.objects.filter(pk__in=[e.pk for e in egresos]).values_list(
                    "pk", "archivo"
                )
            )
            complementos_bytes = {
                c.pk: c
                for c in Complemento.objects.filter(
                    pk__in=[e.complemento_id for e in egresos if e.complemento_id]
                ).only("id", "archivo", "xml")
            }

            filas_egresos = []
            for egreso in egresos:
                orden = egreso.orden
                carpeta = f"egresos/{_nombre_seguro(orden.folio)}"
                archivos = []
                if orden.pk not in ordenes_vistas:
                    ordenes_vistas.add(orden.pk)
                    orden_full = ordenes_map[orden.pk]
                    if orden_full.autorizada_por and orden_full.autorizada:
                        nombre = f"orden-{_nombre_seguro(orden.folio)}.pdf"
                        zf.writestr(f"{carpeta}/{nombre}", generar_orden(orden_full))
                        archivos.append(nombre)
                if egreso.factura_id and egreso.factura_id not in facturas_vistas:
                    facturas_vistas.add(egreso.factura_id)
                    fb = facturas_bytes[egreso.factura_id]
                    if fb.archivo:
                        raw = bytes(fb.archivo)
                        nombre = f"factura-{fb.pk}.{_extension(raw)}"
                        zf.writestr(f"{carpeta}/{nombre}", raw)
                        archivos.append(nombre)
                    if fb.xml:
                        nombre = f"factura-{fb.pk}.xml"
                        zf.writestr(f"{carpeta}/{nombre}", bytes(fb.xml))
                        archivos.append(nombre)
                    if fb.vigencia:
                        raw = bytes(fb.vigencia)
                        nombre = f"vigencia-{fb.pk}.{_extension(raw)}"
                        zf.writestr(f"{carpeta}/{nombre}", raw)
                        archivos.append(nombre)
                if raw_pago := egresos_bytes.get(egreso.pk):
                    raw = bytes(raw_pago)
                    nombre = f"pago-{egreso.pk}.{_extension(raw)}"
                    zf.writestr(f"{carpeta}/{nombre}", raw)
                    archivos.append(nombre)
                if (
                    egreso.complemento_id
                    and egreso.complemento_id not in complementos_vistos
                ):
                    complementos_vistos.add(egreso.complemento_id)
                    cb = complementos_bytes[egreso.complemento_id]
                    if cb.archivo:
                        raw = bytes(cb.archivo)
                        nombre = f"complemento-{cb.pk}.{_extension(raw)}"
                        zf.writestr(f"{carpeta}/{nombre}", raw)
                        archivos.append(nombre)
                    if cb.xml:
                        nombre = f"complemento-{cb.pk}.xml"
                        zf.writestr(f"{carpeta}/{nombre}", bytes(cb.xml))
                        archivos.append(nombre)
                verificada = (
                    "Sí" if (egreso.factura and egreso.factura.verificada) else "No"
                )
                filas_egresos.append(
                    [
                        str(egreso.fecha),
                        orden.folio,
                        orden.proveedor.nombre,
                        orden.proveedor.rfc,
                        egreso.factura.folio_fiscal if egreso.factura else "",
                        verificada,
                        f"{egreso.monto:.2f}",
                        egreso.clave,
                        "Sí" if egreso.salida_id else "No",
                        egreso.complemento.folio_fiscal if egreso.complemento else "",
                        ", ".join(archivos),
                    ]
                )
            _hoja(
                libro,
                "Egresos",
                [
                    "Fecha",
                    "Orden",
                    "Proveedor",
                    "RFC",
                    "UUID factura",
                    "Vigencia SAT",
                    "Monto",
                    "Rastreo",
                    "Conciliado",
                    "Complemento",
                    "Archivos",
                ],
                filas_egresos,
            )

        sin_ficha = Deposito.objects.filter(
            pago=None, fecha__range=(desde, hasta)
        ).select_related("devolucion")
        _hoja(
            libro,
            "Depósitos sin ficha",
            ["Fecha", "Monto", "Como lo escribió el banco", "Qué fue", "Se devolvió"],
            [
                [
                    str(d.fecha),
                    f"{d.monto:.2f}",
                    d.descripcion,
                    d.concepto
                    or ": ".join(filter(None, [d.get_apartado_display(), d.nota]))
                    or "Por conciliar",
                    str(d.devolucion.fecha) if hasattr(d, "devolucion") else "",
                ]
                for d in sin_ficha
            ],
        )

        filas_pendientes = [
            [
                clave,
                datos.get("pagos", 0),
                datos.get("total", ""),
                str(datos.get("desde") or ""),
            ]
            for clave, datos in pendientes.items()
        ]
        _hoja(
            libro,
            "Lo que no cuadra",
            ["Rubro", "Cantidad", "Total", "Desde"],
            filas_pendientes,
        )

        excel_bytes = io.BytesIO()
        libro.save(excel_bytes)
        zf.writestr("indice.xlsx", excel_bytes.getvalue())
    return buffer.getvalue()
