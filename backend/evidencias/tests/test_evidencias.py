"""Las evidencias de los PTC y qué le falta a cada quien."""

import io
import zipfile
from datetime import date
from io import StringIO
from unittest import mock

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from capacitacion.models import RegistroCapacitacion
from constancias.models import Carrera, Empleado, Permisos, PlanEstudios
from evidencias.convocatorias import CONVOCATORIAS, Papel, Requisito, como_va
from evidencias.models import AREAS, Evidencia, Ptc, Tipo
from horarios.models import Grupo, HoraPlaneada, Materia, Planeacion, PlazoDePlaneacion

RUTA = "/api/evidencias/"
PDF = b"%PDF-1.4 de prueba"
HOY = date(2027, 3, 1)


def en(dia: date):
    """Como si ese fuera el día de hoy."""
    return mock.patch("django.utils.timezone.localdate", return_value=dia)


class ReglasTest(SimpleTestCase):
    """Cuándo cuenta un papel y cuándo se junta un requisito."""

    def setUp(self):
        hoy = en(HOY)
        hoy.start()
        self.addCleanup(hoy.stop)

    def va(self, clave, *papeles, materias=0):
        [c] = [c for c in como_va(list(papeles), materias) if c["clave"] == clave]
        return {r["que"]: r for r in c["requisitos"]}

    def test_cada_tipo_sale_una_vez_en_la_lista_y_lo_que_se_pide_existe(self):
        en_lista = [t for _, tipos in AREAS for t in tipos]
        self.assertCountEqual(en_lista, list(Tipo))
        for c in CONVOCATORIAS:
            for r in c.requisitos:
                self.assertTrue(set(r.tipos) <= set(Tipo), r.que)

    def test_solo_cuentan_los_tres_anios_anteriores(self):
        que = "Un producto publicado"
        for anio, estado in ((2023, "falta"), (2024, "listo"), (2026, "listo")):
            articulo = Papel(Tipo.ARTICULO, "A", date(anio, 6, 1))
            self.assertEqual(self.va("perfil", articulo)[que]["estado"], estado)
        self.assertEqual(self.va("perfil")[que]["estado"], "falta")

    def test_la_gestion_debe_seguir_o_haber_terminado_el_anio_anterior(self):
        for termino, estado in (
            (None, "listo"),
            (date(2026, 1, 5), "listo"),
            (date(2025, 12, 1), "falta"),
        ):
            comite = Papel(Tipo.COLEGIADO, "C", date(2025, 2, 1), termino)
            self.assertEqual(
                self.va("perfil", comite)["Gestión o vinculación"]["estado"], estado
            )

    def test_las_horas_se_cuentan_por_anio_y_desde_que_es_ptc(self):
        que = "Horas frente a grupo de los tres años anteriores"
        dos = Papel(Tipo.HORAS, "H", date(2024, 1, 15), date(2025, 12, 1))
        repetida = Papel(Tipo.HORAS, "H2", date(2025, 1, 15), date(2025, 6, 1))
        va = self.va("perfil", dos, repetida)[que]
        self.assertEqual((va["lleva"], va["cuantas"], va["estado"]), (2, 3, "falta"))
        sigue = Papel(Tipo.HORAS, "H", date(2024, 1, 15))
        self.assertEqual(self.va("perfil", sigue)[que]["estado"], "listo")
        # Con dos años de PTC se le piden dos.
        nuevo = Papel(Tipo.NOMBRAMIENTO, "N", date(2025, 1, 1))
        reciente = Papel(Tipo.HORAS, "H", date(2025, 1, 15), date(2026, 12, 1))
        va = self.va("perfil", nuevo, reciente)[que]
        self.assertEqual((va["cuantas"], va["estado"]), (2, "listo"))

    def test_en_el_snii_un_libro_vale_cuatro_y_un_informe_medio(self):
        libro = Papel(Tipo.LIBRO, "L", date(2015, 1, 1))
        informes = [Papel(Tipo.INFORME, f"I{n}", date(2020, 1, n)) for n in (1, 2, 3)]
        va = self.va("nivel1", libro, *informes)["Producción"]
        self.assertEqual((va["lleva"], va["cuantas"]), (5.5, 10))
        self.assertEqual(self.va("candidatura", libro)["Producción"]["estado"], "listo")

    def test_se_pide_el_syllabus_de_todas_sus_materias(self):
        que = "Syllabus de tus materias de este año"
        una = Papel(Tipo.PLANEACION, "Cálculo", date(2027, 1, 1))
        self.assertEqual(self.va("perfil", una, materias=2)[que]["estado"], "falta")
        self.assertEqual(self.va("perfil", una, materias=1)[que]["estado"], "listo")

    def test_lo_de_un_anio_que_no_empieza_se_espera_y_no_se_cuenta(self):
        with en(date(2026, 12, 27)):
            [perfil, *_] = como_va([], 0)
        self.assertEqual(perfil["anio"], 2027)
        estados = {r["que"]: r["estado"] for r in perfil["requisitos"]}
        self.assertEqual(estados["Horas frente a grupo de este año"], "espera")
        self.assertEqual(perfil["faltan"], 7)

    def test_lo_que_solo_da_puntos_no_se_cuenta_como_faltante(self):
        va = self.va("estimulo")
        self.assertEqual(va["Investigación"]["estado"], "suma")
        [estimulo] = [c for c in como_va([], 0) if c["clave"] == "estimulo"]
        self.assertEqual(estimulo["faltan"], 4)

    def test_un_requisito_por_anio_dice_de_cuales(self):
        for c in CONVOCATORIAS:
            for r in c.requisitos:
                self.assertIsInstance(r, Requisito)
                self.assertFalse(r.por_anio and not r.abarca, r.que)


class EvidenciasTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ana = Empleado.objects.create(expediente="1", nombre="ANA PRUEBA")
        cls.beto = Empleado.objects.create(expediente="2", nombre="BETO PRUEBA")
        cls.otro = Empleado.objects.create(expediente="3", nombre="OTRO PRUEBA")
        for empleado in (cls.ana, cls.beto):
            Ptc.objects.create(empleado=empleado)
        cls.cuentas = {}
        for expediente in ("1", "2", "3", "vinculacion"):
            cuenta = User.objects.create_user(expediente, password="x")
            Permisos.objects.create(
                usuario=cuenta,
                usa_evidencias=True,
                ve_evidencias=expediente == "vinculacion",
            )
            cls.cuentas[expediente] = cuenta

    def setUp(self):
        hoy = en(HOY)
        hoy.start()
        self.addCleanup(hoy.stop)

    def cliente(self, quien="1"):
        cliente = APIClient()
        cliente.force_authenticate(self.cuentas[quien])
        return cliente

    def subir(self, quien="1", contenido=PDF, **datos):
        datos = {
            "tipo": "articulo",
            "nombre": "Mi artículo",
            "fecha": "2026-05-01",
            "archivo": SimpleUploadedFile("a.pdf", contenido),
            **datos,
        }
        return self.cliente(quien).post(f"{RUTA}mio/", datos)

    def test_sube_abre_cambia_y_quita_la_suya(self):
        r = self.subir()
        self.assertEqual(r.status_code, 201, r.data)
        ruta = f"{RUTA}{r.data['id']}/"
        self.assertEqual(self.cliente().get(ruta).content, PDF)
        suyo = self.cliente().get(f"{RUTA}mio/").data
        self.assertEqual([e["nombre"] for e in suyo["evidencias"]], ["Mi artículo"])
        r = self.cliente().patch(ruta, {"nombre": "Otro"}, format="json")
        self.assertEqual(r.data["nombre"], "Otro")
        self.assertEqual(self.cliente().delete(ruta).status_code, 204)
        self.assertFalse(Evidencia.objects.exists())

    def test_revisa_el_archivo_y_las_fechas(self):
        for datos, campo in (
            ({"contenido": b"no es pdf"}, "archivo"),
            ({"fecha": "2027-03-02"}, "fecha"),
            ({"tipo": "otro"}, "tipo"),
            ({"tipo": "tesis", "termino": "2026-04-01"}, "termino"),
        ):
            r = self.subir(**datos)
            self.assertEqual((r.status_code, list(r.data)), (400, [campo]))
        # En lo que no dura, el día en que terminó no se guarda.
        self.subir(termino="2026-12-01")
        self.assertIsNone(Evidencia.objects.get().termino)

    def test_hay_un_tope(self):
        with mock.patch("evidencias.views.MAXIMO", 1):
            self.assertEqual(self.subir().status_code, 201)
            self.assertEqual(self.subir().status_code, 400)
            self.assertEqual(self.subir("2").status_code, 201)

    def test_la_abre_vinculacion_pero_solo_la_cambia_su_docente(self):
        ruta = f"{RUTA}{self.subir().data['id']}/"
        for quien, abre in (("vinculacion", 200), ("2", 404), ("3", 404)):
            cliente = self.cliente(quien)
            self.assertEqual(cliente.get(ruta).status_code, abre)
            r = cliente.patch(ruta, {"nombre": "X"}, format="json")
            self.assertEqual(r.status_code, 404)
            self.assertEqual(cliente.delete(ruta).status_code, 404)

    def test_quien_no_es_ptc_no_sube_y_nadie_ve_lo_de_otro_sin_permiso(self):
        self.assertEqual(self.subir("3").status_code, 404)
        self.assertEqual(self.cliente("3").get(f"{RUTA}mio/").data, {"id": None})
        ajeno = f"{RUTA}mio/?empleado={self.beto.pk}"
        carpeta = f"{RUTA}carpeta/perfil/?empleado={self.beto.pk}"
        for quien, codigo in (("1", 403), ("vinculacion", 200)):
            self.assertEqual(self.cliente(quien).get(ajeno).status_code, codigo)
            self.assertEqual(self.cliente(quien).get(carpeta).status_code, codigo)
        for ruta in ("todos/", "ptc/"):
            self.assertEqual(self.cliente().get(RUTA + ruta).status_code, 403)
        for raro in ("x", "-1", "9" * 40, str(self.otro.pk)):
            r = self.cliente("vinculacion").get(f"{RUTA}mio/?empleado={raro}")
            self.assertEqual(r.status_code, 404)

    def test_vinculacion_ve_a_quien_le_falta_cada_cosa(self):
        self.subir()
        datos = self.cliente("vinculacion").get(f"{RUTA}todos/").data
        perfil = datos["convocatorias"][0]
        [producto] = [
            r for r in perfil["requisitos"] if r["que"] == "Un producto publicado"
        ]
        self.assertEqual([p["nombre"] for p in producto["sin_el"]], ["BETO PRUEBA"])
        ana, beto = datos["ptc"]
        self.assertEqual((ana["evidencias"], beto["evidencias"]), (1, 0))
        self.assertEqual(ana["faltan"]["perfil"] + 1, beto["faltan"]["perfil"])

    def test_vinculacion_dice_quienes_son_ptc_y_al_quitarlo_se_conserva_lo_suyo(self):
        self.subir()
        cliente = self.cliente("vinculacion")
        for empleado, va in ((self.otro, True), (self.otro, True), (self.ana, False)):
            datos = {"empleado": empleado.pk, "va": va}
            r = cliente.post(f"{RUTA}ptc/", datos, format="json")
        son = [e["nombre"] for e in r.data if e["ptc"]]
        self.assertEqual(son, ["BETO PRUEBA", "OTRO PRUEBA"])
        self.assertTrue(Evidencia.objects.exists())

    def test_su_planeacion_terminada_y_sus_cursos_cuentan_solos(self):
        carrera = Carrera.objects.create(nombre="Mecatrónica", siglas="IMTC")
        plan = PlanEstudios.objects.create(
            carrera=carrera, clave="A34", duracion_semestres=9
        )
        materia = Materia.objects.create(
            plan=plan, clave="A1", nombre="Cálculo", semestre=1, horas_teoria=1,
            horas_practica=0,
        )  # fmt: skip
        grupo = Grupo.objects.create(
            periodo="2027-1", plan=plan, semestre=1, nombre="A"
        )
        grupo.clases.create(materia=materia, docente=self.ana)
        PlazoDePlaneacion.objects.create(periodo="2027-1", hasta=HOY, semanas=1)
        planeacion = Planeacion.objects.create(
            docente=self.ana,
            periodo="2027-1",
            materia=materia,
            objetivo="x",
            metodologia="x",
            recursos="x",
            evaluacion=[{"que": "Proyecto", "porciento": 100}],
        )
        curso = RegistroCapacitacion.objects.create(
            empleado=self.ana,
            nombre="Didáctica",
            fecha=date(2026, 2, 1),
            registrado_por=self.cuentas["vinculacion"],
        )

        def tiene():
            suyo = self.cliente().get(f"{RUTA}mio/").data["evidencias"]
            return [(e["id"], e["nombre"], e["de"]) for e in suyo]

        self.assertEqual(tiene(), [])  # a medias, o sin su constancia, no
        HoraPlaneada.objects.create(
            planeacion=planeacion,
            numero=1,
            **dict.fromkeys(
                ("tema", "objetivo", "metodologia", "evaluacion", "recursos"), "x"
            ),
        )
        curso.constancia_pdf = PDF
        curso.save()
        self.assertEqual(
            tiene(),
            [(None, "Cálculo", "Planeación"), (None, "Didáctica", "Capacitación")],
        )
        nombres = self.carpeta().namelist()
        self.assertTrue(any("Syllabus" in n and "Cálculo" in n for n in nombres))
        self.assertTrue(any("Didáctica" in n for n in nombres))

    def carpeta(self, clave="perfil"):
        r = self.cliente().get(f"{RUTA}carpeta/{clave}/")
        self.assertEqual(r.status_code, 200)
        return zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content)))

    def test_la_carpeta_trae_cada_papel_una_vez_y_su_indice(self):
        self.subir(nombre="../../=Mi artículo: ñ?")
        self.subir(tipo="tesis", nombre="Una tesis", fecha="2015-01-01")
        carpeta = self.carpeta("nivel1")
        pdf = [n for n in carpeta.namelist() if n.endswith(".pdf")]
        self.assertEqual(
            pdf,
            [
                "03 Producción/01 2026 Mi artículo ñ.pdf",
                "05 Trabajo de titulación/01 2015 Una tesis.pdf",
            ],
        )
        self.assertEqual(carpeta.read(pdf[0]), PDF)
        hoja = openpyxl.load_workbook(io.BytesIO(carpeta.read("indice.xlsx"))).active
        filas = list(hoja.iter_rows(min_row=2, values_only=True))
        self.assertEqual(filas[0], ("Doctorado", 0, 1, None))
        self.assertEqual(filas[2][:3], ("Producción", 1, 10))
        self.assertEqual(self.cliente().get(f"{RUTA}carpeta/otra/").status_code, 404)

    def test_vaciar_quita_las_evidencias_y_deja_quienes_son_ptc(self):
        self.subir()
        call_command("vaciar_documentos", "--confirmar", stdout=StringIO())
        self.assertFalse(Evidencia.objects.exists())
        self.assertEqual(Ptc.objects.count(), 2)
