"""Pruebas del módulo Atención: permisos, flujo, SLA, buscador, ARCO y limpieza."""

import io
from datetime import timedelta

import openpyxl
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import EstadoModulo
from atencion.models import Caso, RespuestaCaso
from constancias.models import Alumno, Permisos
from privacidad.expediente import en_excel
from solicitudes import acceso as portal_acceso


class AtencionTest(TestCase):
    """Ciclo completo de dudas, quejas y sugerencias con folio AT-XXXX."""

    @classmethod
    def setUpTestData(cls):
        call_command("cargar_inicial", stdout=io.StringIO())
        cls.lector = User.objects.create_user("lector", password="x")
        Permisos.objects.create(usuario=cls.lector, usa_atencion=True)
        cls.agente = User.objects.create_user(
            "agente", password="x", first_name="Sofía", last_name="Mora"
        )
        Permisos.objects.create(
            usuario=cls.agente, usa_atencion=True, atiende_atencion=True
        )
        cls.alumno = Alumno.objects.create(
            matricula="25059812",
            nombre="ANA PEÑA RUIZ",
            carrera="Ingeniería en Sistemas Computacionales",
            plan="A14",
            semestre="3",
            estado="activo",
        )
        portal_acceso.guardar_contrasena(cls.alumno, "ClaveSegura-2026!")

    def setUp(self):
        EstadoModulo.objects.update_or_create(
            clave="atencion", defaults={"activo": True}
        )
        EstadoModulo.objects.update_or_create(
            clave="solicitudes", defaults={"activo": True}
        )

    def _staff(self, usuario) -> APIClient:
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def _portal(self) -> APIClient:
        cliente = APIClient()
        r = cliente.post(
            "/api/portal/entrar/",
            {"matricula": self.alumno.matricula, "contrasena": "ClaveSegura-2026!"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        return cliente

    def test_modulo_apagado_bloquea_personal_y_portal(self):
        EstadoModulo.objects.update_or_create(
            clave="atencion", defaults={"activo": False}
        )
        self.assertEqual(
            self._staff(self.agente).get("/api/atencion/casos/").status_code, 403
        )
        r_portal = self._portal().post(
            "/api/atencion/mis-casos/",
            {
                "tipo": "duda",
                "categoria": "tramites",
                "asunto": "Horario",
                "mensaje": "¿A qué hora abren?",
            },
            format="json",
        )
        self.assertEqual(r_portal.status_code, 404)

    def test_flujo_completo_permisos_buscador_expediente_arco_y_vaciar(self):
        portal = self._portal()
        r = portal.post(
            "/api/atencion/mis-casos/",
            {
                "tipo": "queja",
                "categoria": "tramites",
                "asunto": "Demora en constancia",
                "mensaje": "Llevo tres días esperando.",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        caso = Caso.objects.get(alumno=self.alumno)
        self.assertTrue(caso.folio.startswith("AT-"))

        # Solo lectura no puede atender, responder ni cerrar.
        lector = self._staff(self.lector)
        self.assertEqual(lector.get("/api/atencion/casos/").status_code, 200)
        self.assertEqual(lector.get(f"/api/atencion/casos/{caso.id}/").status_code, 200)
        self.assertEqual(lector.get("/api/atencion/casos/resumen/").status_code, 200)
        self.assertEqual(lector.get("/api/atencion/casos/personas/").status_code, 200)
        self.assertEqual(
            lector.post(
                f"/api/atencion/casos/{caso.id}/atender/",
                {"asignado_a": self.agente.id},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            lector.post(
                f"/api/atencion/casos/{caso.id}/responder/",
                {"mensaje": "Hola"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            lector.post(
                f"/api/atencion/casos/{caso.id}/cerrar/", {}, format="json"
            ).status_code,
            403,
        )

        # Quien atiende asigna, responde y el alumno replica.
        agente = self._staff(self.agente)
        r_asig = agente.post(
            f"/api/atencion/casos/{caso.id}/atender/",
            {"asignado_a": self.agente.id},
            format="json",
        )
        self.assertEqual(r_asig.status_code, 200)
        self.assertEqual(r_asig.json()["estado"], "en_atencion")

        r_resp = agente.post(
            f"/api/atencion/casos/{caso.id}/responder/",
            {"mensaje": "Ya la estamos firmando hoy."},
            format="json",
        )
        self.assertEqual(r_resp.status_code, 200)
        self.assertEqual(r_resp.json()["estado"], "respondida")
        self.assertIsNotNone(r_resp.json()["respondido"])

        r_alu = portal.post(
            f"/api/atencion/mis-casos/{caso.id}/responder/",
            {"mensaje": "¿A qué hora paso?"},
            format="json",
        )
        self.assertEqual(r_alu.status_code, 200)
        caso.refresh_from_db()
        self.assertEqual(caso.estado, "en_atencion")

        # Resumen refleja abiertos, vencidos, respondidos, promedio y categoría.
        Caso.objects.filter(pk=caso.pk).update(
            limite=timezone.localdate() - timedelta(days=2)
        )
        resumen = agente.get("/api/atencion/casos/resumen/").json()
        self.assertEqual(resumen["abiertos"], 1)
        self.assertEqual(resumen["vencidos"], 1)
        self.assertEqual(resumen["respondidos"], 1)
        self.assertIsNotNone(resumen["dias_promedio"])
        self.assertEqual(resumen["por_categoria"]["tramites"], 1)

        # Buscador universal y expediente 360°.
        buscar = agente.get(f"/api/buscar/?q={caso.folio}").json()["resultados"]
        self.assertTrue(any(item["grupo"] == "Atención" for item in buscar))
        exp = agente.get(f"/api/expediente/{self.alumno.matricula}/").json()
        self.assertEqual(len(exp["atencion"]), 1)

        # Excel ARCO incluye la hoja Atención.
        libro = openpyxl.load_workbook(io.BytesIO(en_excel(self.alumno).content))
        self.assertIn("Atención", libro.sheetnames)
        self.assertEqual(libro["Atención"]["E2"].value, "Demora en constancia")

        # Al cerrar, el alumno ya no puede replicar.
        r_cerrar = agente.post(
            f"/api/atencion/casos/{caso.id}/cerrar/", {}, format="json"
        )
        self.assertEqual(r_cerrar.status_code, 200)
        self.assertEqual(r_cerrar.json()["estado"], "cerrada")
        self.assertEqual(
            portal.post(
                f"/api/atencion/mis-casos/{caso.id}/responder/",
                {"mensaje": "Gracias"},
                format="json",
            ).status_code,
            400,
        )

        # vaciar_documentos limpia RespuestaCaso y Caso antes de Alumno.
        call_command("vaciar_documentos", "--confirmar", stdout=io.StringIO())
        self.assertEqual(Caso.objects.count(), 0)
        self.assertEqual(RespuestaCaso.objects.count(), 0)

    def test_maximo_cinco_casos_abiertos(self):
        portal = self._portal()
        for i in range(5):
            r = portal.post(
                "/api/atencion/mis-casos/",
                {
                    "tipo": "duda",
                    "categoria": "otro",
                    "asunto": f"Duda {i}",
                    "mensaje": "Detalle",
                },
                format="json",
            )
            self.assertEqual(r.status_code, 200)
        r_extra = portal.post(
            "/api/atencion/mis-casos/",
            {
                "tipo": "duda",
                "categoria": "otro",
                "asunto": "Sexta",
                "mensaje": "Detalle",
            },
            format="json",
        )
        self.assertEqual(r_extra.status_code, 400)
