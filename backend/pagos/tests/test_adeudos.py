"""Lo que deben los alumnos: quién lo carga, cómo se paga y quién va al corriente."""

import io
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest import mock

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone

from acceso.models import Evento
from constancias.models import (
    Alumno,
    CargaPadron,
    Carrera,
    Documento,
    Permisos,
    PlanEstudios,
    TipoDocumento,
)
from constancias.periodos import leer_semestre, semestre_de
from pagos import adeudos
from pagos.estado_de_cuenta import generar_estado
from pagos.models import Adeudo, Concepto, CuentaRevisada, Ficha
from pagos.papelitos import hojas_de_fichas

from .test_pagos import CUENTA, BaseDePagos

CUENTAS = "/api/pagos/cuentas/"
ADEUDOS = "/api/pagos/adeudos/"
CUOTA = "Cuota interna, enero – junio 2027"
TITULOS = ["Matrícula", "Concepto", "Ciclo", "Detalle", "Monto"]


class AdeudosTest(BaseDePagos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Alumno.objects.update(estado=Alumno.Estado.ACTIVO)
        cls.baja = Alumno.objects.create(
            matricula="01234567", nombre="EVA RÍOS", estado=Alumno.Estado.BAJA
        )
        cls.cuota = Concepto.objects.create(
            clave=1,
            nombre="Cuota interna",
            precio=Decimal(400),
            en_cuenta=True,
            cada_ciclo=True,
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

    def resumen_de(self, usuario):
        return self.cliente(usuario).get(f"{ADEUDOS}resumen/").data

    def resumen(self):
        return self.resumen_de(self.sec)

    def el(self, anio, mes, dia=2):
        """Como si hoy fuera ese día."""
        hoy = datetime(anio, mes, dia).date()
        return mock.patch("pagos.adeudos.timezone.localdate", return_value=hoy)

    def cobrar_solo(self, anio, mes):
        """Lo que hace el sistema cada hora; dice qué cargó."""
        salida = io.StringIO()
        with self.el(anio, mes):
            call_command("cobrar_ciclo", stdout=salida)
        return salida.getvalue().strip()

    # --- quién puede --------------------------------------------------------
    def test_cargar_y_cancelar_es_un_permiso_aparte(self):
        self.cargar()
        adeudo = Adeudo.objects.get()
        cobro = {"concepto": self.cuota.pk, "semestre": "2027-1"}
        for ruta, datos in (
            (ADEUDOS, {**cobro, "matricula": "25059813"}),
            (f"{ADEUDOS}a-todos/", cobro),
            (f"{ADEUDOS}a-varios/", {**cobro, "matriculas": "25059813"}),
            (f"{ADEUDOS}importar/", {}),
            (f"{ADEUDOS}{adeudo.pk}/cancelar/", {"motivo": "Pidió su baja"}),
            (f"{ADEUDOS}ya-no-son-alumnos/", {}),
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

    # --- la constancia de no adeudo -----------------------------------------
    def no_adeudo(self, matricula="25059812", usuario=None, ruta="", **extra):
        """La hace quien puede emitirla."""
        CargaPadron.objects.get_or_create(usuario=self.admin, archivo="x")
        carrera, _ = Carrera.objects.get_or_create(nombre="IMTC")
        PlanEstudios.objects.get_or_create(
            carrera=carrera, clave="A34", duracion_semestres=9
        )
        tipo, _ = TipoDocumento.objects.get_or_create(
            nombre="No adeudo", cuerpo="{nombre}", lleva_pago=False,
            acepta_planes_inactivos=True, sin_adeudos=True,
        )  # fmt: skip
        for permisos in Permisos.objects.all():
            permisos.documentos.add(tipo)
        Permisos.objects.update(usa_tramites=True)
        alumno = {"matricula": matricula, "nombre": "Ana Peña Ruiz"}
        alumno |= {"carrera": "IMTC", "plan": "A34"}
        return self.poner(
            f"/api/documentos/{ruta}", usuario, tipo=tipo.pk, alumno=alumno, **extra
        )

    def test_la_de_no_adeudo_es_de_egresados_y_solo_si_no_deben_nada(self):
        self.cargar(concepto=self.quinta)
        self.assertIn("Sigue como alumno activo", str(self.no_adeudo().data))
        Alumno.objects.filter(pk=self.alumno.pk).update(estado="egresado")
        r = self.no_adeudo(cuenta_revisada=True)
        self.assertEqual(r.status_code, 400)
        debe = "Debe Quinta oportunidad, enero – junio 2027."
        self.assertIn(debe, r.data["alumno"]["matricula"])
        # avisar no basta: hasta que se valida, lo debe
        self.hacer_ficha()
        ficha = Ficha.objects.get()
        Ficha.objects.update(avisada=timezone.now())
        self.assertEqual(self.no_adeudo(cuenta_revisada=True).status_code, 400)
        self.confirmar({"id": ficha.pk}, monto="900")
        self.assertEqual(self.no_adeudo(cuenta_revisada=True).status_code, 201)

    def test_antes_de_decir_que_no_debe_se_revisa_lo_de_antes(self):
        Alumno.objects.update(estado="egresado")
        r = self.no_adeudo()
        self.assertEqual((r.status_code, list(r.data)), (400, ["cuenta_revisada"]))
        # lo dice quien puede cargar adeudos, y no cualquiera
        r = self.no_adeudo(usuario=self.sec, cuenta_revisada=True)
        self.assertEqual((r.status_code, list(r.data)), (400, ["cuenta_revisada"]))
        # ver la hoja no deja nada
        r = self.no_adeudo(ruta="vista-previa/", cuenta_revisada=True)
        self.assertEqual((r.status_code, CuentaRevisada.objects.count()), (200, 0))
        self.assertEqual(self.no_adeudo(cuenta_revisada=True).status_code, 201)
        revisada = CuentaRevisada.objects.get()
        self.assertEqual(
            (revisada.alumno, revisada.revisada_por), (self.alumno, self.escolar)
        )
        # ya revisada, la hace cualquiera que pueda emitirla
        self.assertEqual(self.no_adeudo(usuario=self.sec).status_code, 201)
        # un egresado de hace años, que el sistema no conocía
        self.assertEqual(self.no_adeudo("19000001").status_code, 400)
        self.assertEqual(
            self.no_adeudo("19000001", cuenta_revisada=True).status_code, 201
        )
        viejo = Alumno.objects.get(matricula="19000001")
        self.assertEqual(viejo.estado, "egresado")
        self.assertTrue(CuentaRevisada.objects.filter(alumno=viejo).exists())
        # sin Pagos encendido no hay cómo saberlo
        self.encender(False)
        antes = Documento.objects.count()
        self.assertEqual(list(self.no_adeudo().data), ["general"])
        self.assertEqual(Documento.objects.count(), antes)

    # --- el estado de cuenta ------------------------------------------------
    def estado(self):
        """Lo que dice la hoja, sin el membrete."""

        def textos(cosas):
            for cosa in cosas:
                if hasattr(cosa, "getPlainText"):
                    yield cosa.getPlainText()
                for fila in getattr(cosa, "_cellvalues", []):
                    yield " | ".join(textos(fila))

        with mock.patch("pagos.estado_de_cuenta.hoja_membretada") as hoja:
            generar_estado(self.alumno)
        return list(textos(hoja.call_args.args[1]))

    def test_su_estado_de_cuenta_dice_lo_que_debe_y_lo_que_ha_pagado(self):
        ruta = f"{CUENTAS}25059812/pdf/"
        r = self.cliente(self.sec).get(ruta)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertTrue(r.content.startswith(b"%PDF"))
        falta = "Sin adeudos cargados; falta revisar los ciclos anteriores"
        self.assertIn(falta, self.estado())
        self.assertIn("Todavía no tiene pagos validados.", self.estado())

        Concepto.objects.filter(pk=self.quinta.pk).update(en_parcialidades=True)
        self.cargar()
        self.cargar(concepto=self.quinta, detalle="Cálculo <II>")
        cuota, quinta = Adeudo.objects.order_by("concepto__clave")
        self.poner(
            f"{CUENTAS}25059812/ficha/", self.sec,
            adeudos=[quinta.pk], montos={str(quinta.pk): "300"},
        )  # fmt: skip
        self.confirmar({"id": Ficha.objects.get().pk}, monto="300", clave="T-1")
        self.hacer_ficha(cuota)
        Ficha.objects.filter(pagos=None).update(avisada=timezone.now())
        hoja = self.estado()
        self.assertIn("Debe $1,000.00", hoja)
        revision = "Su pago está en revisión."
        self.assertIn(f"{CUOTA}{revision} | $400.00 | $0.00 | $400.00", hoja)
        self.assertTrue(any("| $900.00 | $300.00 | $600.00" in t for t in hoja), hoja)
        self.assertTrue(any(t.endswith("| T-1 | $300.00") for t in hoja), hoja)
        self.assertIn("Total: $300.00", hoja)
        self.assertEqual(self.cliente(self.sec).get(ruta).status_code, 200)

        Adeudo.objects.update(cancelado=timezone.now())
        self.poner(f"{CUENTAS}25059812/revisado/")
        self.assertIn("No debe nada", self.estado())

    # --- cargar -------------------------------------------------------------
    def test_la_cuota_a_todos_los_activos_y_a_nadie_dos_veces(self):
        self.cargar()  # a ella ya se le había cargado
        self.poner(
            f"{ADEUDOS}{Adeudo.objects.get().pk}/cancelar/", motivo="Pidió su baja"
        )
        self.assertEqual(self.a_todos(), 1)  # ni a quien se le quitó ni a las bajas
        self.assertEqual(self.a_todos(), 0)
        self.assertEqual(self.lista(estado="deben"), ["25059813"])
        self.assertEqual(self.a_todos(semestre="2027-2"), 2)

    def test_lo_mismo_a_los_de_una_lista_que_antes_se_revisa(self):
        self.cargar(concepto=self.quinta, detalle="Cálculo II")
        ruta = f"{ADEUDOS}a-varios/"
        cobro = {
            "concepto": self.quinta.pk,
            "semestre": "2027-1",
            "detalle": "cálculo  ii",
            # como se copia de una lista: con nombres, repetidas y sin su cero
            "matriculas": "25059812 ANA\n25059813, LUIS\n1234567\n25059813",
        }
        anotados = Evento.objects.count()
        r = self.poner(f"{ruta}vista-previa/", **cobro)
        self.assertEqual(r.data["ya_estaban"], 1)
        self.assertEqual(
            sorted(a["matricula"] for a in r.data["alumnos"]), ["01234567", "25059813"]
        )
        # ver no carga nada ni se anota
        self.assertEqual(
            (Adeudo.objects.count(), Evento.objects.count()), (1, anotados)
        )
        for nuevos in (2, 0):
            r = self.poner(ruta, **cobro)
            self.assertEqual(
                (r.status_code, r.data["nuevos"], r.data["nombre"]),
                (200, nuevos, "Quinta oportunidad, enero – junio 2027, cálculo ii"),
            )
        self.assertEqual({a.monto for a in Adeudo.objects.all()}, {900})
        self.assertEqual(
            Evento.objects.first().accion, "Cargó un adeudo a los de una lista"
        )

    def a_la_lista(self, usuario=None, **extra):
        datos = {"concepto": self.quinta.pk, "semestre": "2027-1", **extra}
        datos.setdefault("matriculas", "25059812 25059813 01234567")
        return self.poner(f"{ADEUDOS}a-varios/", usuario, **datos)

    def test_una_carga_equivocada_se_deshace_de_una_vez(self):
        self.cargar()  # a uno solo: se quita en su cuenta
        self.a_la_lista(detalle="Física")
        self.excel(
            ["25059812", "Cuota interna", "2026-2", None, None],
            ["25059813", "Quinta oportunidad", "2026-1", "Química", 850],
        )
        excel, lista = self.resumen_de(self.escolar)["cargas"]
        self.assertEqual(
            (excel["nombre"], excel["alumnos"], excel["total"]),
            ("Varios, de un Excel", 2, "1250.00"),
        )
        self.assertEqual(
            lista["nombre"], "Quinta oportunidad, enero – junio 2027, Física"
        )
        self.assertEqual((lista["alumnos"], lista["por"]), (3, "escolar"))

        # A quien ya tiene su ficha no se le toca: puede ir a pagarla.
        self.hacer_ficha(Adeudo.objects.get(alumno=self.alumno, detalle="Física"))
        r = self.poner(f"{ADEUDOS}deshacer/", cargado=lista["cargado"])
        self.assertEqual((r.status_code, r.data["quitados"]), (200, 2))
        self.assertEqual(Evento.objects.first().accion, "Deshizo una carga de adeudos")
        vivos = Adeudo.objects.filter(cancelado=None, detalle="Física")
        self.assertEqual([a.alumno for a in vivos], [self.alumno])
        self.assertEqual([excel], self.resumen_de(self.escolar)["cargas"])
        r = self.poner(f"{ADEUDOS}deshacer/", cargado=lista["cargado"])
        self.assertEqual(r.status_code, 400)

    def test_lo_que_se_deshizo_se_puede_volver_a_cargar(self):
        Alumno.objects.filter(pk=self.baja.pk).update(cambio=timezone.localdate())
        cobro = Concepto.objects.create(
            clave=3, nombre="Baja", precio=Decimal(150), en_cuenta=True
        )
        datos = {"concepto": cobro.pk}
        self.a_la_lista(**datos)
        self.assertEqual(self.resumen()["sin_su_cobro"]["baja"], [])
        self.assertEqual(self.a_todos(), 2)
        for carga in self.resumen_de(self.escolar)["cargas"]:
            self.poner(f"{ADEUDOS}deshacer/", cargado=carga["cargado"])
        self.assertFalse(Adeudo.objects.por_cobrar().exists())
        self.assertEqual(adeudos.cuotas_por_ciclo(), ([], []))
        self.assertEqual(len(self.resumen()["sin_su_cobro"]["baja"]), 1)
        # Con el precio corregido, por cualquiera de los caminos.
        Concepto.objects.update(precio=Decimal(200))
        self.assertEqual(self.a_la_lista(**datos).data["nuevos"], 3)
        self.assertEqual(self.a_todos(), 2)
        self.a_todos(semestre="2027-2")
        ultima = self.resumen_de(self.escolar)["cargas"][0]
        self.poner(f"{ADEUDOS}deshacer/", cargado=ultima["cargado"])
        r = self.excel(["25059812", "Cuota interna", "2027-2", None, None])
        self.assertEqual(r.data["nuevos"], 1)

    def test_cada_quien_deshace_lo_suyo_y_solo_en_la_semana(self):
        otra = User.objects.create_user("otra", password="x")
        Permisos.objects.create(usuario=otra, usa_pagos=True, carga_adeudos=True)
        self.a_la_lista()
        self.assertEqual(self.resumen_de(otra)["cargas"], [])
        (suya,) = self.resumen_de(self.admin)["cargas"]
        for usuario, codigo in ((self.sec, 403), (otra, 400)):
            r = self.poner(f"{ADEUDOS}deshacer/", usuario, cargado=suya["cargado"])
            self.assertEqual(r.status_code, codigo)
        Adeudo.objects.update(cargado=timezone.now() - timedelta(days=8))
        self.assertEqual(self.resumen_de(self.admin)["cargas"], [])
        # Lo que cargó el sistema no es de nadie: la cuota la condona la dirección.
        Adeudo.objects.update(cargado=timezone.now(), cargado_por=None)
        self.assertEqual(self.resumen_de(self.admin)["cargas"], [])

    def test_si_una_matricula_de_la_lista_no_existe_no_se_carga_ninguna(self):
        cobro = {"concepto": self.quinta.pk, "semestre": "2027-1"}
        for lista, dice in (
            ("25059812 99999999", "No hay ningún alumno con: 99999999."),
            ("\n".join(map(str, range(12))), "8, 9 y 2 más."),
            ("Ana y Luis", "Pega al menos una matrícula."),
        ):
            for ruta in ("a-varios/", "a-varios/vista-previa/"):
                r = self.poner(f"{ADEUDOS}{ruta}", matriculas=lista, **cobro)
                self.assertEqual(r.status_code, 400)
                self.assertIn(dice, str(r.data["matriculas"]))
        self.assertFalse(Adeudo.objects.exists())

    def test_la_ficha_de_la_cuota_sirve_todo_su_plazo(self):
        self.cuota.dias_para_pagar = 10
        self.cuota.save()
        ciclo = semestre_de(timezone.localdate())
        self.cargar(semestre=ciclo)
        self.cargar("25059813", concepto=self.quinta, semestre=ciclo)
        limite = timezone.localdate() + timedelta(days=10)
        for matricula, dia in (
            ("25059812", limite),
            ("25059813", timezone.localdate() + timedelta(days=3)),  # 72 horas
        ):
            r = self.hacer_ficha(matricula=matricula)
            vence = Ficha.objects.get(pk=r.data["id"]).vence
            self.assertEqual(timezone.localdate(vence), dia)

    def fichas(self, usuario=None, **datos):
        """Saca las de una carrera; dice de quién es cada una."""
        dadas = []
        with mock.patch(
            "pagos.views_adeudos.hojas_de_fichas",
            side_effect=lambda *a: dadas.append(a) or hojas_de_fichas(*a),
        ):
            r = self.poner(f"{ADEUDOS}fichas/", usuario, **datos)
        if r.status_code != 200:
            return r.status_code
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(r["Cache-Control"], "private, no-store")
        [(_, fichas, pagina)] = dadas
        self.assertTrue(pagina.endswith("/avisar"))
        return [f.alumno.matricula for f in fichas]

    def test_las_fichas_de_una_carrera_se_sacan_juntas(self):
        Alumno.objects.filter(pk__in=[self.alumno.pk, self.otro.pk]).update(
            carrera="IME & <IMTC>"
        )
        for matricula, carrera, estado in (
            ("25059814", "ISC", "activo"),
            ("25059815", "IME & <IMTC>", "baja"),
        ):
            Alumno.objects.create(
                matricula=matricula, nombre="OTRA", carrera=carrera, estado=estado
            )
        ciclo = semestre_de(timezone.localdate())
        self.a_todos(semestre=ciclo)
        self.cargar("25059815", semestre=ciclo)
        self.cargar("25059814", concepto=self.quinta, semestre=ciclo)
        ruta = f"{ADEUDOS}fichas/"

        def cuantas():
            datos = self.cliente(self.sec).get(ruta).data
            return [(c["carrera"], c["faltan"], c["con_ficha"]) for c in datos]

        # sin plazo vencerían a los tres días: todavía no
        self.assertEqual(cuantas(), [])
        self.assertEqual(self.fichas(carrera="ISC"), 400)
        self.dias(10)
        self.assertEqual(cuantas(), [("IME & <IMTC>", 2, 0), ("ISC", 1, 0)])
        self.assertEqual(self.fichas(self.sec, carrera="ISC"), 403)
        with override_settings(CUENTA={**CUENTA, "clabe": ""}):
            self.assertEqual(self.fichas(carrera="ISC"), 400)
        self.assertFalse(Ficha.objects.exists())

        suya = self.hacer_ficha().data["id"]  # Ana ya tiene la suya
        self.assertEqual(self.fichas(carrera="IME & <IMTC>"), ["25059813"])
        evento = Evento.objects.first()
        self.assertEqual(
            (evento.accion, evento.objeto, evento.detalle),
            ("Sacó las fichas de la cuota", "IME & <IMTC>", "fichas: 1"),
        )
        self.assertEqual(cuantas(), [("IME & <IMTC>", 2, 2), ("ISC", 1, 0)])
        limite = timezone.localdate() + timedelta(days=10)
        for ficha in Ficha.objects.all():
            self.assertEqual(timezone.localdate(ficha.vence), limite)
            self.assertEqual(ficha.monto, 400)
        # otra vez: a nadie se le hace otra; si se piden todas, salen las mismas
        self.assertEqual(self.fichas(carrera="IME & <IMTC>"), 400)
        todas = self.fichas(carrera="IME & <IMTC>", todas=True)
        self.assertEqual(todas, ["25059812", "25059813"])
        self.assertEqual(Ficha.objects.count(), 2)
        # quien ya avisó que pagó no necesita otra hoja
        Ficha.objects.filter(pk=suya).update(avisada=timezone.now())
        self.assertEqual(cuantas(), [("IME & <IMTC>", 1, 1), ("ISC", 1, 0)])

    def test_en_una_hoja_caben_ocho_fichas(self):
        ciclo = semestre_de(timezone.localdate())
        carrera = "INGENIERÍA MECATRÓNICA"
        for n in range(8):
            Alumno.objects.create(
                matricula=f"2600000{n}", nombre="MARÍA FERNANDA DE LA GARZA GONZÁLEZ",
                carrera=carrera, semestre=1, estado=Alumno.Estado.ACTIVO,
            )  # fmt: skip
        self.a_todos(semestre=ciclo)
        self.dias(10)
        fichas = adeudos.fichas_de_la_cuota(self.escolar, carrera, todas=False)
        pagina = "https://alumnos.fime-ficticia.edu.mx/avisar"
        hoja = hojas_de_fichas(carrera, fichas, pagina)
        self.assertEqual(hoja.count(b"/Type /Page\n"), 1)

    def test_si_se_dan_mas_dias_la_ficha_que_ya_tienen_tambien_dura_mas(self):
        ciclo = semestre_de(timezone.localdate())
        self.a_todos(semestre=ciclo)
        self.cargar("25059813", concepto=self.quinta, semestre=ciclo)
        self.dias(10)
        sola, con_quinta = (
            self.hacer_ficha(matricula=m).data["id"] for m in ("25059812", "25059813")
        )

        def dias_que_quedan(ficha):
            vence = Ficha.objects.get(pk=ficha).vence
            return (timezone.localdate(vence) - timezone.localdate()).days

        self.dias(20)
        self.assertEqual([*map(dias_que_quedan, (sola, con_quinta))], [20, 20])
        self.dias(5)  # con menos, la hoja que ya se entregó vale lo que dice
        self.assertEqual(dias_que_quedan(sola), 20)
        Ficha.objects.update(vence=timezone.now() - timedelta(days=2))
        self.dias(30)  # la vencida vuelve a servir, si solo cobra la cuota
        self.assertEqual([*map(dias_que_quedan, (sola, con_quinta))], [30, -2])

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
        self.assertIn("Concepto, Ciclo", str(r.data["archivo"]))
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

    def test_si_el_concepto_lo_permite_se_paga_en_parcialidades(self):
        self.cargar()
        self.cargar(concepto=self.quinta, detalle="Física")
        cuota, quinta = Adeudo.objects.order_by("concepto__clave")
        ruta = f"{CUENTAS}25059812/ficha/"

        def pagar(adeudo, monto):
            montos = {str(adeudo.pk): monto}
            return self.poner(ruta, self.sec, adeudos=[adeudo.pk], montos=montos)

        # si no se marcó, se paga completa
        self.assertIn("se paga completo", str(pagar(quinta, "300").data["adeudos"]))
        Concepto.objects.filter(pk=self.quinta.pk).update(en_parcialidades=True)
        self.assertIn("se paga completo", str(pagar(cuota, "300").data["adeudos"]))
        self.assertIn("solo falta $900.00", str(pagar(quinta, "901").data["adeudos"]))
        self.assertEqual(pagar(quinta, "0").status_code, 400)
        # el primer pago: baja lo que debe, y sigue debiendo
        self.assertEqual(pagar(quinta, "300").status_code, 201)
        self.assertEqual(pagar(quinta, "300").status_code, 400)  # ya tiene su ficha
        primera = Ficha.objects.get()
        self.assertEqual(
            (primera.monto, primera.concepto),
            (300, "Quinta oportunidad, enero – junio 2027, Física, parcialidad"),
        )
        self.confirmar({"id": primera.pk}, monto="300.00", clave="P-1")
        hoy = timezone.localdate().isoformat()
        c = self.cuenta()
        suya = next(a for a in c["adeudos"] if a["id"] == quinta.pk)
        self.assertEqual(
            (c["debe"], suya["saldo"], suya["situacion"], suya["pagado"]),
            ("1000.00", "600.00", "por_cobrar", None),
        )
        abono = {"ficha": primera.pk, "fecha": hoy, "monto": "300.00"}
        self.assertEqual(list(map(dict, suya["abonos"])), [abono])
        r = self.resumen()
        self.assertEqual(r["por_cobrar"], "1000.00")
        cobro = next(x for x in r["cobros"] if "Quinta" in x["nombre"])
        self.assertEqual(
            (cobro["cargados"], cobro["pagados"], cobro["pagado"], cobro["falta"]),
            (1, 0, "300.00", "600.00"),
        )
        # sin decir cuánto, lo que falta; al validarlo queda cubierto
        self.hacer_ficha(quinta)
        ultima = Ficha.objects.latest("pk")
        self.assertEqual(ultima.monto, 600)
        self.confirmar({"id": ultima.pk}, monto="600.00", clave="P-2")
        suya = next(a for a in self.cuenta()["adeudos"] if a["id"] == quinta.pk)
        self.assertEqual(
            (suya["situacion"], suya["pagado"], suya["ficha"], len(suya["abonos"])),
            ("pagado", hoy, ultima.pk, 2),
        )
        self.assertEqual(self.cuenta()["debe"], "400.00")
        # si un pago se anula, vuelve a deber solo eso
        self.anular({"id": primera.pk}, primera.pago.pk)
        self.assertEqual(self.cuenta()["debe"], "700.00")

    def test_una_parcialidad_vieja_no_cobra_de_mas_sin_que_se_diga(self):
        Concepto.objects.filter(pk=self.quinta.pk).update(en_parcialidades=True)
        self.cargar(concepto=self.quinta)
        adeudo = Adeudo.objects.get()
        for monto in ("500", "700"):
            r = self.poner(
                f"{CUENTAS}25059812/ficha/",
                self.sec,
                adeudos=[adeudo.pk],
                montos={str(adeudo.pk): monto},
            )
            self.assertEqual(r.status_code, 201, r.data)
            # vence sin pagarse, y se hace otra
            Ficha.objects.update(vence=timezone.now() - timedelta(minutes=1))
        vieja, nueva = Ficha.objects.order_by("pk")
        self.confirmar({"id": nueva.pk}, monto="700.00", clave="P-1")
        r = self.confirmar({"id": vieja.pk}, monto="500.00", clave="P-2")
        self.assertIn("ya solo debe $200.00", str(r.data["motivo"]))
        # si aun así se acepta, lo pagado de más no baja lo que deben los otros
        self.cargar("25059813", concepto=self.quinta)
        pago = {"monto": "500.00", "clave": "P-2", "motivo": "Sí llegó"}
        self.assertEqual(self.confirmar({"id": vieja.pk}, **pago).status_code, 200)
        cobro = self.resumen()["cobros"][0]
        self.assertEqual((cobro["pagado"], cobro["falta"]), ("1200.00", "900.00"))
        self.anular({"id": vieja.pk}, vieja.pago.pk)
        # lo que falta se puede condonar, y lo pagado se sigue contando
        self.poner(f"{ADEUDOS}{adeudo.pk}/condonar/", self.admin, motivo="Beca")
        self.assertEqual(self.cuenta()["debe"], None)
        cobro = self.resumen()["cobros"][0]
        self.assertEqual((cobro["pagado"], cobro["falta"]), ("700.00", "900.00"))

    def test_se_descuenta_lo_que_de_verdad_deposito(self):
        Concepto.objects.filter(pk=self.quinta.pk).update(en_parcialidades=True)
        self.cargar()
        for detalle in ("Física", "Cálculo"):
            self.cargar(concepto=self.quinta, detalle=detalle)

        def saldos():
            return [int(a["saldo"][:-3]) for a in self.cuenta()["adeudos"]]

        self.assertEqual(sorted(saldos()), [400, 900, 900])
        self.hacer_ficha()  # por los 2,200
        ficha = Ficha.objects.get()
        # depositó de menos: la cuota va completa, y lo que falta lo sigue debiendo
        pago = {"monto": "1000.00", "clave": "P-1", "motivo": "Lo demás, después"}
        self.assertEqual(self.confirmar({"id": ficha.pk}, **pago).status_code, 200)
        self.assertEqual((self.cuenta()["debe"], sum(saldos())), ("1200.00", 1200))
        self.assertEqual(self.resumen()["por_cobrar"], "1200.00")
        cuota = next(a for a in self.cuenta()["adeudos"] if a["monto"] == "400.00")
        self.assertEqual(cuota["situacion"], "pagado")
        # al anularlo se olvida ese reparto
        self.anular({"id": ficha.pk}, ficha.pago.pk)
        self.assertEqual(self.cuenta()["debe"], "2200.00")
        ficha = Ficha.objects.get()
        self.confirmar({"id": ficha.pk}, monto="2200.00", clave="P-2")
        self.assertEqual(self.cuenta()["debe"], None)

    def test_si_deposita_de_mas_se_abona_hasta_cubrir_lo_que_debe(self):
        Concepto.objects.filter(pk=self.quinta.pk).update(en_parcialidades=True)
        self.cargar(concepto=self.quinta)
        adeudo = Adeudo.objects.get()
        for monto, deposito, debe in (("200", "350", "550.00"), ("100", "600", None)):
            r = self.poner(
                f"{CUENTAS}25059812/ficha/",
                self.sec,
                adeudos=[adeudo.pk],
                montos={str(adeudo.pk): monto},
            )
            pago = {"monto": deposito, "clave": f"P-{monto}", "motivo": "Pagó más"}
            self.confirmar({"id": r.data["id"]}, **pago)
            self.assertEqual(self.cuenta()["debe"], debe)

    def test_la_cuota_interna_nunca_acepta_parcialidades(self):
        ruta = f"/api/pagos/conceptos/{self.cuota.pk}/"
        cliente = self.cliente(self.admin)
        r = cliente.patch(ruta, {"en_parcialidades": True}, format="json")
        self.assertEqual((r.status_code, r.data["en_parcialidades"]), (200, False))
        ruta = f"/api/pagos/conceptos/{self.quinta.pk}/"
        for cambio, queda in (
            ({"en_parcialidades": True}, True),
            ({"cada_ciclo": True}, False),  # si pasa a ser la cuota, deja de aceptarlas
        ):
            r = cliente.patch(ruta, cambio, format="json")
            self.assertEqual((r.status_code, r.data["en_parcialidades"]), (200, queda))
        # ni escribiéndolo directo en la base
        with self.assertRaises(IntegrityError), transaction.atomic():
            Concepto.objects.filter(pk=self.cuota.pk).update(en_parcialidades=True)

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
        # perdonarlo no es quitarlo: eso es de la dirección
        self.assertEqual(self.poner(ruta, motivo="Tiene beca").status_code, 400)
        r = self.poner(ruta, motivo="Se cargó por error")
        self.assertEqual(
            (r.data["situacion"], r.data["motivo"], r.data["cancelado_por"]),
            ("cancelado", "Se cargó por error", "escolar"),
        )
        self.assertIsNone(self.cuenta()["debe"])
        # si aun así paga esa ficha, caja se entera
        ficha = {"id": Ficha.objects.get().pk}
        r = self.confirmar(ficha, monto="400.00")
        self.assertIn("se canceló", str(r.data))
        self.assertEqual(self.poner(ruta, motivo="Pidió su baja").status_code, 400)
        # se puede volver a cargar
        self.assertEqual(self.cargar().status_code, 201)
        # y lo pagado o en revisión ya no se cancela
        otro = Adeudo.objects.get(alumno=self.otro)
        self.hacer_ficha(matricula="25059813")
        ficha = Ficha.objects.get(alumno=self.otro)
        Ficha.objects.filter(pk=ficha.pk).update(avisada=timezone.now())
        ruta = f"{ADEUDOS}{otro.pk}/cancelar/"
        self.assertEqual(self.poner(ruta, motivo="Pidió su baja").status_code, 400)

    def test_condonar_es_solo_del_administrador(self):
        self.a_todos()
        ruta = f"{ADEUDOS}{Adeudo.objects.get(alumno=self.alumno).pk}/condonar/"
        self.assertEqual(self.poner(ruta, motivo="Es mi amiga").status_code, 403)
        self.assertEqual(self.poner(ruta, self.admin, motivo="").status_code, 400)
        r = self.poner(ruta, self.admin, motivo="Perdió su trabajo")
        self.assertEqual(
            (r.status_code, r.data["situacion"], r.data["motivo"]),
            (200, "condonado", "Perdió su trabajo"),
        )
        self.assertIsNone(self.cuenta()["debe"])
        cambios = Evento.objects.filter(consulta=False)
        self.assertEqual(cambios.first().accion, "Condonó un adeudo")
        # no se le vuelve a cargar, ni sola ni con «Cobrar a todos»
        self.assertEqual((self.cobrar_solo(2027, 1), self.a_todos()), ("", 0))

    # --- al empezar el semestre ----------------------------------------------
    def test_la_cuota_se_carga_sola_al_empezar_el_semestre(self):
        # en diciembre no se cobra el semestre que ya se va
        self.assertEqual(self.cobrar_solo(2026, 12), "")
        self.assertEqual(self.cobrar_solo(2027, 1), f"{CUOTA}: se cargó a 2.")
        self.assertEqual(self.cobrar_solo(2027, 1), "")
        suya = self.cuenta()["adeudos"]
        self.assertEqual([(a["semestre"], a["cargado_por"]) for a in suya],
                         [("enero – junio 2027", None)])  # fmt: skip
        evento = Evento.objects.filter(consulta=False).first()
        self.assertEqual((evento.usuario, evento.objeto), ("Sistema", CUOTA))
        # a quien llega después al padrón también, pero ya avanzado el semestre no
        Alumno.objects.create(matricula="1", nombre="NUEVA", estado="activo")
        self.assertEqual(self.cobrar_solo(2027, 5), "")
        self.assertEqual(self.cobrar_solo(2027, 2), f"{CUOTA}: se cargó a 1.")
        self.assertIn(
            "agosto – diciembre 2027: se cargó a 3", self.cobrar_solo(2027, 8)
        )
        # solo la cuota, no la quinta; y nada con el módulo apagado
        self.assertFalse(Adeudo.objects.filter(concepto=self.quinta).exists())
        self.encender(False)
        self.assertEqual(self.cobrar_solo(2028, 1), "")

    def test_se_cobra_por_ciclo_y_no_por_el_semestre_en_que_va(self):
        # uno repite tercero y la otra ya se pasó de los nueve de su plan
        Alumno.objects.filter(pk=self.otro.pk).update(semestre=3)
        Alumno.objects.filter(pk=self.alumno.pk).update(semestre=13)
        for anio, mes in ((2027, 1), (2027, 8), (2028, 1)):
            self.assertIn("se cargó a 2", self.cobrar_solo(anio, mes))
        for matricula in ("25059812", "25059813"):
            with self.subTest(matricula):
                suya = self.cuenta(matricula)["adeudos"]
                self.assertEqual(
                    [a["semestre"] for a in suya],
                    [
                        "enero – junio 2028",
                        "agosto – diciembre 2027",
                        "enero – junio 2027",
                    ],
                )

    def test_a_quien_ya_no_es_alumno_se_le_quita_la_del_semestre_que_no_cursa(self):
        self.a_todos(semestre="2026-2")
        self.a_todos()
        self.cargar(concepto=self.quinta)
        Alumno.objects.filter(pk=self.alumno.pk).update(estado=Alumno.Estado.EGRESADO)
        ruta = f"{ADEUDOS}ya-no-son-alumnos/"
        with self.el(2027, 1):
            self.assertEqual(self.resumen()["ya_no_son_alumnos"], 1)
            self.assertEqual(self.poner(ruta).data, {"quitados": 1})
            self.assertEqual(self.poner(ruta).data, {"quitados": 0})
        # la del que sí cursó y su quinta las sigue debiendo
        debe = {a["concepto"]: a["semestre"] for a in self.cuenta()["adeudos"]
                if a["situacion"] == "por_cobrar"}  # fmt: skip
        self.assertEqual(
            debe,
            {
                "Quinta oportunidad": "enero – junio 2027",
                "Cuota interna": "agosto – diciembre 2026",
            },
        )
        # terminado el semestre, lo cursó: ya no se ofrece quitársela
        Alumno.objects.update(estado=Alumno.Estado.EGRESADO)
        with self.el(2027, 6):
            self.assertEqual(self.resumen()["ya_no_son_alumnos"], 0)

    def test_avisa_a_quien_falta_cobrarle_la_baja_o_el_reingreso(self):
        baja = Concepto.objects.create(
            clave=3, nombre="Trámite de Baja", precio=Decimal(300), en_cuenta=True
        )
        hoy = timezone.localdate()

        def faltan():
            return {
                palabra: [a["matricula"] for a in suyos]
                for palabra, suyos in self.resumen()["sin_su_cobro"].items()
            }

        # quien causó baja antes de llevarlo aquí, y quien sigue como llegó, no salen
        self.assertEqual(faltan(), {"baja": [], "reingreso": []})
        Alumno.objects.update(cambio=hoy)
        todos = {"baja": ["01234567"], "reingreso": ["25059812", "25059813"]}
        self.assertEqual(faltan(), todos)
        Alumno.objects.update(cambio=hoy - timedelta(days=180))
        self.assertEqual(faltan(), {"baja": [], "reingreso": []})
        Alumno.objects.update(cambio=hoy)

        # ya cobrada, deja de salir, aunque se cargara antes de que lo dijera el padrón
        self.cargar("01234567", concepto=self.quinta)
        self.assertEqual(faltan(), todos)
        self.cargar("01234567", concepto=baja)
        self.assertEqual(faltan()["baja"], [])
        suya = Adeudo.objects.filter(concepto=baja)
        suya.update(cargado=timezone.now() - timedelta(days=150))
        self.assertEqual(faltan()["baja"], [])
        # se la hacen aunque ya no sea alumno
        self.assertEqual(self.hacer_ficha(*suya, matricula="01234567").status_code, 201)
        # la de otra vez que se fue no cuenta
        suya.update(cargado=timezone.now() - timedelta(days=400))
        self.assertEqual(faltan()["baja"], ["01234567"])

        # a quien no le toca, ya no se avisa: solo de los que se dijo, y con permiso
        ruta = f"{ADEUDOS}no-les-toca/reingreso/"
        suyos = {"matriculas": ["25059812", "01234567"]}
        self.assertEqual(self.poner(ruta, self.sec, **suyos).status_code, 403)
        self.assertEqual(self.poner(ruta).status_code, 400)
        self.assertEqual(self.poner(f"{ADEUDOS}no-les-toca/x/").status_code, 404)
        self.assertEqual(self.poner(ruta, **suyos).data["quitados"], 1)
        self.assertEqual(faltan(), {"baja": ["01234567"], "reingreso": ["25059813"]})
        evento = Evento.objects.first()
        self.assertEqual(evento.accion, "Decidió no cobrar una baja o un reingreso")
        self.assertIn("25059812", evento.detalle)

    def dias(self, dias, usuario=None):
        """El plazo que pone el secretario administrativo."""
        if usuario is None:
            usuario, _ = User.objects.get_or_create(username="administrativo")
            Permisos.objects.get_or_create(
                usuario=usuario, usa_pagos=True, pone_plazo=True
            )
        return self.poner(f"{ADEUDOS}plazo/", usuario, dias=dias)

    def test_hay_unos_dias_para_pagar_la_cuota_antes_de_que_estorbe(self):
        cuota = {"nombre": "Cuota interna", "dias_para_pagar": None}
        self.assertEqual(self.resumen()["cuota"], cuota)
        self.cargar()
        # el día 2 de enero, a las 7 de la noche de Monterrey
        cargado = datetime(2027, 1, 3, 1, tzinfo=UTC)
        Adeudo.objects.update(cargado=cargado)
        with self.el(2027, 5):  # nadie ha dicho cuántos días: no estorba
            self.assertIsNone(self.cuenta()["adeudos"][0]["limite"])
            self.assertEqual(self.pedir().status_code, 201)
        # ni quien carga adeudos lo pone, solo el secretario administrativo
        self.assertEqual(self.dias(15, self.escolar).status_code, 403)
        self.assertEqual(self.dias(-1).status_code, 400)
        self.assertEqual(self.dias(15).status_code, 200)
        evento = Evento.objects.first()
        self.assertEqual(
            (evento.accion, evento.objeto),
            ("Cambió el plazo para pagar la cuota", "15 días"),
        )
        with self.el(2027, 1, 17):
            limite = self.cuenta()["adeudos"][0]["limite"]
            self.assertEqual(limite, "2027-01-17")
            self.assertEqual(self.pedir().status_code, 201)
        with self.el(2027, 1, 18):
            self.assertIn(CUOTA, str(self.pedir().data["matricula"]))
            # si se dan más días, vale también para la que ya se cargó
            self.dias(30)
            self.assertNotIn("matricula", self.pedir().data)
        # en el ciclo que sigue ya no hay plazo que valga
        self.dias(180)
        with self.el(2027, 8):
            self.assertIsNone(self.cuenta()["adeudos"][0]["limite"])
            self.assertIn(CUOTA, str(self.pedir().data["matricula"]))

    def test_si_debe_su_cuota_no_se_le_da_otro_servicio(self):
        self.cargar(concepto=self.quinta)
        self.assertEqual(self.pedir().status_code, 201)  # solo estorba la cuota
        self.cargar()
        self.dias(0)
        Adeudo.objects.update(cargado=timezone.now() - timedelta(days=2))
        r = self.pedir()
        self.assertEqual((r.status_code, list(r.data)), (400, ["matricula"]))
        self.assertIn(CUOTA, str(r.data))
        # y Trámites lo dice desde que se escribe la matrícula
        Permisos.objects.filter(usuario=self.sec).update(usa_tramites=True)
        sec = self.cliente(self.sec)
        self.assertEqual(sec.get("/api/alumnos/25059812/").data["cuotas"], [CUOTA])
        self.assertEqual(sec.get("/api/alumnos/25059813/").data["cuotas"], [])
        # pagada, ya puede
        self.hacer_ficha()
        self.confirmar(
            {"id": Ficha.objects.latest("pk").pk}, monto="1300.00", clave="R-9"
        )
        self.assertEqual(sec.get("/api/alumnos/25059812/").data["cuotas"], [])
        self.assertEqual(self.pedir(matricula="25059813").status_code, 201)

    def test_el_historico_dice_que_semestres_ha_pagado_cada_quien(self):
        self.a_todos(semestre="2026-2")
        self.hacer_ficha()
        hoy = timezone.localdate()
        self.confirmar({"id": Ficha.objects.get().pk}, monto="400.00")
        self.assertEqual(self.cuenta()["adeudos"][0]["pagado"], hoy.isoformat())
        self.a_todos()
        ultimo = Adeudo.objects.get(alumno=self.otro, semestre="2027-1")
        self.poner(f"{ADEUDOS}{ultimo.pk}/condonar/", self.admin, motivo="Beca")
        self.cargar(concepto=self.quinta)  # no es cuota: no sale
        r = self.cliente(self.sec).get(f"{CUENTAS}cuotas/")
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        titulos, ana, luis = ([c.value for c in f[4:]] for f in hoja.iter_rows())
        self.assertEqual(titulos, ["Agosto – diciembre 2026", "Enero – junio 2027"])
        self.assertEqual(ana, [f"Pagada el {hoy:%d/%m/%Y}", "Debe"])
        self.assertEqual(luis, ["Debe", "Condonada"])
        self.assertEqual(
            Evento.objects.first().accion, "Descargó el histórico de cuotas"
        )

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
        # y de una sola carrera
        Alumno.objects.filter(pk=self.otro.pk).update(carrera="MECATRÓNICA")
        for carrera, suyos in (("MECATRÓNICA", ["25059813"]), ("OTRA", [])):
            filtros = {"cobro": cuota["cobro"], "carrera": carrera}
            self.assertEqual(self.lista(**filtros), suyos)

    def test_la_lista_en_excel_queda_anotada_en_la_bitacora(self):
        self.a_todos()
        r = self.cliente(self.sec).get(f"{CUENTAS}excel/", {"estado": "deben"})
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        filas = [[c.value for c in f] for f in hoja.iter_rows(min_row=2)]
        self.assertEqual([f[0] for f in filas], ["25059812", "25059813"])
        self.assertEqual(filas[0][4], 400)
        self.assertIn("Cuota interna", filas[0][5])
        self.poner(
            f"{ADEUDOS}{Adeudo.objects.first().pk}/cancelar/", motivo="Pidió su baja"
        )
        self.assertEqual(
            list(Evento.objects.values_list("accion", "objeto")[:3]),
            [
                ("Quitó un adeudo", f"25059812, {CUOTA}"),
                ("Descargó la lista de adeudos", ""),
                ("Cargó un adeudo a todos los alumnos activos", CUOTA),
            ],
        )
