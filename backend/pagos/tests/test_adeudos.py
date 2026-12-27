"""Lo que deben los alumnos: quién lo carga, cómo se paga y quién va al corriente."""

import io
from datetime import datetime, timedelta
from decimal import Decimal

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from acceso.models import Evento
from constancias.models import Alumno, Permisos
from constancias.periodos import leer_semestre
from pagos.models import Adeudo, Concepto, Ficha

from .test_pagos import BaseDePagos

CUENTAS = "/api/pagos/cuentas/"
ADEUDOS = "/api/pagos/adeudos/"
CUOTA = "Cuota interna, enero – junio 2027"
TITULOS = ["Matrícula", "Concepto", "Semestre", "Detalle", "Monto"]


class AdeudosTest(BaseDePagos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Alumno.objects.update(estado=Alumno.Estado.ACTIVO)
        cls.baja = Alumno.objects.create(
            matricula="01234567", nombre="EVA RÍOS", estado=Alumno.Estado.BAJA
        )
        cls.cuota = Concepto.objects.create(
            clave=1, nombre="Cuota interna", precio=Decimal(400), en_cuenta=True
        )
        cls.quinta = Concepto.objects.create(
            clave=2, nombre="Quinta oportunidad", precio=Decimal(900), en_cuenta=True
        )
        cls.escolar = User.objects.create_user("escolar", password="x")
        Permisos.objects.create(usuario=cls.escolar, usa_pagos=True, carga_adeudos=True)

    def poner(self, ruta, usuario=None, **datos):
        cliente = self.cliente(usuario or self.escolar)
        return cliente.post(ruta, datos, format="json")

    def cargar(self, matricula="25059812", concepto=None, semestre="2027-1", **extra):
        datos = {"matricula": matricula, "concepto": (concepto or self.cuota).pk}
        return self.poner(ADEUDOS, semestre=semestre, **datos, **extra)

    def a_todos(self, **extra):
        datos = {"concepto": self.cuota.pk, "semestre": "2027-1", **extra}
        ruta = f"{ADEUDOS}a-todos/"
        antes = self.cliente(self.escolar).get(ruta, datos)
        r = self.poner(ruta, **datos)
        self.assertEqual((antes.status_code, r.status_code), (200, 200), r.data)
        self.assertEqual(antes.data, r.data)
        return r.data["nuevos"]

    def excel(self, *filas, titulos=TITULOS):
        libro = openpyxl.Workbook()
        for fila in (titulos, *filas):
            libro.active.append(fila)
        salida = io.BytesIO()
        libro.save(salida)
        archivo = SimpleUploadedFile("adeudos.xlsx", salida.getvalue())
        cliente = self.cliente(self.escolar)
        return cliente.post(f"{ADEUDOS}importar/", {"archivo": archivo})

    def cuenta(self, matricula="25059812"):
        return self.cliente(self.sec).get(f"{CUENTAS}{matricula}/").data

    def lista(self, **filtros):
        r = self.cliente(self.sec).get(CUENTAS, filtros)
        return [a["matricula"] for a in r.data["results"]]

    def hacer_ficha(self, *adeudos, matricula="25059812", usuario=None):
        elegidos = [a.pk for a in adeudos] or list(
            Adeudo.objects.por_cobrar()
            .filter(alumno__matricula=matricula)
            .values_list("pk", flat=True)
        )
        ruta = f"{CUENTAS}{matricula}/ficha/"
        return self.poner(ruta, usuario or self.sec, adeudos=elegidos)

    def resumen(self):
        return self.cliente(self.sec).get(f"{ADEUDOS}resumen/").data

    # --- quién puede --------------------------------------------------------
    def test_cargar_y_cancelar_es_un_permiso_aparte(self):
        self.cargar()
        adeudo = Adeudo.objects.get()
        cobro = {"concepto": self.cuota.pk, "semestre": "2027-1"}
        for ruta, datos in (
            (ADEUDOS, {**cobro, "matricula": "25059813"}),
            (f"{ADEUDOS}a-todos/", cobro),
            (f"{ADEUDOS}importar/", {}),
            (f"{ADEUDOS}{adeudo.pk}/cancelar/", {"motivo": "x"}),
            (f"{CUENTAS}25059812/revisado/", {}),
            (f"{CUENTAS}revisar-a-todos/", {}),
        ):
            with self.subTest(ruta):
                self.assertEqual(self.poner(ruta, self.sec, **datos).status_code, 403)
        # pero todos los del módulo ven quién debe y le hacen su ficha
        self.assertEqual(self.lista(estado="deben"), ["25059812"])
        self.assertEqual(self.hacer_ficha().status_code, 201)
        self.encender(False)
        self.assertEqual(self.cliente(self.escolar).get(CUENTAS).status_code, 403)

    # --- cargar -------------------------------------------------------------
    def test_la_cuota_a_todos_los_activos_y_a_nadie_dos_veces(self):
        self.cargar()  # a ella ya se le había cargado
        self.poner(f"{ADEUDOS}{Adeudo.objects.get().pk}/cancelar/", motivo="Exenta")
        self.assertEqual(self.a_todos(), 1)  # ni a la exenta ni a quien es baja
        self.assertEqual(self.a_todos(), 0)
        self.assertEqual(self.lista(estado="deben"), ["25059813"])
        self.assertEqual(self.a_todos(semestre="2027-2"), 2)

    def test_si_la_cuota_sube_lo_que_ya_se_debia_vale_igual(self):
        self.a_todos()
        Concepto.objects.filter(pk=self.cuota.pk).update(precio=500)
        self.a_todos(semestre="2027-2")
        self.assertEqual(self.cuenta()["debe"], "900.00")
        self.assertEqual(self.hacer_ficha().status_code, 201)
        self.assertEqual(Ficha.objects.get().monto, 900)

    def test_a_uno_con_su_materia_y_otro_monto(self):
        r = self.cargar(concepto=self.quinta, detalle="Cálculo  II")
        self.assertEqual((r.status_code, r.data["monto"]), (201, "900.00"))
        # la misma no se repite; otra materia sí se carga
        r = self.cargar(concepto=self.quinta, detalle="cálculo ii")
        self.assertIn("Ya se le había cargado", str(r.data["detalle"]))
        r = self.cargar(concepto=self.quinta, detalle="Física", monto="350")
        self.assertEqual((r.status_code, r.data["monto"]), (201, "350.00"))
        # una baja también debe
        self.assertEqual(self.cargar(matricula="01234567").status_code, 201)
        for mal in (
            {"matricula": "99"},
            {"semestre": "2027-3"},
            {"monto": "0"},
            {"concepto": self.concepto},  # una constancia no va en la cuenta
        ):
            with self.subTest(mal):
                self.assertEqual(self.cargar(**mal).status_code, 400)

    def test_lo_que_va_en_la_cuenta_no_se_cobra_con_una_ficha_suelta(self):
        r = self.pedir(concepto=self.cuota)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Adeudos", str(r.data["renglones"]))
        self.assertEqual(self.pedir().status_code, 201)

    # --- Excel --------------------------------------------------------------
    def test_lo_de_antes_se_sube_en_excel_y_no_se_repite(self):
        filas = (
            ["25059812", "cuota interna", "2026-1", None, 350],
            ["25059812", "Cuota interna", datetime(2026, 2, 1), None, "$1,300.50"],
            [None, None, None, None, None],
            # Excel le quitó el cero a la matrícula
            [1234567, "QUINTA OPORTUNIDAD", "Agosto – diciembre 2025", "Física", None],
        )
        r = self.excel(*filas)
        self.assertEqual(r.data, {"nuevos": 3, "ya_estaban": 0})
        self.assertEqual(self.excel(*filas).data, {"nuevos": 0, "ya_estaban": 3})
        self.assertEqual(self.cuenta()["debe"], "1650.50")
        suyo = self.cuenta("01234567")
        self.assertEqual(
            (suyo["debe"], suyo["adeudos"][0]["semestre"]),
            ("900.00", "agosto – diciembre 2025"),
        )

    def test_con_una_fila_mal_no_se_carga_ninguna(self):
        r = self.excel(
            ["25059812", "Cuota interna", "2026-1", None, None],
            ["99", "Constancia", "otoño", None, None],
            ["25059812", "Cuota interna", "2026-1", None, "mucho"],
        )
        self.assertEqual(r.status_code, 400)
        errores = [str(e) for e in r.data["archivo"]]
        self.assertEqual(len(errores), 2)
        for parte in ("Fila 3", "matrícula", "concepto", "2026-2"):
            self.assertIn(parte, errores[0])
        self.assertEqual(errores[1], "Fila 4: revisa el monto.")
        self.assertFalse(Adeudo.objects.exists())
        r = self.excel(titulos=["Matrícula", "Nombre"])
        self.assertIn("Concepto, Semestre", str(r.data["archivo"]))
        self.assertIn("ningún adeudo", str(self.excel().data["archivo"]))

    def test_el_semestre_como_se_escriba(self):
        for celda, es in (
            ("2026-2", "2026-2"),
            (datetime(2026, 1, 1), "2026-1"),
            ("Enero - Junio 2027", "2027-1"),
            ("AGO-DIC 2026", "2026-2"),
            ("2026-3", ""),
            (datetime(2026, 8, 1), ""),
            (None, ""),
        ):
            with self.subTest(celda):
                self.assertEqual(leer_semestre(celda), es)

    def test_el_machote_que_se_descarga_es_el_que_se_sube(self):
        r = self.cliente(self.escolar).get(f"{ADEUDOS}machote/")
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        self.assertEqual([c.value for c in hoja[1]], TITULOS)

    # --- pagar --------------------------------------------------------------
    def test_se_paga_con_su_ficha_y_queda_al_corriente(self):
        self.a_todos()
        self.cargar(concepto=self.quinta, detalle="Física")
        r = self.hacer_ficha()
        ficha = Ficha.objects.get()
        self.assertEqual((r.data["id"], ficha.monto), (ficha.pk, 1300))
        self.assertIn(CUOTA, ficha.concepto)
        self.assertIn("Física", ficha.concepto)
        r = self.cliente(self.sec).get(f"/api/pagos/fichas/{ficha.pk}/pdf/")
        self.assertEqual(r["Content-Type"], "application/pdf")
        # con una ficha viva no se le hace otra de lo mismo, pero lo sigue debiendo
        self.assertEqual(self.hacer_ficha().status_code, 400)
        cuenta = self.cuenta()
        self.assertEqual(cuenta["debe"], "1300.00")
        self.assertEqual(
            {(a["situacion"], a["ficha"]) for a in cuenta["adeudos"]},
            {("en_ficha", ficha.pk)},
        )
        r = self.confirmar({"id": ficha.pk}, monto="1300.00")
        self.assertEqual(r.status_code, 200, r.data)
        cuenta = self.cuenta()
        self.assertEqual(
            (cuenta["debe"], {a["situacion"] for a in cuenta["adeudos"]}),
            (None, {"pagado"}),
        )
        # si se anula el pago, vuelve a deberlo
        self.anular({"id": ficha.pk}, ficha.pagos.get().pk)
        self.assertEqual(self.cuenta()["debe"], "1300.00")

    def test_una_ficha_vence_pero_lo_que_debe_no(self):
        self.a_todos()
        self.hacer_ficha()
        ayer = timezone.now() - timedelta(days=1)
        Ficha.objects.update(vence=ayer)
        self.assertEqual(self.cuenta()["adeudos"][0]["situacion"], "por_cobrar")
        self.assertEqual(self.hacer_ficha().status_code, 201)
        # si acaba pagando las dos, la segunda se nota
        vieja, nueva = Ficha.objects.order_by("pk")
        self.assertEqual(
            self.confirmar({"id": nueva.pk}, monto="400.00").status_code, 200
        )
        r = self.confirmar({"id": vieja.pk}, monto="400.00", clave="R-2")
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya estaba pagado con otra ficha", str(r.data))

    def test_solo_lo_suyo_y_lo_que_falta(self):
        self.a_todos()
        ajeno = Adeudo.objects.get(alumno=self.otro)
        self.assertEqual(self.hacer_ficha(ajeno).status_code, 400)
        self.assertFalse(Ficha.objects.exists())

    # --- cancelar -----------------------------------------------------------
    def test_se_cancela_con_su_motivo_y_no_si_ya_se_pago(self):
        self.a_todos()
        adeudo = Adeudo.objects.get(alumno=self.alumno)
        ruta = f"{ADEUDOS}{adeudo.pk}/cancelar/"
        self.assertEqual(self.poner(ruta, motivo="").status_code, 400)
        self.hacer_ficha()
        r = self.poner(ruta, motivo="Tiene beca")
        self.assertEqual(
            (r.data["situacion"], r.data["motivo"], r.data["cancelado_por"]),
            ("cancelado", "Tiene beca", "escolar"),
        )
        self.assertIsNone(self.cuenta()["debe"])
        # si aun así paga esa ficha, caja se entera
        ficha = {"id": Ficha.objects.get().pk}
        r = self.confirmar(ficha, monto="400.00")
        self.assertIn("se canceló", str(r.data))
        self.assertEqual(self.poner(ruta, motivo="Otra vez").status_code, 400)
        # se puede volver a cargar
        self.assertEqual(self.cargar().status_code, 201)
        # y lo pagado o en revisión ya no se cancela
        otro = Adeudo.objects.get(alumno=self.otro)
        self.hacer_ficha(matricula="25059813")
        ficha = Ficha.objects.get(alumno=self.otro)
        Ficha.objects.filter(pk=ficha.pk).update(avisada=timezone.now())
        ruta = f"{ADEUDOS}{otro.pk}/cancelar/"
        self.assertEqual(self.poner(ruta, motivo="x").status_code, 400)

    # --- al corriente -------------------------------------------------------
    def test_debe_va_al_corriente_o_falta_revisarlo(self):
        self.excel(["25059812", "Cuota interna", "2026-2", None, None])
        self.assertEqual(self.lista(estado="deben"), ["25059812"])
        self.assertEqual(self.lista(estado="al_corriente"), [])
        self.assertEqual(self.lista(estado="sin_revisar"), ["25059812", "25059813"])
        # ya están cargados todos los que debían: los demás van al corriente
        r = self.poner(f"{CUENTAS}revisar-a-todos/")
        self.assertEqual(r.data, {"revisados": 2})
        self.assertEqual(self.lista(estado="al_corriente"), ["25059813"])
        self.assertEqual(self.lista(estado="sin_revisar"), [])
        datos = self.resumen()
        self.assertEqual(
            (datos["por_cobrar"], datos["deben"], datos["al_corriente"]),
            ("400.00", 1, 1),
        )
        # y uno por uno, se quita y se pone
        ruta = f"{CUENTAS}25059813/revisado/"
        self.assertIsNone(self.cliente(self.escolar).delete(ruta).data["revisada"])
        self.assertEqual(self.lista(estado="sin_revisar"), ["25059813"])
        self.assertEqual(self.poner(ruta).data["revisada"]["por"], "escolar")

    def test_como_va_cada_cobro_y_quien_falta(self):
        self.a_todos()
        self.cargar(concepto=self.quinta, detalle="Física", semestre="2026-2")
        self.hacer_ficha(Adeudo.objects.get(alumno=self.alumno, concepto=self.cuota))
        self.confirmar({"id": Ficha.objects.get().pk}, monto="400.00")
        cuota, quinta = self.resumen()["cobros"]
        self.assertEqual(
            cuota,
            {
                "cobro": f"2027-1,{self.cuota.pk}",
                "nombre": CUOTA,
                "cargados": 2,
                "pagados": 1,
                "pagado": "400.00",
                "falta": "400.00",
            },
        )
        self.assertEqual((quinta["pagados"], quinta["falta"]), (0, "900.00"))
        self.assertEqual(self.lista(cobro=cuota["cobro"]), ["25059813"])
        self.assertEqual(self.lista(cobro="2027-1,x"), [])
        self.assertEqual(self.lista(q="pena ana"), ["25059812"])

    def test_la_lista_en_excel_queda_anotada_en_la_bitacora(self):
        self.a_todos()
        r = self.cliente(self.sec).get(f"{CUENTAS}excel/", {"estado": "deben"})
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        filas = [[c.value for c in f] for f in hoja.iter_rows(min_row=2)]
        self.assertEqual([f[0] for f in filas], ["25059812", "25059813"])
        self.assertEqual(filas[0][4], 400)
        self.assertIn("Cuota interna", filas[0][5])
        self.poner(f"{ADEUDOS}{Adeudo.objects.first().pk}/cancelar/", motivo="Beca")
        self.assertEqual(
            list(Evento.objects.values_list("accion", "objeto")[:3]),
            [
                ("Canceló un adeudo", f"25059812, {CUOTA}"),
                ("Descargó la lista de adeudos", ""),
                ("Cargó un adeudo a todos los alumnos activos", CUOTA),
            ],
        )
