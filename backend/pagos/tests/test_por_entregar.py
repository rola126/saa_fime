"""Lo que ya se pagó y falta hacer o entregar."""

from decimal import Decimal

from rest_framework.test import APIClient

from acceso.models import Evento
from constancias.models import (
    Alumno,
    Carrera,
    Documento,
    Permisos,
    PlanEstudios,
    TipoDocumento,
)
from pagos.models import Concepto, Ficha

from .test_pagos import RUTA, BaseDePagos


class PorEntregarTest(BaseDePagos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Concepto.objects.filter(pk=cls.concepto.pk).update(
            nombre="CONSTANCIÁ de prueba", se_entrega=True
        )
        cls.concepto.refresh_from_db()
        carrera = Carrera.objects.create(nombre="CARRERA INVENTADA")
        PlanEstudios.objects.create(carrera=carrera, clave="P1", duracion_semestres=9)
        Alumno.objects.update(carrera=carrera.nombre, plan="P1", estado="activo")
        cls.tipo = TipoDocumento.objects.create(
            nombre="Constancia de prueba", cuerpo="{nombre}"
        )
        Permisos.objects.filter(usuario=cls.sec).update(
            usa_tramites=True, todos_los_documentos=True
        )

    def setUp(self):
        super().setUp()
        self.trabajo = self.cliente(self.sec)

    def lista(self):
        r = self.trabajo.get(RUTA, {"estado": "por_entregar"})
        # La cuenta de la lista y la de cada ficha son la misma.
        for f in r.data["results"]:
            self.assertTrue(f["por_entregar"])
        return [f["referencia"] for f in r.data["results"]]

    def faltan(self, ficha):
        return len(self.trabajo.get(f"{RUTA}{ficha['id']}/").data["por_entregar"])

    def como_alumno(self, ficha):
        """Sin sesión, con el código de su ficha."""
        return APIClient().get(f"/api/pagos/avisos/{ficha['codigo']}/")

    def captura(self, ficha):
        return self.trabajo.get(f"{RUTA}{ficha['id']}/captura/")

    def hacer(self, ficha):
        """Desde «Hacer el documento», con lo que ya viene puesto."""
        datos = {k: v for k, v in self.captura(ficha).data.items() if v}
        r = self.trabajo.post("/api/documentos/", datos, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return Documento.objects.get(codigo=r.data["codigo"].replace("-", ""))

    def entregar(self, ficha, entregada=True, **extra):
        ruta = f"{RUTA}{ficha['id']}/entregar/"
        datos = {"entregada": entregada, **extra}
        return self.trabajo.post(ruta, datos, format="json")

    def test_lo_pagado_sale_en_la_lista_hasta_que_se_le_hace(self):
        ficha, otra = self.ficha(), self.ficha(matricula="25059813")
        self.assertEqual(self.lista(), [])  # sin pagar no se le debe nada
        self.assertEqual(self.captura(ficha).status_code, 409)
        self.confirmar(otra, clave="R-2")
        r = self.confirmar(ficha)
        self.assertEqual(r.data["por_entregar"], ["CONSTANCIÁ de prueba"])
        # primero la que se validó antes
        self.assertEqual(self.lista(), [otra["referencia"], ficha["referencia"]])
        self.assertEqual(
            self.como_alumno(ficha).data["por_entregar"], ["CONSTANCIÁ de prueba"]
        )

        datos = self.captura(ficha).data
        self.assertEqual(datos["alumno"]["matricula"], "25059812")
        self.assertEqual(datos["tipo"], self.tipo.pk)  # sin importar los acentos
        hecho = self.hacer(ficha)
        self.assertEqual(self.lista(), [otra["referencia"]])
        self.assertEqual(self.captura(ficha).status_code, 409)
        # y el alumno ya lo descarga con el código de su ficha
        suya = self.como_alumno(ficha).data
        self.assertEqual((suya["por_entregar"], suya["documento"]["listo"]), ([], True))

        # si se cancela, se le vuelve a deber; el que lo reemplaza queda en la ficha
        Documento.objects.filter(pk=hecho.pk).update(cancelado=True)
        self.assertEqual(self.lista(), [otra["referencia"], ficha["referencia"]])
        nuevo = self.hacer(ficha)
        self.assertEqual(Ficha.objects.get(pk=ficha["id"]).documento, nuevo)
        self.assertEqual(self.lista(), [otra["referencia"]])

    def test_si_pago_dos_faltan_dos_y_al_anular_ninguna_se_entrega(self):
        renglones = [{"concepto": self.concepto.pk, "cantidad": 2}]
        ficha = self.ficha(renglones=renglones)
        pago = self.confirmar(ficha, monto="160.00").data["pagos"][0]["id"]
        self.assertEqual(self.faltan(ficha), 2)
        self.hacer(ficha)
        self.assertEqual((self.faltan(ficha), len(self.lista())), (1, 1))
        self.hacer(ficha)
        self.assertEqual((self.faltan(ficha), self.lista()), (0, []))
        self.anular(ficha, pago)
        self.assertEqual(
            list(Documento.objects.values_list("estado_pago", "recibo")),
            [("pendiente", "")] * 2,
        )

    def test_el_recibo_de_otro_alumno_o_sin_pagar_no_cuenta(self):
        ficha, otra = self.ficha(), self.ficha(matricula="25059813")
        self.confirmar(ficha)
        datos = {k: v for k, v in self.captura(ficha).data.items() if v}
        quien = {**datos["alumno"], "matricula": "25059813", "nombre": "Luis Mora"}
        for recibo in (ficha["referencia"], otra["referencia"]):
            r = self.trabajo.post(
                "/api/documentos/",
                {**datos, "alumno": quien, "recibo": recibo},
                format="json",
            )
            self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.lista(), [ficha["referencia"]])
        self.assertFalse(Ficha.objects.exclude(documento=None).exists())

    def test_uno_ya_hecho_se_liga_al_registrar_su_pago_en_tramites(self):
        ficha = self.ficha()
        self.confirmar(ficha)
        hecho = Documento.objects.create(
            tipo=self.tipo,
            alumno=self.alumno,
            emitido_por=self.sec,
            codigo="ABCDEFGH2345",
        )
        self.assertEqual(self.faltan(ficha), 1)
        r = self.trabajo.patch(
            f"/api/documentos/{hecho.codigo}/",
            {"estado_pago": "pagado", "recibo": ficha["referencia"]},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Ficha.objects.get(pk=ficha["id"]).documento, hecho)
        self.assertEqual(self.lista(), [])

        # el que ya se entrega con un pago no se pasa a otro por escribir su número
        otra = self.ficha()
        self.confirmar(otra, clave="R-2")
        self.trabajo.patch(
            f"/api/documentos/{hecho.codigo}/",
            {"estado_pago": "pagado", "recibo": otra["referencia"]},
            format="json",
        )
        self.assertEqual(Ficha.objects.get(pk=ficha["id"]).documento, hecho)
        self.assertEqual(self.lista(), [otra["referencia"]])  # ni cuenta por los dos

    def test_lo_que_no_se_hace_en_tramites_se_anota_a_mano(self):
        Concepto.objects.filter(pk=self.curso.pk).update(se_entrega=True)
        ficha = self.trabajo.post(
            RUTA,
            {
                "tipo": "externo",
                "cliente": "Empresa inventada",
                "renglones": [{"concepto": self.curso.pk}],
            },
            format="json",
        ).data
        self.assertEqual(self.entregar(ficha).status_code, 400)  # no ha pagado
        self.confirmar(ficha, monto="500.00")
        self.assertEqual(self.lista(), [ficha["referencia"]])
        self.assertEqual(self.captura(ficha).status_code, 409)  # sin matrícula
        r = self.entregar(ficha, nota="Su diploma, en la mano")
        self.assertEqual((r.status_code, r.data["por_entregar"]), (200, []))
        self.assertEqual(r.data["entregada_por"], "sec")
        self.assertEqual(r.data["nota_de_entrega"], "Su diploma, en la mano")
        self.assertEqual(self.lista(), [])
        self.assertTrue(
            Evento.objects.filter(accion="Anotó la entrega de lo que se pagó").exists()
        )
        r = self.entregar(ficha, entregada=False)
        self.assertEqual((r.data["entregada"], r.data["nota_de_entrega"]), (None, ""))
        self.assertEqual(self.lista(), [ficha["referencia"]])

    def test_lo_que_no_se_entrega_y_lo_de_su_cuenta_no_salen(self):
        Concepto.objects.filter(pk=self.concepto.pk).update(se_entrega=False)
        ficha = self.ficha()
        self.confirmar(ficha)
        self.assertEqual((self.lista(), self.faltan(ficha)), ([], 0))
        r = self.cliente(self.admin).post(
            "/api/pagos/conceptos/",
            {
                "nombre": "Baja", "clave": 9, "precio": Decimal(100),
                "en_cuenta": True, "se_entrega": True,
            },
            format="json",
        )  # fmt: skip
        self.assertEqual((r.status_code, r.data["se_entrega"]), (201, False))
