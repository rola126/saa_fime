"""Con la matrícula ya registrada sus datos no se cambian al emitir; vacaciones."""

from datetime import date, timedelta
from importlib import import_module

from django.apps import apps
from django.utils import timezone

from constancias.models import (
    Alumno,
    CampoTipo,
    Carrera,
    Documento,
    PeriodoVacacional,
    PlanEstudios,
)
from constancias.periodos import texto_vacaciones
from constancias.tests.test_gestion import GestionBase
from constancias.tests.test_padron import SinLimites

T = CampoTipo.Tipo
M19 = import_module("constancias.migrations.0019_periodos_vacacionales")
CAMPOS = [
    ("semestre", "Semestre", T.SEMESTRE, "", True),
    ("situacion", "Situación", T.ELECCION, "regular\nirregular", True),
    ("periodos_vacacionales", "Vacaciones", T.VACACIONES, "", False),
]


class Base(SinLimites, GestionBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.tipo.lleva_pago = False
        cls.tipo.save()
        for orden, (clave, etiqueta, tipo, opciones, requerido) in enumerate(CAMPOS):
            CampoTipo.objects.create(
                tipo_documento=cls.tipo, clave=clave, etiqueta=etiqueta, tipo=tipo,
                opciones=opciones, requerido=requerido, orden=orden,
            )  # fmt: skip
        otra = Carrera.objects.create(nombre="OTRA")
        PlanEstudios.objects.create(carrera=otra, clave="X1", duracion_semestres=6)

    def pedir(self, campos=None, **alumno):
        cuerpo = {
            "alumno": {
                "matricula": "1234567",
                "nombre": "ANA LOPEZ",
                "carrera": "IMTC",
                "plan": "A34",
                **alumno,
            },
            "tipo": self.tipo.pk,
            "campos": {"semestre": "3", "situacion": "regular"}
            if campos is None
            else campos,
        }
        return self.cliente(self.sec1).post("/api/documentos/", cuerpo, format="json")

    def registrar(self, **datos):
        base = {"matricula": "1234567", "nombre": "ANA LOPEZ", "carrera": "IMTC"}
        return Alumno.objects.create(**{**base, "plan": "A34", **datos})

    def datos_emitidos(self, respuesta):
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        return Documento.objects.get(folio=respuesta.data["folio"]).datos


class DatosRegistradosTest(Base):
    def test_nombre_carrera_y_plan_registrados_no_se_cambian(self):
        self.registrar()
        for cambio, clave in (
            ({"nombre": "ANA LOPES"}, "nombre"),
            ({"carrera": "OTRA", "plan": "X1"}, "carrera"),
        ):
            r = self.pedir(**cambio)
            self.assertEqual(r.status_code, 400, cambio)
            self.assertIn("solo el administrador", r.data["alumno"][clave])
        self.assertEqual(Documento.objects.count(), 0)
        self.assertEqual(Alumno.objects.get().nombre, "ANA LOPEZ")

    def test_el_mismo_nombre_con_otras_mayusculas_si_vale(self):
        self.registrar()
        datos = self.datos_emitidos(self.pedir(nombre="  ana   lopez "))
        self.assertEqual(datos["nombre"], "ANA LOPEZ")

    def test_una_carrera_que_ya_no_existe_se_vuelve_a_elegir(self):
        self.registrar(carrera="NOMBRE VIEJO")
        self.assertEqual(self.pedir().status_code, 201)

    def test_semestre_y_situacion_salen_del_padron(self):
        self.registrar(semestre=5, estatus="AI")
        datos = self.datos_emitidos(self.pedir(campos={}))
        self.assertEqual((datos["semestre"], datos["situacion"]), ("5", "irregular"))
        r = self.pedir(campos={"semestre": "6", "situacion": "regular"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(r.data["campos"]), {"semestre", "situacion"})

    def test_sin_dato_en_el_padron_se_captura(self):
        self.registrar(estatus="NI")  # nuevo ingreso: ni regular ni irregular
        datos = self.datos_emitidos(self.pedir())
        self.assertEqual((datos["semestre"], datos["situacion"]), ("3", "regular"))

    def test_semestre_del_padron_que_no_cabe_en_el_plan(self):
        self.registrar(semestre=10)
        r = self.pedir(campos={"situacion": "regular"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("pide al administrador", r.data["campos"]["semestre"])


class VacacionesTest(Base):
    def periodo(self, desde, hasta, validado=True):
        hoy = timezone.localdate()
        return PeriodoVacacional.objects.create(
            inicio=hoy + timedelta(days=desde),
            fin=hoy + timedelta(days=hasta),
            validado=validado,
        )

    def texto(self):
        return self.cliente(self.sec1).get("/api/vacaciones/").data["texto"]

    def test_salen_todos_los_validados_del_semestre(self):
        for inicio, fin, validado in (
            ("2026-12-21", "2027-01-05", True),  # diciembre: agosto – diciembre 2026
            ("2027-03-22", "2027-04-02", True),
            ("2027-05-03", "2027-05-07", False),
            ("2027-07-05", "2027-07-30", True),  # julio cuenta con enero – junio
        ):
            PeriodoVacacional.objects.create(
                inicio=date.fromisoformat(inicio),
                fin=date.fromisoformat(fin),
                validado=validado,
            )
        dos = "del 22 de marzo al 2 de abril de 2027 y del 5 al 30 de julio de 2027"
        self.assertEqual(texto_vacaciones(date(2027, 1, 4)), dos)
        self.assertEqual(texto_vacaciones(date(2027, 6, 30)), dos)  # una ya pasó
        self.assertEqual(
            texto_vacaciones(date(2026, 9, 1)),
            "del 21 de diciembre de 2026 al 5 de enero de 2027",
        )
        self.assertEqual(texto_vacaciones(date(2027, 9, 1)), "")

    def test_al_emitir_solo_cuentan_los_validados_y_se_ignora_lo_enviado(self):
        pendiente = self.periodo(0, 5, validado=False)
        enviado = {"periodos_vacacionales": "lo que yo quiera"}
        campos = {"semestre": "3", "situacion": "regular", **enviado}
        self.assertNotIn(
            "periodos_vacacionales", self.datos_emitidos(self.pedir(campos))
        )
        self.assertEqual(self.texto(), "")

        pendiente.validado = True
        pendiente.save()
        datos = self.datos_emitidos(self.pedir(campos))
        self.assertEqual(datos["periodos_vacacionales"], self.texto())
        self.assertTrue(datos["periodos_vacacionales"])

    def test_el_administrador_agrega_valida_y_borra(self):
        nuevo = {"inicio": "2026-12-20", "fin": "2027-01-04"}
        r = self.api("post", "/vacaciones/", nuevo)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertFalse(r.data["validado"])
        self.assertEqual(
            r.data["texto"], "del 20 de diciembre de 2026 al 4 de enero de 2027"
        )
        ruta = f"/vacaciones/{r.data['id']}/"
        self.assertTrue(self.api("patch", ruta, {"validado": True}).data["validado"])
        self.assertEqual(self.api("delete", ruta).status_code, 204)

    def test_fechas_al_reves_o_encimadas(self):
        self.api("post", "/vacaciones/", {"inicio": "2026-07-01", "fin": "2026-07-31"})
        for mal in (
            {"inicio": "2026-09-10", "fin": "2026-09-01"},
            {"inicio": "2026-07-31", "fin": "2026-08-05"},
        ):
            r = self.api("post", "/vacaciones/", mal)
            self.assertEqual(r.status_code, 400, mal)
            self.assertIn("fin", r.data)
        self.assertEqual(PeriodoVacacional.objects.count(), 1)

    def test_una_secretaria_no_los_toca(self):
        r = self.api("post", "/vacaciones/", {}, usuario=self.sec1)
        self.assertEqual(r.status_code, 403)

    def test_la_migracion_convierte_el_campo_escrito_a_mano_y_revierte(self):
        campo = self.tipo.campos.get(clave="periodos_vacacionales")
        campo.tipo, campo.etiqueta = T.TEXTO, M19.ETIQUETAS[0]
        campo.save()
        M19.automatico(apps, None)
        campo.refresh_from_db()
        self.assertEqual((campo.tipo, campo.etiqueta), (T.VACACIONES, M19.ETIQUETAS[1]))
        M19.volver_a_capturar(apps, None)
        campo.refresh_from_db()
        self.assertEqual((campo.tipo, campo.etiqueta), (T.TEXTO, M19.ETIQUETAS[0]))
