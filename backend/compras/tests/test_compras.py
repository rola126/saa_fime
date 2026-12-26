from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import Evento
from compras.hoja import generar_orden
from compras.models import Orden
from constancias.models import Permisos
from pagos.models import Concepto, Tercero

RUTA = "/api/compras/ordenes/"
PROVEEDORES = "/api/compras/proveedores/"
PRODUCTOS = "/api/compras/productos/"
CEMENTO = {"nombre": "Cemento gris", "unidad": "bulto", "cantidad": "3", "costo": "210"}


class ComprasTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.pide = User.objects.create_user("pide", password="x")
        cls.jefa = User.objects.create_user("jefa", password="x", first_name="Eva Ruiz")
        cls.nadie = User.objects.create_user("nadie", password="x")
        Permisos.objects.create(usuario=cls.pide, usa_compras=True)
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

    def buscar(self, **params):
        r = self.cliente(self.pide).get(RUTA, params)
        return [o["folio"] for o in r.data["results"]]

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

    def test_apagado_o_sin_permiso_no_se_entra(self):
        for ruta in (RUTA, PROVEEDORES, PRODUCTOS):
            self.assertEqual(self.cliente(self.nadie).get(ruta).status_code, 403)
        orden = self.orden().data
        self.assertEqual(self.autorizar(orden, self.nadie).status_code, 403)
        self.modulo(False)
        self.assertEqual(self.cliente(self.admin).get(RUTA).status_code, 403)

    def test_vaciar_las_pruebas_borra_ordenes_y_proveedores_no_productos(self):
        orden = self.orden().data
        self.autorizar(orden)
        self.pedir(orden)
        self.llego(orden, 1)
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertEqual((Orden.objects.count(), Tercero.objects.count()), (0, 0))
        self.assertEqual(Concepto.objects.count(), 1)
