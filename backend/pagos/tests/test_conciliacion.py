from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO, StringIO

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase
from django.utils import timezone

from acceso.models import Evento
from compras.models import Salida
from constancias.models import Alumno
from pagos import banco
from pagos.models import Deposito, Ficha, Pago

from .test_pagos import RUTA, BaseDePagos

CONCILIACION = "/api/pagos/conciliacion/"
DEPOSITOS = "/api/pagos/depositos/"
HOY = timezone.localdate()


def csv(*renglones):
    """Un archivo inventado: (días atrás o fecha, descripción, depósito, retiro)."""
    texto = (
        "Movimientos de la cuenta 0000\n\nFecha,Descripción,Depósitos,Retiros,Saldo\n"
    )
    for dia, descripcion, abono, *cargo in renglones:
        fecha = dia if isinstance(dia, str) else f"{HOY - timedelta(dia):%d/%m/%Y}"
        texto += f'{fecha},"{descripcion}","{abono}",{(cargo or [""])[0]},999.99\n'
    return texto.encode()


class ArchivoDelBancoTest(SimpleTestCase):
    def leer(self, texto):
        contenido = texto if isinstance(texto, bytes) else texto.encode()
        return banco.leer(contenido)[0]

    def test_separa_lo_que_entro_de_lo_que_salio_y_no_guarda_el_saldo(self):
        contenido = csv(
            ("22/12/2026", "SPEI MBAN01, ANA", "$1,080.50"),
            ("22/12/2026", "COMISION", "", "35.00"),
            ("23/12/2026", "NADA", "0.00", "10.00"),
        )
        dia, otro = date(2026, 12, 22), date(2026, 12, 23)
        entro, salio, _ = banco.leer(contenido)
        self.assertEqual(
            entro, [banco.Movimiento(dia, Decimal("1080.50"), "SPEI MBAN01, ANA")]
        )
        self.assertEqual(
            salio,
            [
                banco.Movimiento(dia, Decimal("35.00"), "COMISION"),
                banco.Movimiento(otro, Decimal("10.00"), "NADA"),
            ],
        )

    def test_entiende_otros_separadores_fechas_y_letras(self):
        for texto in (
            "FECHA DE OPERACIÓN|FECHA|REFERENCIA|ABONO\n22-DIC-26|23/12/2026|A|80",
            "Fecha;Concepto;Abonos\n2026-12-22;A;80.00",
            "Fecha\tDescripcion\tDeposito\n22 dic 2026\tA\t$ 80.00 MXN",
            "Fecha,Descripción,Depósitos\n22/12/2026,A,80".encode("cp1252"),
        ):
            with self.subTest(texto):
                esperado = banco.Movimiento(date(2026, 12, 22), Decimal("80.00"), "A")
                self.assertEqual(self.leer(texto), [esperado])

    def test_lo_que_sale_puede_venir_en_negativo(self):
        contenido = csv(("22/12/2026", "PAGO", "", "-35.00"))
        self.assertEqual(banco.leer(contenido)[1][0].monto, Decimal("35.00"))

    def test_tambien_un_excel(self):
        libro = openpyxl.Workbook()
        libro.active.append(["Fecha", "Descripción", "Depósitos"])
        libro.active.append([datetime(2026, 12, 22), "A", 80.1])
        salida = BytesIO()
        libro.save(salida)
        esperado = banco.Movimiento(date(2026, 12, 22), Decimal("80.10"), "A")
        self.assertEqual(self.leer(salida.getvalue()), [esperado])

    def test_dice_que_renglon_no_se_entendio(self):
        contenido = csv(("22/12/2026", "A", "80"), ("22/99/2026", "B", "80"))
        self.assertEqual(banco.leer(contenido)[2], [5])

    def test_si_no_sirve_dice_por_que(self):
        for contenido, dice in (
            (b"%PDF-1.7", "Es el PDF"),
            (b"PK\x03\x04roto", "No se pudo abrir"),
            (b"Dia,Importe\n22/12/2026,80", "Dia, Importe"),
            (b"", "No encontré las columnas"),
            (b"Fecha,Abono\n22/12/2026,NaN", "ningún movimiento"),
            (b"Fecha,Abono\nayer,80", "«ayer»"),
        ):
            with (
                self.subTest(dice),
                self.assertRaisesRegex(banco.ArchivoInvalidoError, dice),
            ):
                banco.leer(contenido)


class ConciliacionTest(BaseDePagos):
    def subir_banco(self, *renglones, usuario=None, contenido=None):
        archivo = SimpleUploadedFile("dic.csv", contenido or csv(*renglones))
        return self.cliente(usuario or self.conta).post(
            CONCILIACION, {"archivo": archivo}
        )

    def estado(self, **periodo):
        r = self.cliente(self.conta).get(CONCILIACION, periodo)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def conciliar(self, deposito, ficha, usuario=None, **extra):
        return self.cliente(usuario or self.conta).post(
            f"{DEPOSITOS}{deposito.pk}/conciliar/",
            {"ficha": ficha["id"], **extra},
            format="json",
        )

    def avisar(self, ficha, **folio):
        r = self.cliente(self.sec).post(
            f"{RUTA}{ficha['id']}/avisar/",
            {"avisada": True, **folio},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)

    def propuestas(self):
        return [(d["propuesta"], d["porque"]) for d in self.estado()["por_conciliar"]]

    def test_caja_valida_y_contabilidad_concilia(self):
        ficha = self.ficha()
        pago = self.confirmar(ficha, clave="TICKET-1").data["pagos"][0]["id"]
        self.assertEqual(self.confirmar(self.ficha(), self.conta).status_code, 403)
        self.assertEqual(self.anular(ficha, pago, self.conta).status_code, 403)
        caja = self.cliente(self.caja)
        self.assertEqual(caja.get(CONCILIACION).status_code, 403)
        self.assertEqual(self.subir_banco((0, "SPEI TICKET-1", "80")).status_code, 200)
        ruta = f"{DEPOSITOS}{Deposito.objects.get().pk}/deshacer/"
        self.assertEqual(caja.post(ruta).status_code, 403)
        for usuario in (self.caja, self.conta):
            r = self.cliente(usuario).get("/api/pagos/corte/")
            self.assertEqual(r.status_code, 200)
        # Lo ya cotejado con el banco, caja no lo anula hasta que se deshaga.
        self.assertEqual(self.anular(ficha, pago).status_code, 403)
        self.assertEqual(self.cliente(self.conta).post(ruta).status_code, 200)
        self.assertEqual(self.anular(ficha, pago).status_code, 200)

    def test_solo_es_de_quien_concilia_pagos(self):
        ficha = self.ficha()
        self.assertEqual(self.subir_banco((0, "A", "80")).status_code, 200)
        deposito = Deposito.objects.get()
        sec = self.cliente(self.sec)
        self.assertEqual(sec.get(CONCILIACION).status_code, 403)
        r = self.subir_banco((0, "B", "90"), usuario=self.sec)
        self.assertEqual(r.status_code, 403)
        r = self.conciliar(deposito, ficha, self.sec)
        self.assertEqual(r.status_code, 403)
        self.assertEqual((Deposito.objects.count(), Pago.objects.count()), (1, 0))

    def test_subir_otra_vez_el_mismo_periodo_no_repite_depositos(self):
        r = self.subir_banco((1, "A", "80"), (1, "A", "80"))
        self.assertEqual((r.data["nuevos"], r.data["repetidos"]), (2, 0))
        # El mismo día ya completo, y A escrito distinto: el otro formato del banco.
        r = self.subir_banco((1, "A", "80"), (1, "A.", "80"), (1, "B", "80"))
        self.assertEqual((r.data["nuevos"], r.data["repetidos"]), (1, 2))
        self.assertEqual(Deposito.objects.count(), 3)

    def test_propone_por_folio_y_al_confirmar_libera_y_guarda_la_evidencia(self):
        suya, otra = self.ficha(), self.ficha(matricula="25059813")
        self.avisar(suya, folio="MBAN-0123")
        self.avisar(otra)
        self.subir_banco((0, "SPEI RASTREO MBAN0123", "80"))
        self.assertEqual(self.propuestas(), [(suya["id"], "folio")])
        self.assertFalse(Pago.objects.exists())  # proponer no confirma nada

        deposito = Deposito.objects.get()
        self.assertEqual(self.conciliar(deposito, suya).status_code, 200)
        r = self.cliente(self.sec).get(f"{RUTA}{suya['id']}/")
        self.assertEqual(r.data["situacion"], "pagada")
        pago = r.data["pagos"][0]
        self.assertEqual(pago["clave"], "MBAN-0123")
        self.assertEqual(pago["deposito"]["descripcion"], "SPEI RASTREO MBAN0123")
        self.assertEqual(pago["deposito"]["archivo"], "dic.csv")
        self.assertEqual(pago["deposito"]["subido_por"], "conta")
        estado = self.estado()
        self.assertEqual(estado["conciliado"], {"pagos": 1, "total": "80.00"})
        self.assertEqual(estado["falta"], {"pagos": 0, "total": "0.00"})
        self.assertTrue(Evento.objects.filter(accion="Concilió un depósito").exists())
        # Ese depósito ya no paga otra ficha.
        self.assertEqual(self.conciliar(deposito, otra).status_code, 400)

    def test_propone_por_matricula_o_nombre_y_si_hay_varios_no_escoge(self):
        ana, luis = self.ficha(), self.ficha(matricula="25059813")
        for descripcion, propuesta in (
            ("DEPOSITO 25059812", (ana["id"], "matricula")),
            ("SPEI DE MORA LUIS", (luis["id"], "nombre")),
            ("DEPOSITO 25059812 LUIS MORA 25059813", (None, "varias")),
            ("DEPOSITO EN EFECTIVO", (None, "")),
        ):
            with self.subTest(descripcion):
                Deposito.objects.all().delete()
                self.subir_banco((0, descripcion, "80"))
                self.assertEqual(self.propuestas(), [propuesta])

    def test_tambien_propone_a_alguien_de_fuera_por_su_nombre(self):
        datos = {
            "tipo": "externo",
            "cliente": "Aceros del Norte",
            "renglones": [{"concepto": self.curso.pk}],
        }
        ruta = "/api/pagos/fichas/"
        ficha = self.cliente(self.sec).post(ruta, datos, format="json").data
        self.ficha()
        # Sin matrícula no hay nada que buscar: el segundo no es suyo.
        self.subir_banco((0, "SPEI ACEROS DEL NORTE SA", "500"), (0, " , ", "500"))
        estado = self.estado()
        propuestas = {d["descripcion"]: d["propuesta"] for d in estado["por_conciliar"]}
        self.assertEqual(propuestas["SPEI ACEROS DEL NORTE SA"], ficha["id"])
        self.assertEqual(sum(p is not None for p in propuestas.values()), 1)
        self.assertEqual(estado["fichas"][0]["alumno"], "Aceros del Norte")

    def test_el_folio_cuenta_solo_si_viene_entero(self):
        ficha = self.ficha()
        self.avisar(ficha, folio="10045")
        for descripcion, porque in (
            ("REF 0010045", "folio"),
            ("REF:100-45 CAJA", "folio"),
            ("REF 100451", "monto"),
            ("REF 210045", "monto"),
        ):
            with self.subTest(descripcion):
                Deposito.objects.all().delete()
                self.subir_banco((0, descripcion, "80"))
                self.assertEqual(self.propuestas(), [(ficha["id"], porque)])

    def test_por_el_puro_monto_solo_si_no_hay_otro_igual(self):
        ana = self.ficha()
        self.avisar(ana)
        self.subir_banco((0, "EFECTIVO", "80"), (0, "EFECTIVO", "90"))
        self.assertEqual(self.propuestas(), [(None, ""), (ana["id"], "monto")])
        self.subir_banco((0, "EFECTIVO", "80"), (0, "EFECTIVO", "80"))
        self.assertEqual(self.propuestas()[1:], [(None, "varias")] * 2)

    def test_un_alumno_de_nombre_muy_corto_no_se_lleva_los_ajenos(self):
        Alumno.objects.create(matricula="25059814", nombre="Li Wu")
        self.ficha(matricula="25059814")
        self.subir_banco((0, "EFECTIVO", "80"))
        self.assertEqual(self.propuestas(), [(None, "")])

    def test_si_no_cuadra_pide_por_que_se_acepta(self):
        ficha = self.ficha()
        self.subir_banco((0, "EFECTIVO", "75"))
        deposito = Deposito.objects.get()
        r = self.conciliar(deposito, ficha)
        self.assertEqual((r.status_code, list(r.data)), (400, ["motivo"]))
        r = self.conciliar(deposito, ficha, motivo="Trae los 5 en la mano")
        self.assertEqual(r.status_code, 200)
        pago = Pago.objects.get()
        self.assertEqual((pago.monto, pago.deposito), (Decimal("75.00"), deposito))

    def situaciones(self, ficha):
        """En qué listas de fichas sale, y qué dice su historial."""
        cliente = self.cliente(self.sec)
        listas = [
            estado
            for estado in ("por_rastrear", "validada", "conciliada")
            if cliente.get(RUTA, {"estado": estado, "q": ficha["referencia"]}).data[
                "count"
            ]
        ]
        ruta = f"/api/pagos/alumnos/{ficha['alumno']['matricula']}/pagos/"
        datos = cliente.get(ruta).data
        return listas, datos["total"], datos["conciliado"]

    def test_validar_no_concilia_y_lo_que_no_esta_en_el_banco_queda_aparte(self):
        ficha = self.ficha()
        self.confirmar(ficha, clave="TICKET-1")
        # Validada: su constancia se libera, pero no cuenta como conciliada.
        self.assertEqual(self.situaciones(ficha), (["validada"], "80.00", "0.00"))
        self.subir_banco((0, "OTRA COSA", "500"))
        estado = self.estado()
        self.assertEqual(estado["validado"], {"pagos": 1, "total": "80.00"})
        self.assertEqual(estado["conciliado"], {"pagos": 0, "total": "0.00"})
        self.assertEqual([p["id"] for p in estado["sin_conciliar"]], [ficha["id"]])

        self.subir_banco((0, "SPEI TICKET-1", "80"))
        self.assertEqual(self.situaciones(ficha), (["conciliada"], "80.00", "80.00"))
        estado = self.estado()
        self.assertEqual(estado["validado"], {"pagos": 0, "total": "0.00"})
        self.assertEqual(estado["conciliado"], {"pagos": 1, "total": "80.00"})
        self.assertEqual(estado["sin_conciliar"], [])

    def test_si_el_deposito_ya_estaba_al_validar_se_liga_por_su_folio(self):
        ficha = self.ficha()
        self.subir_banco((0, "SPEI BNET 777", "80"))
        self.confirmar(ficha, clave="BNET777")
        self.assertEqual(Deposito.objects.get().pago.ficha_id, ficha["id"])

    def test_lo_validado_se_propone_y_solo_se_concilia_con_el_mismo_monto(self):
        ficha = self.ficha()
        self.confirmar(ficha, clave="TICKET-1")
        self.subir_banco((0, "EFECTIVO", "80"), (0, "EFECTIVO TICKET-1", "95"))
        self.assertEqual(self.propuestas(), [(None, ""), (ficha["id"], "validado")])
        de_80, de_95 = Deposito.objects.order_by("monto")
        self.assertEqual(self.conciliar(de_95, ficha).status_code, 400)
        self.assertEqual(self.conciliar(de_80, ficha).status_code, 200)
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(self.situaciones(ficha)[0], ["conciliada"])

    def test_si_el_banco_lo_puso_otro_dia_se_propone_y_se_concilia(self):
        ficha = self.ficha()
        ayer = (HOY - timedelta(1)).isoformat()
        self.confirmar(ficha, clave="TICKET-1", fecha=ayer)
        self.subir_banco((0, "SPEI TICKET-1", "80"))
        self.assertEqual(self.propuestas(), [(ficha["id"], "folio")])
        # Aunque se vea solo el día del depósito, lo validado el día anterior se ofrece.
        hoy = HOY.isoformat()
        datos = self.estado(desde=hoy, hasta=hoy)
        self.assertEqual(datos["sin_conciliar"], [])
        self.assertEqual(datos["fichas"][0]["validado"], HOY - timedelta(1))
        r = self.conciliar(Deposito.objects.get(), ficha)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.estado(desde=hoy)["conciliado"]["pagos"], 1)

    def test_al_anular_el_deposito_vuelve_a_quedar_sin_dueno(self):
        ficha = self.ficha()
        self.subir_banco((0, "EFECTIVO", "80"))
        self.conciliar(Deposito.objects.get(), ficha)
        r = self.anular(ficha, Pago.objects.get().pk, self.admin)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.estado()["falta"]["pagos"], 1)
        r = self.conciliar(Deposito.objects.get(), ficha)
        self.assertEqual(r.status_code, 200)

    def conciliados(self, usuario=None, **periodo):
        return self.cliente(usuario or self.conta).get(DEPOSITOS, periodo)

    def test_un_ingreso_que_no_es_de_un_alumno_se_concilia_diciendo_que_fue(self):
        self.subir_banco((0, "TRASPASO RECTORIA", "5000"), (0, "EFECTIVO", "80"))
        ingreso = Deposito.objects.get(monto=5000)
        ruta = f"{DEPOSITOS}{ingreso.pk}/conciliar/"
        conta = self.cliente(self.conta)
        for datos in ({}, {"concepto": " "}, {"concepto": "A", "ficha": 1}):
            with self.subTest(datos):
                self.assertEqual(
                    conta.post(ruta, datos, format="json").status_code, 400
                )
        r = conta.post(ruta, {"concepto": "Apoyo de rectoría"}, format="json")
        self.assertEqual((r.status_code, r.data["ficha"]), (200, None))
        self.assertEqual(
            conta.post(ruta, {"concepto": "Otra"}, format="json").status_code, 400
        )

        self.assertFalse(Pago.objects.exists())  # no se cobró nada a un alumno
        self.assertEqual(self.estado()["conciliado"]["total"], "5000.00")
        fila = self.conciliados().data["results"][0]
        self.assertEqual(fila["concepto"], "Apoyo de rectoría")
        self.assertEqual(fila["conciliado_por"], "conta")
        antes = (HOY - timedelta(1)).isoformat()
        self.assertEqual(self.conciliados(hasta=antes).data["count"], 0)
        self.assertEqual(self.conciliados(self.sec).status_code, 403)

    def test_deshacer_la_conciliacion_no_quita_la_validacion(self):
        ficha = self.ficha()
        self.confirmar(ficha, clave="TICKET-1")
        self.subir_banco((0, "SPEI TICKET-1", "80"))
        fila = self.conciliados().data["results"][0]
        self.assertEqual(
            (fila["ficha"], fila["alumno"]), (ficha["id"], "Ana Peña Ruiz")
        )
        self.assertIsNone(fila["conciliado_por"])  # se ligó solo, por su folio
        ruta = f"{DEPOSITOS}{fila['id']}/deshacer/"
        self.assertEqual(self.cliente(self.sec).post(ruta).status_code, 403)
        self.assertEqual(self.cliente(self.conta).post(ruta).status_code, 200)
        self.assertEqual(self.situaciones(ficha), (["validada"], "80.00", "0.00"))
        self.assertEqual(self.estado()["falta"]["pagos"], 1)

    def hacer(self, que, deposito, usuario=None, **datos):
        ruta = f"{DEPOSITOS}{deposito.pk}/{que}/"
        return self.cliente(usuario or self.conta).post(ruta, datos, format="json")

    def test_sin_identificar_se_ve_siempre_y_sigue_buscando_a_su_dueno(self):
        self.subir_banco((60, "DEPOSITO 25059812", "80"), (0, "EFECTIVO", "90"))
        viejo = Deposito.objects.get(monto=80)
        r = self.hacer("apartar", viejo, como="sin_identificar", nota="Nadie sabe")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(Evento.objects.filter(accion="Apartó un depósito").exists())

        hoy = {"desde": HOY.isoformat(), "hasta": HOY.isoformat()}
        estado = self.estado(**hoy)
        self.assertEqual([d["monto"] for d in estado["por_conciliar"]], ["90.00"])
        (apartado,) = estado["sin_identificar"]  # aunque no sea de esas fechas
        self.assertEqual((apartado["id"], apartado["nota"]), (viejo.pk, "Nadie sabe"))
        # Todavía no tiene ficha, pero el depósito dice quién es.
        self.assertEqual(
            apartado["alumno"], {"matricula": "25059812", "nombre": "Ana Peña Ruiz"}
        )
        todo = self.estado()
        self.assertEqual(todo["falta"], {"pagos": 1, "total": "90.00"})
        self.assertEqual(todo["apartado"], {"pagos": 1, "total": "80.00"})

        # Le hacen su ficha después: se propone sola y se concilia como cualquiera.
        ficha = self.ficha()
        (apartado,) = self.estado(**hoy)["sin_identificar"]
        self.assertEqual(
            (apartado["propuesta"], apartado["porque"]), (ficha["id"], "matricula")
        )
        self.assertIsNone(apartado["alumno"])
        self.assertEqual(self.conciliar(viejo, ficha).status_code, 200)
        viejo.refresh_from_db()
        self.assertEqual((viejo.apartado, viejo.nota), ("", ""))
        self.assertEqual(self.estado()["sin_identificar"], [])

    def test_si_trae_dos_matriculas_no_se_dice_de_quien_es(self):
        self.subir_banco((0, "25059812 Y 25059813", "80"), (0, "FOLIO 999", "90"))
        alumnos = [d["alumno"] for d in self.estado()["por_conciliar"]]
        self.assertEqual(alumnos, [None, None])

    def test_lo_que_se_va_a_devolver_no_se_concilia_con_nadie(self):
        ficha = self.ficha()
        self.subir_banco((0, "SPEI TICKET-1", "80"))
        deposito = Deposito.objects.get()
        r = self.hacer("apartar", deposito, como="por_devolver")
        self.assertEqual((r.status_code, list(r.data)), (400, ["nota"]))
        self.assertEqual(self.hacer("apartar", deposito, como="otra").status_code, 400)
        r = self.hacer("apartar", deposito, como="por_devolver", nota="Pagó dos veces")
        self.assertEqual(r.status_code, 200)

        estado = self.estado()
        self.assertEqual((estado["por_conciliar"], estado["fichas"]), ([], []))
        self.assertEqual(estado["por_devolver"][0]["nota"], "Pagó dos veces")
        self.assertIn("por devolver", self.conciliar(deposito, ficha).data["detail"])
        self.confirmar(ficha, clave="TICKET-1")  # ni solo, por su folio
        deposito.refresh_from_db()
        self.assertIsNone(deposito.pago)
        # Siempre no: vuelve a buscar dueño.
        self.hacer("apartar", deposito, como="sin_identificar")
        self.assertEqual(self.conciliar(deposito, ficha).status_code, 200)
        r = self.hacer("apartar", deposito, como="sin_identificar")
        self.assertEqual(r.status_code, 400)  # ya se concilió

    def test_se_cierra_con_la_salida_del_banco_y_se_puede_deshacer(self):
        self.subir_banco(
            (5, "SPEI DE ANA", "80"), (5, "OTRO", "80"),
            (9, "ANTES", "", "80"), (1, "DEVOLUCION", "", "80"), (1, "X", "", "81"),
        )  # fmt: skip
        deposito, otro = Deposito.objects.order_by("pk")
        salidas = {s.descripcion: s for s in Salida.objects.all()}
        buena = salidas["DEVOLUCION"]
        r = self.hacer("devolver", deposito, salida=buena.pk)
        self.assertIn("Primero", r.data["detail"])
        for d in (deposito, otro):
            self.hacer("apartar", d, como="por_devolver", nota="A Ana, pagó de más")
        for d in self.estado()["por_devolver"]:
            self.assertEqual([s["id"] for s in d["salidas"]], [buena.pk])
        for nombre in ("ANTES", "X"):
            r = self.hacer("devolver", deposito, salida=salidas[nombre].pk)
            self.assertEqual(r.status_code, 400)
        r = self.hacer("devolver", deposito, self.caja, salida=buena.pk)
        self.assertEqual(r.status_code, 403)
        r = self.hacer("devolver", deposito, salida=buena.pk)
        self.assertEqual(r.status_code, 200, r.data)
        # Con una salida no se devuelven dos depósitos.
        r = self.hacer("devolver", otro, salida=buena.pk)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Pago.objects.exists())
        fila = self.conciliados().data["results"][0]
        self.assertEqual(
            (fila["apartado"], fila["nota"]), ("por_devolver", "A Ana, pagó de más")
        )

        self.assertEqual(self.hacer("deshacer", deposito).status_code, 200)
        buena.refresh_from_db()
        self.assertEqual((buena.devuelve, buena.conciliado), (None, None))
        self.assertEqual(len(self.estado()["por_devolver"]), 2)

    def test_vaciar_las_pruebas_borra_tambien_lo_devuelto(self):
        self.subir_banco((1, "A", "80"), (0, "B", "", "80"))
        deposito = Deposito.objects.get()
        self.hacer("apartar", deposito, como="por_devolver", nota="A Ana")
        r = self.hacer("devolver", deposito, salida=Salida.objects.get().pk)
        self.assertEqual(r.status_code, 200)
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Deposito.objects.exists() or Salida.objects.exists())

    def test_vaciar_las_pruebas_tambien_borra_los_depositos(self):
        self.subir_banco((0, "EFECTIVO", "80"))
        self.conciliar(Deposito.objects.get(), self.ficha())
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertEqual((Deposito.objects.count(), Pago.objects.count()), (0, 0))

    def test_quien_pago_tarde_sin_avisar_se_encuentra(self):
        ficha = self.ficha()
        vencio = timezone.now() - timedelta(days=5)
        Ficha.objects.update(vence=vencio, creada=vencio - timedelta(days=3))
        self.subir_banco((0, "EFECTIVO", "80"))
        self.assertEqual([f["id"] for f in self.estado()["fichas"]], [ficha["id"]])

    def test_va_por_periodo_y_el_archivo_malo_no_guarda_nada(self):
        self.subir_banco((40, "A", "80"), (0, "B", "90"))
        dia = (HOY - timedelta(40)).isoformat()
        datos = self.estado(desde=dia, hasta=dia)
        self.assertEqual(datos["banco"], {"pagos": 1, "total": "80.00"})
        self.assertEqual(datos["ultimo"], HOY)
        for contenido in (b"%PDF-1.7", b"nada"):
            r = self.subir_banco(contenido=contenido)
            self.assertEqual((r.status_code, list(r.data)), (400, ["archivo"]))
        r = self.cliente(self.conta).post(CONCILIACION, {})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Deposito.objects.count(), 2)

    def test_conciliacion_manual_depositos_y_directa(self):
        # Permisos: caja y secretaria reciben 403
        for u in (self.caja, self.sec):
            c = self.cliente(u)
            self.assertEqual(
                c.post(
                    DEPOSITOS,
                    {"fecha": str(HOY), "monto": "80.00", "descripcion": "M"},
                    format="json",
                ).status_code,
                403,
            )
            self.assertEqual(
                c.post(f"{DEPOSITOS}conciliar-manual/", {"ficha": 1}).status_code, 403
            )

        # Registrar depósito manual -> aparece con manual=True -> se concilia ->
        # no se puede eliminar conciliado; deshacer deja libre -> se puede eliminar.
        r_reg = self.cliente(self.conta).post(
            DEPOSITOS,
            {"fecha": str(HOY), "monto": "80.00", "descripcion": "SPEI MANUAL 1"},
            format="json",
        )
        self.assertEqual(r_reg.status_code, 201, r_reg.data)
        self.assertTrue(r_reg.data["manual"])
        dep_id = r_reg.data["id"]

        est = self.estado()
        self.assertTrue(est["por_conciliar"][0]["manual"])
        ficha_libre = self.ficha()
        self.assertEqual(
            self.conciliar(Deposito.objects.get(pk=dep_id), ficha_libre).status_code,
            200,
        )
        self.assertEqual(
            self.cliente(self.conta).delete(f"{DEPOSITOS}{dep_id}/").status_code, 400
        )
        self.assertEqual(
            self.cliente(self.conta).post(f"{DEPOSITOS}{dep_id}/deshacer/").status_code,
            200,
        )
        self.assertEqual(
            self.cliente(self.conta).delete(f"{DEPOSITOS}{dep_id}/").status_code, 204
        )
        self.assertFalse(Deposito.objects.filter(pk=dep_id).exists())

        # No se puede eliminar un depósito venido del banco
        self.assertEqual(self.subir_banco((0, "BANCO REAL", "80")).status_code, 200)
        real = Deposito.objects.get()
        self.assertEqual(
            self.cliente(self.conta).delete(f"{DEPOSITOS}{real.pk}/").status_code, 400
        )
        real.delete()

        # Conciliación manual directa: rechaza ficha no validada
        ficha2 = self.ficha()
        r_no_val = self.cliente(self.conta).post(
            f"{DEPOSITOS}conciliar-manual/", {"ficha": ficha2["id"]}, format="json"
        )
        self.assertEqual(r_no_val.status_code, 400)

        # Validar y conciliar directo
        self.confirmar(ficha2, clave="FOLIO-M1")
        r_dir = self.cliente(self.conta).post(
            f"{DEPOSITOS}conciliar-manual/",
            {"ficha": ficha2["id"], "fecha": str(HOY), "descripcion": "Visto en banca"},
            format="json",
        )
        self.assertEqual(r_dir.status_code, 201, r_dir.data)
        self.assertTrue(r_dir.data["manual"])
        dir_id = r_dir.data["id"]
        self.assertNotIn(
            ficha2["id"], [f["id"] for f in self.estado()["sin_conciliar"]]
        )

        # Rechaza conciliar dos veces
        self.assertEqual(
            self.cliente(self.conta)
            .post(
                f"{DEPOSITOS}conciliar-manual/", {"ficha": ficha2["id"]}, format="json"
            )
            .status_code,
            400,
        )

        # Deshacer elimina el depósito manual-directo y regresa a sin_conciliar
        r_des = self.cliente(self.conta).post(f"{DEPOSITOS}{dir_id}/deshacer/")
        self.assertEqual(r_des.status_code, 200)
        self.assertTrue(r_des.data.get("eliminado"))
        self.assertFalse(Deposito.objects.filter(pk=dir_id).exists())
        self.assertCountEqual(
            [f["id"] for f in self.estado()["sin_conciliar"]],
            [ficha_libre["id"], ficha2["id"]],
        )

        # Dos manuales, borra el 1º y sube CSV: no choca en orden ni duplica.
        m1 = (
            self.cliente(self.conta)
            .post(
                DEPOSITOS,
                {"fecha": str(HOY), "monto": "80.00", "descripcion": "UNO"},
                format="json",
            )
            .data["id"]
        )
        self.cliente(self.conta).post(
            DEPOSITOS,
            {"fecha": str(HOY), "monto": "80.00", "descripcion": "DOS"},
            format="json",
        )
        self.cliente(self.conta).delete(f"{DEPOSITOS}{m1}/")
        self.assertEqual(self.subir_banco((0, "DOS", "80")).status_code, 200)
        self.assertEqual(Deposito.objects.filter(fecha=HOY, monto=80).count(), 1)
        self.assertEqual(
            self.subir_banco((0, "DOS", "80"), (0, "TRES", "80")).status_code, 200
        )
        self.assertEqual(Deposito.objects.filter(fecha=HOY, monto=80).count(), 2)

        # anular_pago también borra el depósito manual-directo
        ficha3 = self.ficha()
        pago3 = self.confirmar(ficha3, clave="FOLIO-M3").data["pagos"][0]["id"]
        r_dir3 = self.cliente(self.conta).post(
            f"{DEPOSITOS}conciliar-manual/", {"ficha": ficha3["id"]}, format="json"
        )
        self.assertEqual(r_dir3.status_code, 201)
        self.assertEqual(self.anular(ficha3, pago3, self.admin).status_code, 200)
        self.assertFalse(Deposito.objects.filter(pk=r_dir3.data["id"]).exists())
