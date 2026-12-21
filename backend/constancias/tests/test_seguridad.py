"""Defensas contra ataques: límites de intentos, cabeceras y acceso sin credenciales."""

import base64
import json

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from rest_framework.settings import api_settings
from rest_framework.test import APIClient

from constancias.seguridad import POLITICA_CSP, CabecerasSeguridadMiddleware

LOGIN = "/api/auth/login/"
CLAVE = "Clave-Segura-123"


class LimitesDeIntentosTest(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("sec", password=CLAVE)
        self.cliente = APIClient()

    def intento(self, usuario, **conexion):
        return self.cliente.post(
            LOGIN, {"username": usuario, "password": "mala"}, format="json", **conexion
        ).status_code

    def test_sin_proxy_la_ip_es_la_de_la_conexion(self):
        self.assertEqual(api_settings.NUM_PROXIES, 0)

    def test_cambiar_x_forwarded_for_no_esquiva_el_limite_por_ip(self):
        # Un usuario distinto en cada intento: solo actúa el límite por IP.
        codigos = [
            self.intento(f"u{i}", HTTP_X_FORWARDED_FOR=f"10.9.{i}.1") for i in range(14)
        ]
        self.assertIn(429, codigos, codigos)

    def test_el_limite_por_usuario_vale_aunque_cambie_la_ip(self):
        codigos = [self.intento("sec", REMOTE_ADDR=f"10.0.{i}.1") for i in range(14)]
        self.assertIn(429, codigos, codigos)

    def test_el_limite_por_usuario_no_afecta_a_otras_cuentas(self):
        for i in range(14):
            self.intento("sec", REMOTE_ADDR=f"10.0.{i}.1")
        self.assertEqual(self.intento("otra", REMOTE_ADDR="10.1.0.1"), 401)

    def test_el_nombre_de_usuario_no_distingue_mayusculas(self):
        codigos = [
            self.intento("SEC" if i % 2 else "sec", REMOTE_ADDR=f"10.0.{i}.1")
            for i in range(14)
        ]
        self.assertIn(429, codigos, codigos)

    def test_un_cuerpo_raro_no_provoca_error(self):
        for cuerpo in ([], "texto", {"username": None}, {"username": ["a"]}, {}):
            r = self.cliente.post(LOGIN, cuerpo, format="json")
            self.assertIn(r.status_code, (400, 401), cuerpo)

    def test_un_acceso_correcto_sigue_funcionando(self):
        r = self.cliente.post(
            LOGIN, {"username": "sec", "password": CLAVE}, format="json"
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.json())


class CabecerasSeguridadTest(SimpleTestCase):
    def responder(self, ruta, respuesta):
        middleware = CabecerasSeguridadMiddleware(lambda request: respuesta)
        return middleware(RequestFactory().get(ruta))

    def test_la_pagina_no_se_puede_incrustar_y_lleva_csp(self):
        r = self.responder("/", HttpResponse("<html>", content_type="text/html"))
        self.assertEqual(r["X-Frame-Options"], "DENY")
        for directiva in (
            "default-src 'self'",
            "script-src 'self'",
            "object-src 'self' blob:",
            "frame-ancestors 'none'",
        ):
            self.assertIn(directiva, r["Content-Security-Policy"])

    @override_settings(CSP_ACTIVA=False)
    def test_la_politica_se_puede_apagar_sin_perder_x_frame_options(self):
        r = self.responder("/", HttpResponse("<html>", content_type="text/html"))
        self.assertNotIn("Content-Security-Policy", r)
        self.assertEqual(r["X-Frame-Options"], "DENY")

    def test_la_politica_no_permite_scripts_en_linea_ni_eval(self):
        script = next(d for d in POLITICA_CSP.split("; ") if d.startswith("script-src"))
        self.assertNotIn("unsafe", script)
        self.assertNotIn("*", script)
        self.assertNotIn("http", script)

    def test_la_api_y_los_pdf_no_se_incrustan_pero_no_llevan_csp(self):
        for respuesta in (
            JsonResponse({"ok": True}),
            HttpResponse(b"%PDF-1.4", content_type="application/pdf"),
        ):
            r = self.responder("/api/documentos/", respuesta)
            self.assertEqual(r["X-Frame-Options"], "DENY")
            self.assertNotIn("Content-Security-Policy", r)

    def test_el_panel_de_admin_no_lleva_csp_pero_si_x_frame(self):
        r = self.responder("/admin/", HttpResponse("<html>", content_type="text/html"))
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertNotIn("Content-Security-Policy", r)

    def test_no_pisa_una_cabecera_que_otra_capa_ya_puso(self):
        respuesta = HttpResponse("<html>", content_type="text/html")
        respuesta["X-Frame-Options"] = "SAMEORIGIN"
        self.assertEqual(
            self.responder("/", respuesta)["X-Frame-Options"], "SAMEORIGIN"
        )

    def test_va_antes_que_whitenoise_para_cubrir_el_frontend(self):
        lista = list(settings.MIDDLEWARE)
        self.assertEqual(lista[0], "constancias.seguridad.CabecerasSeguridadMiddleware")
        for nombre in lista:
            if "whitenoise" in nombre.lower():
                self.assertLess(0, lista.index(nombre))

    def test_django_tambien_la_pone_en_sus_propias_paginas(self):
        r = self.client.get("/admin/login/")
        self.assertEqual(r["X-Frame-Options"], "DENY")


class AccesoSinCredencialesTest(TestCase):
    RUTAS = (
        "/api/documentos/",
        "/api/documentos/SACAD-2026-00001/",
        "/api/documentos/SACAD-2026-00001/pdf/",
        "/api/carreras/",
        "/api/tipos/",
        "/api/alumnos/1100001/",
        "/api/auth/yo/",
    )

    def test_todo_pide_inicio_de_sesion(self):
        cliente = APIClient()
        for ruta in self.RUTAS:
            self.assertEqual(cliente.get(ruta).status_code, 401, ruta)
        self.assertEqual(
            cliente.post("/api/documentos/", {}, format="json").status_code, 401
        )

    @override_settings(DEBUG=True)
    def test_ni_en_desarrollo_ni_desde_la_misma_computadora(self):
        """No existe un modo de entrar sin credenciales, ni siquiera en local."""
        for ip in ("127.0.0.1", "::1", "192.168.1.50"):
            cliente = APIClient(REMOTE_ADDR=ip)
            for ruta in self.RUTAS:
                self.assertEqual(cliente.get(ruta).status_code, 401, (ip, ruta))
        self.assertFalse(User.objects.exists())

    @override_settings(DEBUG=True)
    def test_el_panel_admin_tambien_pide_contrasena(self):
        r = self.client.get("/admin/", REMOTE_ADDR="127.0.0.1")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/login/", r["Location"])
        self.assertFalse(User.objects.exists())

    def test_el_perfil_ya_no_anuncia_un_modo_sin_login(self):
        User.objects.create_user("sec", password=CLAVE)
        cliente = APIClient()
        cliente.force_authenticate(User.objects.get(username="sec"))
        self.assertNotIn("sin_login", cliente.get("/api/auth/yo/").data)

    def test_un_token_sin_firma_algnone_es_rechazado(self):
        usuario = User.objects.create_user("x", password=CLAVE)

        def b64(datos):
            return (
                base64.urlsafe_b64encode(json.dumps(datos).encode())
                .rstrip(b"=")
                .decode()
            )

        cabecera = b64({"alg": "none", "typ": "JWT"})
        cuerpo = b64(
            {
                "token_type": "access",
                "exp": 9999999999,
                "jti": "x",
                "user_id": str(usuario.pk),
            }
        )
        token = f"{cabecera}.{cuerpo}."
        r = APIClient().get("/api/auth/yo/", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(r.status_code, 401)

    def test_un_token_firmado_con_otra_clave_es_rechazado(self):
        import jwt

        usuario = User.objects.create_user("y", password=CLAVE)
        token = jwt.encode(
            {
                "token_type": "access",
                "exp": 9999999999,
                "jti": "y",
                "user_id": str(usuario.pk),
            },
            "otra-clave-que-no-es-la-del-sistema-" * 2,
            algorithm="HS256",
        )
        r = APIClient().get("/api/auth/yo/", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(r.status_code, 401)

    def test_el_token_de_refresco_no_sirve_para_entrar(self):
        User.objects.create_user("z", password=CLAVE)
        cliente = APIClient()
        refresco = cliente.post(
            LOGIN, {"username": "z", "password": CLAVE}, format="json"
        ).json()["refresh"]
        r = cliente.get("/api/auth/yo/", HTTP_AUTHORIZATION=f"Bearer {refresco}")
        self.assertEqual(r.status_code, 401)
