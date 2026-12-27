from base64 import b64encode
from datetime import timedelta
from io import BytesIO, StringIO
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import Evento
from compras.hoja import generar_orden
from compras.models import Complemento, Egreso, Factura, Orden, Requisicion
from constancias.models import Permisos
from pagos.models import Concepto, Tercero

RUTA = "/api/compras/ordenes/"
REQUISICIONES = "/api/compras/requisiciones/"
PROVEEDORES = "/api/compras/proveedores/"
PRODUCTOS = "/api/compras/productos/"
PDF = b"%PDF-1.4 de mentira"


def un_xml(folio="A-1", total="730.80", fecha=None, uuid=None, **atributos) -> bytes:
    """Una factura inventada, ya timbrada."""
    rfc = atributos.pop("rfc", "AAA010101AAA")
    datos = {
        "Folio": folio,
        "Total": total,
        "Fecha": f"{fecha or timezone.localdate()}T10:00:00",
        "TipoDeComprobante": "I",
        "Moneda": "MXN",
        **atributos,
    }
    escritos = " ".join(f'{campo}="{valor}"' for campo, valor in datos.items())
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" Version="4.0" {escritos}
  Sello="LARGO+Final8/==">
  <cfdi:Emisor Rfc="{rfc}" Nombre="ACEROS INVENTADOS"/>
  <cfdi:Receptor Rfc="XAXX010101000"/>
  <cfdi:Complemento>
    <tfd:TimbreFiscalDigital xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital"
      UUID="{uuid or uuid4()}"/>
  </cfdi:Complemento>
</cfdi:Comprobante>""".encode()


def un_complemento(*pagados, uuid=None, timbre="TimbreFiscalDigital") -> bytes:
    """Un complemento de pago inventado: (folio fiscal, monto, día) de cada uno."""
    pagos = "".join(
        f"""<pago20:Pago FechaPago="{dia}T12:00:00" MonedaP="MXN" Monto="{monto}">
          <pago20:DoctoRelacionado IdDocumento="{fiscal}" ImpPagado="{monto}"/>
        </pago20:Pago>"""
        for fiscal, monto, dia in pagados
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" Version="4.0" Total="0"
  TipoDeComprobante="P" Moneda="XXX" Fecha="2026-12-26T10:00:00">
  <cfdi:Emisor Rfc="AAA010101AAA" Nombre="ACEROS INVENTADOS"/>
  <cfdi:Complemento>
    <pago20:Pagos xmlns:pago20="http://www.sat.gob.mx/Pagos20">{pagos}</pago20:Pagos>
    <tfd:{timbre} xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital"
      UUID="{uuid or uuid4()}"/>
  </cfdi:Complemento>
</cfdi:Comprobante>""".encode()


def una_foto() -> bytes:
    """En PNG; se guarda en JPEG."""
    foto = BytesIO()
    Image.new("RGB", (300, 300), "white").save(foto, "PNG")
    return foto.getvalue()


CEMENTO = {"nombre": "Cemento gris", "unidad": "bulto", "cantidad": "3", "costo": "210"}


class BaseDeCompras(TestCase):
    """Personas, y lo que se hace con una orden."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.pide = User.objects.create_user("pide", password="x")
        cls.jefa = User.objects.create_user("jefa", password="x", first_name="Eva Ruiz")
        cls.nadie = User.objects.create_user("nadie", password="x")
        cls.area = User.objects.create_user("area", password="x")
        cls.otra = User.objects.create_user("otra", password="x")
        for solo_pide in (cls.area, cls.otra):
            Permisos.objects.create(usuario=solo_pide, usa_compras=True)
        Permisos.objects.create(usuario=cls.pide, usa_compras=True, maneja_compras=True)
        Permisos.objects.create(
            usuario=cls.jefa, usa_compras=True, autoriza_compras=True
        )
        Permisos.objects.create(usuario=cls.nadie, autoriza_compras=True)

    def setUp(self):
        self.modulo(True)

    def modulo(self, activo):
        r = self.cliente(self.admin).patch(
            "/api/gestion/modulos/compras/", {"activo": activo}, format="json"
        )
        self.assertEqual(r.status_code, 200)

    def cliente(self, usuario):
        """Con sesión de verdad: ``force_authenticate`` se salta el candado."""
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def mandar(self, ruta, cuerpo, usuario=None, metodo="post"):
        cliente = self.cliente(usuario or self.pide)
        return getattr(cliente, metodo)(ruta, cuerpo, format="json")

    def orden(self, proveedor="Aceros del Norte", renglones=(CEMENTO,), **extra):
        datos = {"proveedor": proveedor, "renglones": renglones, "iva": 16, **extra}
        return self.mandar(RUTA, datos)

    def mover(self, orden, accion, usuario=None, **cuerpo):
        return self.mandar(f"{RUTA}{orden['id']}/{accion}/", cuerpo, usuario)

    def llego(self, orden, *cantidades, **extra):
        """Confirma cuánto llegó de cada renglón, hoy."""
        renglones = [
            {"id": r["id"], "cantidad": n}
            for r, n in zip(orden["renglones"], cantidades, strict=True)
        ]
        hoy = timezone.localdate().isoformat()
        datos = {"renglones": renglones, "fecha": hoy, **extra}
        return self.mover(orden, "recibir", **datos)

    def autorizar(self, orden, usuario=None):
        cambiada = orden["cambiada"]
        return self.mover(orden, "autorizar", usuario or self.jefa, cambiada=cambiada)

    def pedir(self, orden, **extra):
        """Se le pidió hoy al proveedor."""
        hoy = timezone.localdate().isoformat()
        return self.mover(orden, "pedir", **{"fecha": hoy, "medio": "correo", **extra})

    def subir(self, orden, accion, usuario=None, archivo=PDF, **datos):
        """Con su archivo."""
        if archivo is not None:
            datos["archivo"] = SimpleUploadedFile("papel", archivo)
        ruta = f"{RUTA}{orden['id']}/{accion}/"
        return self.cliente(usuario or self.pide).post(ruta, datos, format="multipart")

    def facturar(self, orden, usuario=None, archivo=PDF, **datos):
        """Con el XML que se le dé, o uno con esos datos."""
        xml = datos.pop("xml", None) or un_xml(**{"total": orden["total"], **datos})
        subido = SimpleUploadedFile("factura.xml", xml)
        return self.subir(orden, "facturar", usuario, archivo, xml=subido)

    def pagar(self, orden, factura, usuario=None, **datos):
        """Todo lo que falta de esa factura; o, sin ella, de la orden."""
        de = (
            {"factura": factura["id"], "monto": factura["saldo"]}
            if factura
            else {"monto": orden["total"], "motivo": "Pide anticipo"}
        )
        datos = {
            "fecha": timezone.localdate().isoformat(),
            "medio": "transferencia",
            "clave": "RASTREO-1",
            **de,
            **datos,
        }
        return self.subir(orden, "pagar", usuario, **datos)

    def autorizada(self, **extra):
        return self.autorizar(self.orden(**extra).data).data

    def recibida(self):
        """Ya llegó completa: son $730.80 con IVA."""
        orden = self.autorizada()
        self.pedir(orden)
        return self.llego(orden, 3).data

    def buscar(self, **params):
        r = self.cliente(self.pide).get(RUTA, params)
        return [o["folio"] for o in r.data["results"]]


class ComprasTest(BaseDeCompras):
    def test_se_pide_se_autoriza_y_se_recibe(self):
        tornillo = {"nombre": "Tornillo", "cantidad": "2.5", "costo": "0.33"}
        r = self.orden("  Aceros  del Norte ", [CEMENTO, tornillo], notas="Urge")
        self.assertEqual(r.status_code, 201, r.data)
        orden = r.data
        self.assertEqual(orden["folio"], f"OC-{orden['id']:04d}")
        # 630 + 0.825, que se redondea hacia arriba, y su IVA
        self.assertEqual(
            [orden[c] for c in ("subtotal", "monto_iva", "total", "situacion")],
            ["630.83", "100.93", "731.76", "por_autorizar"],
        )
        self.assertEqual(orden["renglones"][1]["importe"], "0.83")
        self.assertEqual(self.llego(orden, 3, "2.5").status_code, 400)
        self.assertEqual(self.autorizar(orden, self.pide).status_code, 403)
        r = self.autorizar(orden)
        self.assertEqual(
            (r.status_code, r.data["situacion"], r.data["autorizada_por"]),
            (200, "autorizada", "jefa"),
        )
        # Primero se le pide al proveedor; después llega.
        self.assertEqual(self.llego(orden, 3, "2.5").status_code, 400)
        hoy = timezone.localdate()
        otro_dia = (hoy + timedelta(days=1), hoy - timedelta(days=1))
        for mal in ({"medio": "paloma"}, *({"fecha": d.isoformat()} for d in otro_dia)):
            r = self.pedir(orden, **mal)
            self.assertEqual((r.status_code, list(r.data)), (400, list(mal)))
        self.assertEqual(self.pedir(orden).data["situacion"], "pedida")
        # El número que le pone el proveedor suele llegar después.
        r = self.pedir(orden, pedido_proveedor="P-4471")
        self.assertEqual(
            (r.data["pedido_proveedor"], r.data["pedida_por"]), ("P-4471", "pide")
        )
        self.assertEqual(self.buscar(q="4471"), [orden["folio"]])
        for mal in otro_dia:
            r = self.llego(orden, 3, "2.5", fecha=mal.isoformat())
            self.assertEqual((r.status_code, list(r.data)), (400, ["fecha"]))
        r = self.llego(orden, 3, "2.5", remision="R-88")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "recibida"))
        self.assertEqual(r.data["recepciones"][0]["recibio"], "pide")
        # Lo recibido ya no se mueve.
        r = self.mover(orden, "cancelar", self.jefa, motivo="Tarde")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(
            list(
                Evento.objects.filter(objeto=orden["folio"]).values_list(
                    "accion", flat=True
                )
            )[::-1],
            [
                "Hizo una orden de compra",
                "Autorizó una orden de compra",
                "Anotó que se pidió una compra al proveedor",
                "Anotó que se pidió una compra al proveedor",
                "Confirmó que llegó una compra",
            ],
        )

    def test_el_proveedor_y_los_productos_se_registran_una_sola_vez(self):
        Tercero.objects.create(nombre="ACEROS DEL NORTE")  # ya era cliente
        self.orden()
        self.orden(renglones=[{**CEMENTO, "nombre": "CEMENTO  gris"}])
        proveedor, producto = Tercero.objects.get(), Concepto.objects.get()
        self.assertTrue(proveedor.es_proveedor)
        self.assertEqual(
            (producto.unidad, producto.se_compra, producto.activo, producto.clave),
            ("bulto", True, False, None),
        )
        # Lo que el administrador apagó, o solo se vende, no se compra.
        Concepto.objects.update(se_compra=False)
        r = self.orden("Otro")
        self.assertEqual((r.status_code, list(r.data)), (400, ["renglones"]))
        self.assertEqual((Orden.objects.count(), Tercero.objects.count()), (2, 1))

    def test_se_cambia_solo_antes_de_autorizarla(self):
        orden = self.orden().data
        ruta = f"{RUTA}{orden['id']}/"
        datos = {
            "proveedor": "Ferretera",
            "renglones": [{**CEMENTO, "cantidad": "5"}],
            "iva": 0,
        }
        r = self.mandar(ruta, datos, metodo="patch")
        self.assertEqual((r.status_code, r.data["total"]), (200, "1050.00"), r.data)
        self.assertEqual(len(r.data["renglones"]), 1)
        # Quien autoriza veía la de antes: no autoriza algo que no vio.
        vieja = self.autorizar(orden)
        self.assertEqual(vieja.status_code, 400)
        self.assertIn("cambió", vieja.data["detail"])
        self.assertEqual(self.autorizar(r.data).status_code, 200)
        self.assertEqual(self.mandar(ruta, datos, metodo="patch").status_code, 400)
        # Y si cambia el catálogo, dice lo que se autorizó.
        Concepto.objects.update(nombre="Otro nombre")
        r = self.cliente(self.pide).get(ruta)
        self.assertEqual(r.data["renglones"][0]["nombre"], "Cemento gris")

    def test_se_cancela_con_motivo_y_lo_autorizado_solo_quien_autoriza(self):
        primera, segunda = self.orden().data, self.orden().data
        self.assertEqual(self.mover(primera, "cancelar", motivo=" ").status_code, 400)
        r = self.mover(primera, "cancelar", motivo="Ya no hace falta")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "cancelada"))
        self.assertEqual(self.autorizar(r.data).status_code, 400)
        self.autorizar(segunda)
        self.assertEqual(self.mover(segunda, "cancelar", motivo="x").status_code, 403)
        r = self.mover(segunda, "cancelar", self.jefa, motivo="Subió de precio")
        self.assertEqual(
            (r.data["situacion"], r.data["motivo"], r.data["cancelada_por"]),
            ("cancelada", "Subió de precio", "jefa"),
        )

    def test_lo_que_no_se_puede_pedir(self):
        for campo, mal in (
            ("renglones", {"renglones": []}),
            ("renglones", {"renglones": [{**CEMENTO, "cantidad": "0"}]}),
            ("renglones", {"renglones": [{**CEMENTO, "costo": "-1"}]}),
            ("renglones", {"renglones": [{**CEMENTO, "nombre": " "}]}),
            ("renglones", {"renglones": [CEMENTO] * 41}),
            ("proveedor", {"proveedor": "鋼"}),
            ("iva", {"iva": 15}),
        ):
            with self.subTest(mal=str(mal)[:60]):
                r = self.orden(**mal)
                self.assertEqual((r.status_code, list(r.data)), (400, [campo]))
        self.assertEqual(Orden.objects.count(), 0)

    def test_se_confirma_por_partes_lo_que_va_llegando(self):
        orden = self.orden(renglones=[CEMENTO, {**CEMENTO, "nombre": "Varilla"}]).data
        self.autorizar(orden)
        self.assertEqual(self.buscar(estado="por_pedir"), [orden["folio"]])
        self.assertEqual(self.buscar(estado="por_recibir"), [])
        self.pedir(orden)
        ajeno = [{"id": 0, "cantidad": 1}]
        for campo, mal in (
            ("renglones", self.llego(orden, 0, 0)),
            ("renglones", self.llego(orden, "3.01", 0)),
            ("renglones", self.llego(orden, -1, 0)),
            ("renglones", self.llego(orden, 0, 0, renglones=ajeno)),
            ("renglones", self.llego(orden, 0, 0, cerrar=True, notas="Nada")),
        ):
            self.assertEqual((mal.status_code, list(mal.data)), (400, [campo]))
        r = self.llego(orden, 2, 0, remision="R-1", notas="Un bulto roto")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "parcial"))
        self.assertEqual([x["recibido"] for x in r.data["renglones"]], ["2.00", "0.00"])
        self.assertEqual(self.buscar(estado="por_recibir"), [orden["folio"]])
        # Ya llegó algo: no se cancela, y solo falta uno.
        r = self.mover(orden, "cancelar", self.jefa, motivo="x")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.llego(orden, 2, 3).status_code, 400)
        r = self.llego(orden, 1, 3)
        self.assertEqual(
            (r.data["situacion"], len(r.data["recepciones"])), ("recibida", 2)
        )
        self.assertEqual(self.llego(orden, 1, 0).status_code, 400)
        # Se anotó mal: lo corrige quien autoriza.
        self.assertEqual(self.mover(orden, "deshacer").status_code, 403)
        r = self.mover(orden, "deshacer", self.jefa)
        self.assertEqual((r.data["situacion"], r.data["recibida"]), ("parcial", None))
        # Lo que falta ya no va a llegar.
        r = self.llego(orden, 0, 0, cerrar=True)
        self.assertEqual((r.status_code, list(r.data)), (400, ["notas"]))
        r = self.llego(orden, 0, 0, cerrar=True, notas="Ya no lo fabrican")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "recibida"))
        self.assertEqual(r.data["renglones"][0]["recibido"], "2.00")

    def test_numeros_de_parte_nuestros_y_del_proveedor(self):
        con_numero = {**CEMENTO, "numero": "CEM-01", "numero_proveedor": "AC 9"}
        r = self.orden(renglones=[con_numero])
        self.assertEqual(r.status_code, 201, r.data)
        proveedor = r.data["proveedor"]["id"]
        # El nuestro queda en el catálogo; el de ellos, con ese proveedor.
        otro = {**CEMENTO, "numero": "OTRO", "numero_proveedor": "X-1", "costo": "200"}
        r = self.orden("Ferretera", [otro])
        self.assertEqual(r.data["renglones"][0]["numero"], "CEM-01")
        producto = Concepto.objects.get().pk
        for ruta, esperado in (
            (f"{PROVEEDORES}{proveedor}/productos/", [("AC 9", "210.00")]),
            (
                f"{PRODUCTOS}{producto}/proveedores/",
                [("AC 9", "210.00"), ("X-1", "200.00")],
            ),
        ):
            r = self.cliente(self.admin).get(ruta)
            visto = [(c["numero_proveedor"], c["costo"]) for c in r.data]
            self.assertEqual((r.status_code, visto), (200, esperado))
        # Dos cosas no llevan el mismo número nuestro.
        varilla = {**CEMENTO, "nombre": "Varilla", "numero": "cem-01"}
        r = self.orden(renglones=[varilla])
        self.assertEqual((r.status_code, list(r.data)), (400, ["renglones"]))
        self.orden(renglones=[{**varilla, "numero": ""}])
        ruta = f"{PRODUCTOS}{Concepto.objects.get(nombre='Varilla').pk}/"
        r = self.mandar(ruta, {"numero": "Cem-01"}, self.admin, "patch")
        self.assertEqual((r.status_code, list(r.data)), (400, ["numero"]))
        r = self.mandar(ruta, {"numero": "VAR-3"}, self.admin, "patch")
        self.assertEqual(r.status_code, 200)

    def test_se_busca_por_folio_proveedor_producto_o_numero_de_parte(self):
        primera = self.orden().data
        hojas = {**CEMENTO, "nombre": "Hojas", "numero": "PAP-7"}
        hojas["numero_proveedor"] = "HX9"
        otra = self.orden("Papelería Ñandú", [hojas]).data
        self.autorizar(otra)
        for q in (
            "nandu",
            "hojas",
            "pap-7",
            "hx9",
            otra["folio"].lower(),
            str(otra["id"]),
        ):
            with self.subTest(q):
                self.assertEqual(self.buscar(q=q), [otra["folio"]])
        self.assertEqual(self.buscar(q="9" * 40), [])
        self.assertEqual(self.buscar(estado="por_autorizar"), [primera["folio"]])
        self.assertEqual(self.buscar(estado="por_pedir"), [otra["folio"]])
        self.assertEqual(len(self.buscar()), 2)

    def test_la_hoja_es_solo_de_lo_autorizado(self):
        Tercero.objects.create(
            nombre="Aceros <del> Norte & Cía", rfc="ANO010101AB1", telefono="866 000"
        )
        largos = [{**CEMENTO, "nombre": "Tubo & <codo> " * 8, "numero": "<A&1>"}] * 40
        orden = self.orden("Aceros <del> Norte & Cía", largos, notas="Entregar <hoy>")
        self.assertEqual(orden.status_code, 201, orden.data)
        ruta = f"{RUTA}{orden.data['id']}/pdf/"
        self.assertEqual(self.cliente(self.pide).get(ruta).status_code, 409)
        self.autorizar(orden.data)
        r = self.cliente(self.pide).get(ruta)
        self.assertEqual((r.status_code, r.content[:5]), (200, b"%PDF-"))
        sin_datos = self.orden(iva=0).data
        self.autorizar(sin_datos)
        hoja = generar_orden(Orden.objects.get(pk=sin_datos["id"]))
        self.assertEqual(hoja.count(b"/Type /Page\n"), 1)

    def test_los_datos_del_proveedor(self):
        r = self.mandar(
            PROVEEDORES,
            {"nombre": "Aceros", "rfc": " ace010101ab1", "correo": "a@b.mx"},
        )
        self.assertEqual((r.status_code, r.data["rfc"]), (201, "ACE010101AB1"), r.data)
        ruta = f"{PROVEEDORES}{r.data['id']}/"
        for mal in ({"rfc": "123"}, {"correo": "x"}, {"nombre": ""}):
            r = self.mandar(ruta, mal, metodo="patch")
            self.assertEqual((r.status_code, list(r.data)), (400, list(mal)))
        self.assertEqual(
            self.mandar(PROVEEDORES, {"nombre": "ACEROS"}).status_code, 400
        )
        cliente = Tercero.objects.create(nombre="Solo cliente")
        self.assertEqual(
            self.mandar(ruta, {"nombre": "solo CLIENTE"}, metodo="patch").status_code,
            400,
        )
        lista = self.cliente(self.pide).get(PROVEEDORES).data["results"]
        self.assertEqual([p["nombre"] for p in lista], ["Aceros"])
        # Un cliente que ahora también vende es el mismo.
        r = self.mandar(PROVEEDORES, {"nombre": "Solo cliente", "telefono": "866"})
        self.assertEqual((r.status_code, r.data["id"]), (201, cliente.pk))

    def test_la_hoja_autorizada_no_cambia_de_proveedor(self):
        orden = self.orden().data
        ruta = f"{PROVEEDORES}{orden['proveedor']['id']}/"
        r = self.mandar(ruta, {"telefono": "866 000"}, metodo="patch")
        self.assertEqual(r.status_code, 200)
        self.autorizar(orden)
        otro = {"nombre": "Otro proveedor"}
        self.assertEqual(self.mandar(ruta, otro, metodo="patch").status_code, 403)
        self.assertEqual(Tercero.objects.get().nombre, "Aceros del Norte")
        self.assertEqual(self.mandar(ruta, otro, self.jefa, "patch").status_code, 200)

    def test_el_catalogo_es_uno_y_en_pagos_sale_solo_lo_que_se_cobra(self):
        self.orden()
        admin = self.cliente(self.admin)
        cemento = Concepto.objects.get()
        curso = {"nombre": "Curso", "clave": 8, "precio": "500", "se_compra": True}
        self.assertEqual(self.mandar(PRODUCTOS, curso).status_code, 403)
        r = self.mandar(PRODUCTOS, curso, self.admin)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(
            [c["nombre"] for c in self.cliente(self.pide).get(PRODUCTOS).data],
            ["Cemento gris", "Curso"],
        )
        admin.patch("/api/gestion/modulos/pagos/", {"activo": True}, format="json")
        self.assertEqual(
            [c["nombre"] for c in admin.get("/api/pagos/conceptos/").data], ["Curso"]
        )
        # Para cobrarlo le faltan su clave y su precio.
        ruta = f"{PRODUCTOS}{cemento.pk}/"
        r = self.mandar(ruta, {"activo": True}, self.admin, "patch")
        self.assertEqual((r.status_code, sorted(r.data)), (400, ["clave", "precio"]))
        datos = {"activo": True, "clave": 9, "precio": "250"}
        r = self.mandar(ruta, datos, self.admin, "patch")
        self.assertEqual((r.status_code, r.data["clave"]), (200, 9))
        r = self.mandar(ruta, {"clave": None}, self.admin, "patch")
        self.assertEqual((r.status_code, list(r.data)), (400, ["clave"]))

    def requerir(self, *renglones, usuario=None, motivo="Prácticas de soldadura"):
        """El área pide lo que necesita."""
        renglones = renglones or (
            {"nombre": "Guantes", "cantidad": "4", "unidad": "par"},
            {"nombre": "Careta", "cantidad": "1"},
        )
        cuerpo = {"motivo": motivo, "renglones": renglones}
        return self.mandar(REQUISICIONES, cuerpo, usuario or self.area)

    def comprar(self, *pedidos, usuario=None, **extra):
        """La orden con lo que se pidió, ya con su costo."""
        renglones = [
            {**{c: p[c] for c in ("nombre", "cantidad")}, "costo": "10"}
            | {"requerido": p["id"]}
            for p in pedidos
        ]
        datos = {"proveedor": "Aceros", "renglones": renglones, "iva": 0, **extra}
        return self.mandar(RUTA, datos, usuario)

    def ver(self, requisicion, usuario=None):
        """En qué va la solicitud, y que la lista la encuentre donde dice."""
        r = self.cliente(usuario or self.area).get(
            f"{REQUISICIONES}{requisicion['id']}/"
        )
        self.assertEqual(r.status_code, 200, r.data)
        situacion = r.data["situacion"]
        for estado in ("por_atender", "en_compra", "terminada"):
            lista = self.cliente(self.area).get(REQUISICIONES, {"estado": estado})
            esta = requisicion["id"] in [q["id"] for q in lista.data["results"]]
            suyo = "terminada" if situacion == "descartada" else situacion
            self.assertEqual(esta, estado == suyo, (estado, situacion))
        return situacion, [x["situacion"] for x in r.data["renglones"]]

    def confirmar(self, requisicion, orden, *llego, usuario=None, **extra):
        """Quien lo pidió dice cuánto le llegó hoy."""
        renglones = [{"id": i, "cantidad": n} for i, n in llego]
        hoy = timezone.localdate().isoformat()
        cuerpo = {"orden": orden["id"], "renglones": renglones, "fecha": hoy, **extra}
        ruta = f"{REQUISICIONES}{requisicion['id']}/recibir/"
        return self.mandar(ruta, cuerpo, usuario or self.area)

    def test_lo_que_pide_un_area_llega_hasta_que_lo_confirma(self):
        r = self.requerir()
        self.assertEqual(r.status_code, 201, r.data)
        pedida = r.data
        self.assertEqual(pedida["folio"], f"SC-{pedida['id']:04d}")
        self.assertEqual(
            (pedida["creada_por"], self.ver(pedida)[0]), ("area", "por_atender")
        )
        guantes, careta = pedida["renglones"]
        # Cada cosa puede ir con un proveedor distinto, pero una sola vez.
        orden = self.comprar(guantes).data
        self.assertEqual(
            {
                c: orden["renglones"][0]["pedido"][c]
                for c in ("folio", "pidio", "motivo")
            },
            {
                "folio": pedida["folio"],
                "pidio": "area",
                "motivo": "Prácticas de soldadura",
            },
        )
        self.assertEqual(
            self.ver(pedida), ("por_atender", ["por_autorizar", "por_atender"])
        )
        for repetido in ((guantes,), (careta, careta)):
            r = self.comprar(*repetido)
            self.assertEqual((r.status_code, list(r.data)), (400, ["renglones"]))
        otra = self.comprar(careta).data
        self.assertEqual(self.ver(pedida)[0], "en_compra")
        # Si se cancela, vuelve a faltar.
        self.mover(otra, "cancelar", motivo="Muy caro")
        self.assertEqual(self.ver(pedida)[1], ["por_autorizar", "por_atender"])
        otra = self.comprar(careta).data
        for o in (orden, otra):
            self.autorizar(o)
            self.pedir(o)
        # Quien compra no confirma lo que pidió otro.
        r = self.llego(orden, 4)
        self.assertEqual(r.status_code, 403)
        self.assertIn("area", r.data["detail"])
        suyo = orden["renglones"][0]["id"]
        self.assertEqual(
            self.confirmar(pedida, orden, (suyo, 1), usuario=self.otra).status_code, 404
        )
        r = self.confirmar(pedida, orden, (suyo, 3))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["renglones"][0]["comprado"]["recibido"], "3.00")
        self.assertNotIn("costo", str(r.data))
        self.assertEqual(self.ver(pedida), ("en_compra", ["parcial", "pedida"]))
        self.assertEqual(self.confirmar(pedida, orden, (suyo, 1)).status_code, 200)
        # Si esa persona no está, lo confirma quien autoriza.
        r = self.mandar(
            f"{RUTA}{otra['id']}/recibir/",
            {
                "renglones": [{"id": otra["renglones"][0]["id"], "cantidad": 1}],
                "fecha": timezone.localdate().isoformat(),
            },
            self.jefa,
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.ver(pedida), ("terminada", ["recibida", "recibida"]))
        self.assertTrue(
            Evento.objects.filter(accion="Pidió una compra", objeto=pedida["folio"])
        )

    def test_las_fotos_son_la_evidencia_de_que_el_servicio_se_hizo(self):
        pedida = self.requerir().data
        orden = self.comprar(pedida["renglones"][0]).data
        self.autorizar(orden)
        self.pedir(orden)
        suyo = orden["renglones"][0]["id"]
        foto = "data:image/png;base64," + b64encode(una_foto()).decode()
        for malas in (["no es una foto"], [foto] * 6):
            r = self.confirmar(pedida, orden, (suyo, 1), fotos=malas)
            self.assertEqual((r.status_code, list(r.data)), (400, ["fotos"]))
        # Como salen de un celular: cinco juntas pasan de los 2.5 MB de Django.
        grande = BytesIO()
        Image.effect_noise((1000, 1000), 90).save(grande, "JPEG", quality=95)
        pesada = b64encode(grande.getvalue()).decode()
        self.assertGreater(len(pesada) * 5, 2.5 * 1024 * 1024)
        for extra in ({"fotos": [pesada] * 5}, {}):  # no siempre lleva
            r = self.confirmar(pedida, orden, (suyo, 1), **extra)
            self.assertEqual(r.status_code, 200, r.data)
        ruta = f"{RUTA}{orden['id']}/"
        con, sin = self.cliente(self.jefa).get(ruta).data["recepciones"]
        self.assertEqual((len(con["fotos"]), sin["fotos"]), (5, []))
        # Las ve quien paga y quien autoriza, y solo con su orden.
        suya = f"{ruta}fotos/{con['fotos'][0]}/"
        r = self.cliente(self.pide).get(suya)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/jpeg"))
        self.assertTrue(r.content.startswith(b"\xff\xd8"))
        self.assertEqual(self.cliente(self.area).get(suya).status_code, 403)
        otra = suya.replace(ruta, f"{RUTA}{self.orden().data['id']}/")
        self.assertEqual(self.cliente(self.pide).get(otra).status_code, 404)

    def test_una_orden_junta_lo_de_varios_y_cada_quien_confirma_lo_suyo(self):
        guantes = {"nombre": "Guantes", "cantidad": "4"}
        una = self.requerir(guantes).data
        dos = self.requerir(
            {"nombre": "Careta", "cantidad": "2"}, usuario=self.otra
        ).data
        orden = self.comprar(una["renglones"][0], dos["renglones"][0]).data
        self.autorizar(orden)
        self.pedir(orden)
        suyo, ajeno = (r["id"] for r in orden["renglones"])
        self.assertEqual(self.confirmar(una, orden, (ajeno, 2)).status_code, 403)
        r = self.confirmar(una, orden, (suyo, 4))
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "terminada"))
        self.assertEqual(self.ver(una)[0], "terminada")
        r = self.cliente(self.otra).get(f"{REQUISICIONES}{dos['id']}/")
        self.assertEqual(r.data["renglones"][0]["situacion"], "pedida")
        # Una persona sin permiso de comprar no da por cerrada la orden de todos.
        ruta = f"{REQUISICIONES}{una['id']}/recibir/"
        cuerpo = {
            "orden": orden["id"], "renglones": [], "cerrar": True, "notas": "Ya no",
            "fecha": timezone.localdate().isoformat(),
        }  # fmt: skip
        self.assertEqual(self.mandar(ruta, cuerpo, self.area).status_code, 400)
        # Y lo que falta lo cierra quien compra.
        r = self.llego(orden, 0, 0, cerrar=True, notas="No hay")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "recibida"))

    def test_lo_que_no_se_va_a_comprar_lleva_su_motivo(self):
        pedida = self.requerir().data
        self.comprar(pedida["renglones"][0])
        ruta = f"{REQUISICIONES}{pedida['id']}/descartar/"
        r = self.mandar(ruta, {"motivo": " "}, self.area)
        self.assertEqual((r.status_code, list(r.data)), (400, ["motivo"]))
        self.assertEqual(self.mandar(ruta, {"motivo": "x"}, self.otra).status_code, 404)
        r = self.mandar(ruta, {"motivo": "Hay en bodega"})
        careta = r.data["renglones"][1]
        self.assertEqual(
            (r.status_code, careta["motivo"], careta["descarto"]),
            (200, "Hay en bodega", "pide"),
        )
        self.assertEqual(
            self.ver(pedida), ("en_compra", ["por_autorizar", "descartada"])
        )
        self.assertEqual(self.mandar(ruta, {"motivo": "x"}).status_code, 400)
        self.assertEqual(self.comprar(careta).status_code, 400)
        nada = self.requerir({"nombre": "Tinta", "cantidad": "1"}).data
        self.mandar(
            f"{REQUISICIONES}{nada['id']}/descartar/", {"motivo": "x"}, self.area
        )
        self.assertEqual(self.ver(nada), ("descartada", ["descartada"]))

    def test_nadie_autoriza_lo_que_pidio_o_armo(self):
        suya = self.mandar(
            RUTA, {"proveedor": "A", "renglones": [CEMENTO], "iva": 16}, self.jefa
        ).data
        self.assertEqual(self.autorizar(suya).status_code, 403)
        pedida = self.requerir(usuario=self.jefa).data
        orden = self.comprar(*pedida["renglones"]).data
        self.assertEqual(self.autorizar(orden).status_code, 403)
        # Tampoco lo que cambió: sería autorizar sus propios cambios.
        ajena = self.comprar(*self.requerir().data["renglones"]).data
        cambio = {"proveedor": "Otro", "renglones": [CEMENTO], "iva": 16}
        ruta = f"{RUTA}{ajena['id']}/"
        r = self.mandar(ruta, cambio, self.jefa, metodo="patch")
        self.assertEqual((r.status_code, r.data["cambiada_por"]), (200, "jefa"))
        self.assertEqual(self.autorizar(r.data).status_code, 403)
        for o in (suya, orden, r.data):
            self.assertEqual(self.autorizar(o, self.admin).status_code, 200)

    def test_quien_solo_pide_ve_lo_suyo_y_no_las_ordenes(self):
        mia, ajena = self.requerir().data, self.requerir(usuario=self.otra).data
        orden = self.comprar(mia["renglones"][0]).data
        area = self.cliente(self.area)
        vistas = [q["id"] for q in area.get(REQUISICIONES).data["results"]]
        self.assertEqual(vistas, [mia["id"]])
        self.assertEqual(area.get(f"{REQUISICIONES}{ajena['id']}/").status_code, 404)
        for ruta in (RUTA, f"{RUTA}{orden['id']}/", PROVEEDORES):
            self.assertEqual(area.get(ruta).status_code, 403)
        self.assertEqual(self.comprar(usuario=self.area).status_code, 403)
        for q in (ajena["folio"], "soldadura", "careta", "otra"):
            r = self.cliente(self.pide).get(REQUISICIONES, {"q": q})
            self.assertIn(ajena["id"], [x["id"] for x in r.data["results"]], q)
        for campo, mal in (
            ("renglones", self.mandar(REQUISICIONES, {"motivo": "x", "renglones": []})),
            ("motivo", self.requerir(motivo=" ")),
            ("renglones", self.requerir({"nombre": "Tinta", "cantidad": "0"})),
        ):
            self.assertEqual((mal.status_code, list(mal.data)), (400, [campo]))
        self.assertEqual(Requisicion.objects.count(), 2)

    def test_apagado_o_sin_permiso_no_se_entra(self):
        for ruta in (RUTA, PROVEEDORES, PRODUCTOS, REQUISICIONES):
            self.assertEqual(self.cliente(self.nadie).get(ruta).status_code, 403)
        orden = self.orden().data
        self.assertEqual(self.autorizar(orden, self.nadie).status_code, 403)
        self.modulo(False)
        self.assertEqual(self.cliente(self.admin).get(RUTA).status_code, 403)

    def test_vaciar_las_pruebas_borra_ordenes_y_proveedores_no_productos(self):
        orden = self.comprar(self.requerir().data["renglones"][0]).data
        self.autorizar(orden)
        self.pedir(orden)
        factura = self.facturar(orden).data["facturas"][0]
        self.pagar(orden, factura, motivo="Pide anticipo")
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertEqual((Orden.objects.count(), Tercero.objects.count()), (0, 0))
        self.assertFalse(Requisicion.objects.exists() or Egreso.objects.exists())
        self.assertEqual(Concepto.objects.count(), 1)

    def test_una_sola_autorizacion_vale_para_pedirla_y_pagarla(self):
        orden = self.recibida()
        folio = orden["folio"]
        self.assertEqual(orden["cuenta"], "sin_factura")
        self.assertEqual(self.buscar(estado="sin_factura"), [folio])
        self.assertEqual(self.facturar(orden, self.area).status_code, 403)
        r = self.facturar(orden, folio="f-88")
        self.assertEqual((r.status_code, r.data["cuenta"]), (200, "por_pagar"), r.data)
        self.assertNotIn("archivo", r.data["facturas"][0])
        self.assertEqual(self.buscar(estado="por_pagar", q="F-88"), [folio])
        self.assertEqual(self.buscar(estado="sin_factura"), [])
        factura = r.data["facturas"][0]
        # Quien autoriza no paga, y nadie tiene que autorizar otra vez.
        self.assertEqual(self.pagar(orden, factura, self.jefa).status_code, 403)
        r = self.pagar(orden, factura, monto="700")
        self.assertEqual(
            (r.status_code, r.data["cuenta"], r.data["facturas"][0]["saldo"]),
            (200, "por_pagar", "30.80"),
            r.data,
        )
        otra_vez = self.pagar(orden, factura, monto="30", clave="rastreo-1")
        self.assertEqual((otra_vez.status_code, list(otra_vez.data)), (400, ["clave"]))
        de_mas = self.pagar(orden, factura, monto="30.81")
        self.assertEqual((de_mas.status_code, list(de_mas.data)), (400, ["monto"]))
        # De la cuenta no sale efectivo, y todo pago lleva con qué encontrarlo.
        for campo, valor in (("medio", "efectivo"), ("clave", "")):
            r = self.pagar(orden, factura, monto="30.80", **{campo: valor})
            self.assertEqual((r.status_code, list(r.data)), (400, [campo]))
        r = self.pagar(
            orden,
            factura,
            monto="30.80",
            medio="cheque",
            clave="101",
            archivo=una_foto(),
        )
        self.assertEqual((r.data["cuenta"], r.data["pagado"]), ("pagada", "730.80"))
        self.assertEqual(self.buscar(estado="pagada"), [folio])
        self.assertEqual(self.buscar(estado="por_pagar"), [])
        # Sus papeles quedan como evidencia; los ve quien compra o autoriza.
        primero, segundo = r.data["facturas"][0]["pagos"]
        base = f"{RUTA}{orden['id']}/"
        for ruta, tipo in (
            (f"{base}facturas/{factura['id']}/", "application/pdf"),
            (f"{base}pagos/{primero['id']}/", "application/pdf"),
            (f"{base}pagos/{segundo['id']}/", "image/jpeg"),
        ):
            r = self.cliente(self.jefa).get(ruta)
            self.assertEqual((r.status_code, r["Content-Type"]), (200, tipo))
            self.assertEqual(self.cliente(self.area).get(ruta).status_code, 403)
        otra = self.autorizada()
        ajena = f"{RUTA}{otra['id']}/facturas/{factura['id']}/"
        self.assertEqual(self.cliente(self.jefa).get(ajena).status_code, 404)

    def test_la_factura_es_de_lo_autorizado_y_no_se_repite(self):
        self.assertEqual(self.facturar(self.orden().data).status_code, 400)
        orden = self.autorizada()
        trampa = b'<!DOCTYPE a [<!ENTITY b "c">]>' + un_xml().split(b"\n", 1)[1]
        for campo, mal in (
            ("xml", {"xml": b"%PDF-1.4"}),
            ("xml", {"xml": b"<factura/>"}),
            ("xml", {"xml": trampa}),
            ("xml", {"xml": un_xml().replace(b"UUID", b"Otro")}),
            ("xml", {"total": "0"}),
            ("xml", {"total": "NaN"}),
            ("xml", {"fecha": "ayer"}),
            ("xml", {"TipoDeComprobante": "E"}),
            ("xml", {"Moneda": "USD"}),
            ("archivo", {"archivo": None}),
            ("archivo", {"archivo": b"<script>no es un PDF</script>"}),
        ):
            with self.subTest(mal=mal):
                r = self.facturar(orden, **mal)
                self.assertEqual((r.status_code, list(r.data)), (400, [campo]))
        una = un_xml(total="300")
        self.assertEqual(self.facturar(orden, xml=una).status_code, 200)
        for repetida in (orden, self.autorizada()):
            r = self.facturar(repetida, xml=una)
            self.assertEqual((r.status_code, list(r.data)), (400, ["xml"]))
            self.assertIn(orden["folio"], r.data["xml"])
        # Lo que la distingue es su folio fiscal, no el que le pone el proveedor.
        self.assertEqual(self.facturar(orden, total="300").status_code, 200)

    def test_los_datos_salen_del_xml_y_se_guarda_con_el_pdf(self):
        orden = self.autorizada()
        fiscal = "5F0C2E1A-0000-4000-8000-00000000ABCD"
        xml = un_xml(Serie="B", folio="7", fecha="2026-01-05", uuid=fiscal.lower())
        r = self.facturar(orden, xml=xml)
        factura = r.data["facturas"][0]
        datos = [factura[c] for c in ("folio", "folio_fiscal", "fecha", "total")]
        self.assertEqual(datos, ["B-7", fiscal, "2026-01-05", "730.80"])
        self.assertNotIn("xml", factura)
        ruta = f"{RUTA}{orden['id']}/facturas/{factura['id']}/"
        self.assertEqual(self.cliente(self.pide).get(ruta).content, PDF)
        r = self.cliente(self.pide).get(f"{ruta}xml/")
        self.assertEqual(r.content, xml)
        self.assertTrue(r["Content-Disposition"].startswith("attachment"))
        self.assertEqual(self.cliente(self.area).get(f"{ruta}xml/").status_code, 403)
        # Sin folio del proveedor, se conoce por el fiscal.
        r = self.facturar(self.autorizada(), folio="", uuid=fiscal.replace("5F", "6F"))
        self.assertEqual(r.data["facturas"][0]["folio"], "6F0C2E1A")

    def test_cada_factura_lleva_su_comprobante_de_vigencia(self):
        uuid = "5F0C2E1A-0000-4000-8000-00000000ABCD"
        orden = self.facturar(self.recibida(), uuid=uuid).data
        factura = orden["facturas"][0]
        # Se le pregunta al SAT con los datos del XML, sin copiar nada.
        self.assertEqual(
            factura["enlace_sat"],
            "https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx"
            f"?id={uuid}&re=AAA010101AAA&rr=XAXX010101000&tt=730.80&fe=inal8%2F%3D%3D",
        )
        self.assertEqual(self.buscar(estado="sin_vigencia"), [orden["folio"]])
        ruta = f"{RUTA}{orden['id']}/facturas/{factura['id']}/vigencia/"
        self.assertEqual(self.cliente(self.jefa).get(ruta).status_code, 404)

        suya = {"factura": factura["id"]}
        for usuario, datos, estado in (
            (self.jefa, suya, 403),
            (None, {**suya, "archivo": b"<html>"}, 400),
            (None, {"factura": 0}, 400),
            (None, suya, 200),
            (None, {**suya, "archivo": PDF + b" nuevo"}, 200),  # se vuelve a pedir
        ):
            with self.subTest(datos=datos, estado=estado):
                r = self.subir(orden, "verificar", usuario, **datos)
                self.assertEqual(r.status_code, estado, r.data)
        self.assertEqual(r.data["facturas"][0]["verificada_por"], str(self.pide))
        self.assertEqual(self.buscar(estado="sin_vigencia"), [])
        self.assertEqual(self.cliente(self.jefa).get(ruta).content, PDF + b" nuevo")
        self.assertEqual(self.cliente(self.area).get(ruta).status_code, 403)
        # Una anulada ya no lo necesita, ni lo recibe.
        self.cliente(self.pide).post(
            f"{RUTA}{orden['id']}/anular_factura/",
            {"id": factura["id"], "motivo": "Salió cancelada"},
            format="json",
        )
        r = self.subir(orden, "verificar", **suya)
        self.assertEqual(r.status_code, 400)

    def complementar(self, orden, xml, usuario=None):
        subido = SimpleUploadedFile("complemento.xml", xml)
        return self.subir(orden, "complementar", usuario, xml=subido)

    def con_pagos(self, metodo, *pagos):
        """Una orden recibida, su factura con ese método y sus (clave, monto)."""
        orden = self.recibida()
        r = self.facturar(orden, MetodoPago=metodo, folio=f"F-{orden['id']}")
        factura = r.data["facturas"][0]
        for clave, monto in pagos:
            r = self.pagar(orden, factura, clave=clave, monto=monto)
            self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_solo_la_que_no_es_de_contado_espera_su_complemento(self):
        self.con_pagos("PPD")  # sin pagar todavía no se espera
        contado = self.con_pagos("PUE", ("A", "730.80"))
        diferida = self.con_pagos("PPD", ("B", "730.80"))
        self.assertEqual(contado["facturas"][0]["metodo"], "PUE")
        self.assertEqual(self.buscar(estado="sin_complemento"), [diferida["folio"]])

        fiscal, hoy = diferida["facturas"][0]["folio_fiscal"], timezone.localdate()
        xml = un_complemento((fiscal.lower(), "730.80", hoy))
        self.assertEqual(self.complementar(diferida, xml, self.jefa).status_code, 403)
        r = self.complementar(diferida, xml)
        pago = r.data["facturas"][0]["pagos"][0]
        self.assertEqual((r.status_code, bool(pago["complemento"])), (200, True))
        self.assertEqual(self.buscar(estado="sin_complemento"), [])
        self.assertEqual(self.complementar(diferida, xml).status_code, 200)  # el mismo
        ruta = f"{RUTA}{diferida['id']}/pagos/{pago['id']}/complemento/"
        self.assertEqual(self.cliente(self.jefa).get(ruta).content, PDF)
        self.assertEqual(self.cliente(self.jefa).get(f"{ruta}xml/").content, xml)
        self.assertEqual(self.cliente(self.area).get(ruta).status_code, 403)
        # Con otra orden en la dirección no se llega a él.
        ajena = ruta.replace(f"/{diferida['id']}/", f"/{contado['id']}/", 1)
        self.assertEqual(self.cliente(self.jefa).get(ajena).status_code, 404)

    def test_el_complemento_es_de_esa_factura_y_de_ese_monto(self):
        orden = self.con_pagos("PPD", ("A", "300"), ("B", "300"))
        fiscal, hoy = orden["facturas"][0]["folio_fiscal"], timezone.localdate()
        for mal in (
            b"<nada/>",
            un_xml(),
            un_complemento(),
            un_complemento((fiscal, "NaN", hoy)),
            un_complemento((fiscal, "299.99", hoy)),
            un_complemento((uuid4(), "300", hoy)),
            un_complemento((fiscal, "300", hoy), timbre="Otro"),
        ):
            with self.subTest(mal=mal[-300:]):
                r = self.complementar(orden, mal)
                self.assertEqual((r.status_code, list(r.data)), (400, ["xml"]))
        # Dos pagos iguales: cada complemento se queda con uno, aunque se repita.
        uno, otro = (un_complemento((fiscal, "300", hoy)) for _ in range(2))
        for xml, faltan in ((uno, 1), (uno, 1), (otro, 0)):
            r = self.complementar(orden, xml)
            pagos = r.data["facturas"][0]["pagos"]
            self.assertEqual([p["complemento"] for p in pagos].count(None), faltan)
        r = self.complementar(orden, un_complemento((fiscal, "300", hoy)))
        self.assertEqual(r.status_code, 400)

    def test_un_complemento_de_varias_facturas_las_liga_todas(self):
        una, otra = (self.con_pagos("PPD", ("A", "730.80")) for _ in range(2))
        fiscales = [o["facturas"][0]["folio_fiscal"] for o in (una, otra)]
        xml = un_complemento(*((f, "730.80", timezone.localdate()) for f in fiscales))
        self.assertEqual(self.complementar(una, xml).status_code, 200)
        self.assertEqual(self.buscar(estado="sin_complemento"), [])
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Complemento.objects.exists())

    def test_la_factura_es_del_proveedor_de_la_orden(self):
        orden = self.autorizada()
        self.facturar(orden, total="300", rfc="AAA010101AAA")
        # Con la primera se supo su RFC; la de otra empresa no entra.
        self.assertEqual(Tercero.objects.get().rfc, "AAA010101AAA")
        r = self.facturar(orden, total="300", rfc="BBB010101BBB")
        self.assertEqual((r.status_code, list(r.data)), (400, ["xml"]))
        self.assertIn("ACEROS INVENTADOS (BBB010101BBB)", r.data["xml"])

    def test_lo_que_pasa_de_lo_autorizado_lo_acepta_quien_autoriza(self):
        orden = self.autorizada()
        self.facturar(orden, folio="A", total="700")
        # Unos centavos son del redondeo.
        r = self.facturar(orden, folio="B", total="32")
        self.assertEqual((r.status_code, "730.80" in r.data["detail"]), (403, True))
        self.assertEqual(self.facturar(orden, folio="B", total="31").status_code, 200)
        r = self.facturar(orden, self.jefa, folio="C", total="50")
        self.assertEqual((r.status_code, r.data["facturado"]), (200, "781.00"))
        # Pero no si la compra es suya: sería autorizarse más.
        suya = self.mandar(
            RUTA, {"proveedor": "A", "renglones": [CEMENTO], "iva": 16}, self.jefa
        ).data
        self.autorizar(suya, self.admin)
        self.assertEqual(self.facturar(suya, self.jefa, total="999").status_code, 403)
        self.assertEqual(self.facturar(suya, self.jefa).status_code, 200)

    def test_pagar_antes_de_que_llegue_lleva_su_motivo(self):
        orden = self.autorizada()
        factura = self.facturar(orden).data["facturas"][0]
        r = self.pagar(orden, factura, monto="300")
        self.assertEqual((r.status_code, list(r.data)), (400, ["motivo"]))
        r = self.pagar(orden, factura, monto="300", motivo="Pide anticipo")
        self.assertEqual(r.data["facturas"][0]["pagos"][0]["motivo"], "Pide anticipo")
        self.pedir(orden)
        r = self.llego(orden, 2)
        self.assertEqual((r.status_code, r.data["valor_recibido"]), (200, "487.20"))
        r = self.pagar(orden, factura, monto="187.20", clave="RASTREO-2")
        self.assertEqual(r.status_code, 200)
        r = self.pagar(orden, factura, monto="243.60", clave="RASTREO-3")
        self.assertEqual((r.status_code, list(r.data)), (400, ["motivo"]))
        self.llego(orden, 1)
        r = self.pagar(orden, factura, monto="243.60", clave="")
        self.assertEqual((r.status_code, list(r.data)), (400, ["clave"]))
        r = self.pagar(orden, factura, monto="243.60", clave="RASTREO-3")
        self.assertEqual((r.status_code, r.data["cuenta"]), (200, "pagada"), r.data)

    def test_se_anula_con_su_motivo_y_nada_se_borra(self):
        orden = self.recibida()
        factura = self.facturar(orden).data["facturas"][0]
        pago = self.pagar(orden, factura).data["facturas"][0]["pagos"][0]
        una = {"id": factura["id"], "motivo": "Venía mal"}
        otro = {"id": pago["id"], "motivo": "La regresó el banco"}
        self.assertEqual(
            self.mover(orden, "anular_pago", self.jefa, **otro).status_code, 403
        )
        ajena = self.autorizada()
        self.assertEqual(self.mover(ajena, "anular_pago", **otro).status_code, 400)
        r = self.mover(orden, "anular_pago", **otro)
        self.assertEqual((r.status_code, r.data["cuenta"]), (200, "por_pagar"))
        self.assertEqual(self.mover(orden, "anular_pago", **otro).status_code, 400)
        r = self.mover(orden, "anular_factura", **una)
        self.assertEqual((r.status_code, r.data["cuenta"]), (200, "sin_factura"))
        self.assertEqual(self.pagar(orden, factura).status_code, 400)
        self.assertEqual((Factura.objects.count(), Egreso.objects.count()), (1, 1))
        # Anulada, su folio se puede volver a usar.
        self.assertEqual(self.facturar(orden).status_code, 200)
        self.assertEqual(self.buscar(estado="por_pagar"), [orden["folio"]])

    def test_se_paga_antes_de_que_llegue_su_factura(self):
        orden = self.autorizada()
        r = self.pagar(orden, None, motivo="")
        self.assertEqual((r.status_code, list(r.data)), (400, ["motivo"]))
        r = self.pagar(orden, None, monto="731.81")
        self.assertEqual((r.status_code, list(r.data)), (400, ["monto"]))
        r = self.pagar(orden, None)
        self.assertEqual((r.status_code, r.data["pagado"]), (200, "730.80"), r.data)
        self.assertEqual(
            (r.data["cuenta"], r.data["por_facturar"], r.data["facturas"]),
            ("sin_factura", "0.00", []),
        )
        pago = r.data["pagos_sin_factura"][0]
        ruta = f"{RUTA}{orden['id']}/pagos/{pago['id']}/"
        self.assertEqual(self.cliente(self.jefa).get(ruta).content, PDF)
        self.assertEqual(self.buscar(estado="sin_factura"), [orden["folio"]])
        r = self.pagar(orden, None, clave="OTRA")
        self.assertEqual((r.status_code, list(r.data)), (400, ["monto"]))
        r = self.mover(orden, "cancelar", self.jefa, motivo="Ya no")
        self.assertEqual((r.status_code, "pago" in r.data["detail"]), (400, True))

        r = self.facturar(orden)
        self.assertEqual(
            (r.data["cuenta"], r.data["pagos_sin_factura"]), ("pagada", [])
        )
        self.assertEqual(r.data["facturas"][0]["pagos"][0]["id"], pago["id"])
        self.assertEqual(self.buscar(estado="sin_factura"), [])
        self.assertEqual(self.buscar(estado="por_pagar"), [])

    def test_lo_ya_pagado_se_reparte_entre_sus_facturas(self):
        orden = self.recibida()
        self.pagar(orden, None, monto="300", clave="A")
        r = self.pagar(orden, None, monto="300", clave="a")
        self.assertEqual((r.status_code, list(r.data)), (400, ["clave"]))
        self.pagar(orden, None, monto="430.80", clave="B")

        def quedan(r):
            """Las claves de lo ligado y lo que espera su factura."""
            suyos = [[p["clave"] for p in f["pagos"]] for f in r.data["facturas"]]
            solos = [(p["clave"], p["monto"]) for p in r.data["pagos_sin_factura"]]
            return suyos, solos, r.data["pagado"]

        # Primero el del mismo monto; de lo que sobra, lo demás espera.
        r = self.facturar(orden, folio="F-1", total="430.80")
        self.assertEqual(quedan(r), ([["B"]], [("A", "300.00")], "730.80"))
        self.assertEqual(r.data["cuenta"], "sin_factura")
        r = self.facturar(orden, folio="F-2", total="100")
        self.assertEqual(quedan(r), ([["B"], ["A"]], [("A", "200.00")], "730.80"))
        self.assertEqual(self.buscar(estado="pagada"), [])
        r = self.facturar(orden, folio="F-3", total="199.50")  # por centavos no
        self.assertEqual(quedan(r), ([["B"], ["A"], ["A"]], [], "730.80"))
        self.assertEqual(self.buscar(estado="pagada"), [orden["folio"]])
        archivos = {bytes(e.archivo) for e in Egreso.objects.all()}
        self.assertEqual((Egreso.objects.count(), archivos), (3, {PDF}))

    def test_si_cambian_la_factura_lo_pagado_espera_la_otra(self):
        orden = self.con_pagos("PPD", ("A", "730.80"))
        una = {"id": orden["facturas"][0]["id"], "motivo": "La cancelaron"}
        r = self.mover(orden, "anular_factura", **una)
        self.assertEqual((r.status_code, r.data["cuenta"]), (200, "sin_factura"))
        self.assertEqual(r.data["pagos_sin_factura"][0]["clave"], "A")
        r = self.facturar(orden, MetodoPago="PPD")
        otra = r.data["facturas"][1]
        self.assertEqual((r.data["cuenta"], otra["saldo"]), ("pagada", "0.00"))
        hoy = timezone.localdate()
        xml = un_complemento((otra["folio_fiscal"], "730.80", hoy))
        self.assertEqual(self.complementar(orden, xml).status_code, 200)
        r = self.mover(orden, "anular_factura", id=otra["id"], motivo="Otra vez")
        self.assertEqual(
            (r.status_code, "complemento" in r.data["detail"]), (400, True)
        )

    def test_con_factura_ya_no_se_cancela(self):
        orden = self.autorizada()
        factura = self.facturar(orden).data["facturas"][0]
        r = self.mover(orden, "cancelar", self.jefa, motivo="Ya no")
        self.assertEqual((r.status_code, "factura" in r.data["detail"]), (400, True))
        self.mover(orden, "anular_factura", id=factura["id"], motivo="Ya no")
        r = self.mover(orden, "cancelar", self.jefa, motivo="Ya no")
        self.assertEqual((r.status_code, r.data["situacion"]), (200, "cancelada"))
