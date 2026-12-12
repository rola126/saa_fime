from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import firma
from .forms import EmitirForm, PagoForm, guardar_alumno
from .models import Documento
from .pdf import generar_pdf


@login_required
def lista(request):
    qs = Documento.objects.select_related("alumno", "tipo", "emitido_por")
    q = request.GET.get("q", "").strip()
    pago = request.GET.get("pago", "")
    if q:
        qs = qs.filter(Q(alumno__nombre__icontains=q) | Q(alumno__matricula__icontains=q)
                       | Q(folio__icontains=q))
    if pago:
        qs = qs.filter(estado_pago=pago)
    # Las secretarias solo ven lo que ellas emitieron; el administrador ve todo.
    if not request.user.is_staff:
        qs = qs.filter(emitido_por=request.user)
    total = qs.filter(estado_pago="pagado", cancelado=False).aggregate(t=Sum("monto"))["t"] or 0
    return render(request, "constancias/lista.html", {
        "docs": qs[:300], "q": q, "pago": pago, "total": total,
        "opciones_pago": Documento.Pago.choices})


@login_required
def emitir(request):
    form = EmitirForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        c = form.cleaned_data
        alumno = guardar_alumno(c)
        doc = Documento(
            folio=Documento.siguiente_folio(), tipo=c["tipo"], alumno=alumno,
            periodo=c["periodo"], emitido_por=request.user,
            estado_pago=c["estado_pago"], monto=c["monto"] or 0,
            recibo=c["recibo"], observaciones=c["observaciones"],
            datos={"nombre": alumno.nombre, "matricula": alumno.matricula,
                   "carrera": alumno.carrera, "semestre": alumno.semestre,
                   "promedio": str(alumno.promedio or "")})
        firma.firmar(doc)
        doc.save()
        messages.success(request, f"Documento {doc.folio} generado.")
        return redirect("detalle", folio=doc.folio)
    return render(request, "constancias/emitir.html", {"form": form})


def _doc_permitido(request, folio):
    doc = get_object_or_404(Documento, folio=folio)
    if not request.user.is_staff and doc.emitido_por != request.user:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    return doc


@login_required
def detalle(request, folio):
    doc = _doc_permitido(request, folio)
    form = PagoForm(request.POST or None, instance=doc)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Datos de pago actualizados.")
        return redirect("detalle", folio=folio)
    return render(request, "constancias/detalle.html", {"doc": doc, "form": form})


@login_required
def descargar(request, folio):
    doc = _doc_permitido(request, folio)
    if doc.cancelado:
        messages.error(request, "El documento está cancelado.")
        return redirect("detalle", folio=folio)
    resp = HttpResponse(generar_pdf(doc), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="{doc.folio}.pdf"'
    return resp


@login_required
@require_POST
def cancelar(request, folio):
    if not request.user.is_staff:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    doc = get_object_or_404(Documento, folio=folio)
    doc.cancelado = True
    doc.motivo_cancelacion = request.POST.get("motivo", "")[:200]
    doc.sincronizado = None  # reenviar el cambio de estado a la web
    doc.save()
    messages.warning(request, f"{doc.folio} cancelado.")
    return redirect("detalle", folio=folio)


def verificar(request, folio):
    """Página pública: solo muestra validez, sin datos sensibles."""
    doc = Documento.objects.filter(folio=folio).select_related("tipo", "alumno").first()
    ctx = {"folio": folio, "doc": doc}
    if doc:
        ctx["valido"] = firma.verificar(doc) and not doc.cancelado
        n = doc.datos.get("nombre", "")
        ctx["nombre_parcial"] = " ".join(p[0] + "*" * (len(p) - 1) for p in n.split())
    return render(request, "constancias/verificar.html", ctx)
