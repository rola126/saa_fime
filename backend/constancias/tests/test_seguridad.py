"""Defensas contra ataques: límites de intentos, cabeceras y acceso sin credenciales."""

import base64
import json
from io import BytesIO
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import BaseThrottle

from acceso.tests.base import codigo_de
from config.settings import base_de_datos_desde_url, sin_repetidos
from constancias.seguridad import (
    POLITICA_CSP,
    CabecerasSeguridadMiddleware,
    IpRealMiddleware,
)

LOGIN = "/api/auth/login/"
CLAVE = "Clave-Segura-123"
# Cada intento de login paga el algoritmo de contraseñas real (~1 s). Con 11 intentos
# por prueba y una máquina cargada, el contador de 60 s vencería antes del último.
# Estas pruebas miden los límites, no el hash: usan uno rápido.
HASH_RAPIDO = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=HASH_RAPIDO)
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
            self.intento(f"u{i}", HTTP_X_FORWARDED_FOR=f"10.9.{i}.1") for i in range(21)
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
            LOGIN,
            {
                "username": "sec",
                "password": CLAVE,
                "codigo": codigo_de(User.objects.get()),
            },
            format="json",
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
            "frame-src blob:",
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
        cabeceras = lista.index("constancias.seguridad.CabecerasSeguridadMiddleware")
        for nombre in lista:
            if "whitenoise" in nombre.lower():
                self.assertLess(cabeceras, lista.index(nombre))

    def test_django_tambien_la_pone_en_sus_propias_paginas(self):
        r = self.client.get("/admin/login/")
        self.assertEqual(r["X-Frame-Options"], "DENY")


@override_settings(
    DOMINIO_ALUMNOS="alumnos.fime.test",
    DIRECCION_ALUMNOS="https://alumnos.fime.test",
    ALLOWED_HOSTS=[".fime.test"],
)
class DominioDeAlumnosTest(TestCase):
    """Alumnos y externos en su dirección; el personal, en la suya."""

    def abrir(self, ruta, servidor="alumnos.fime.test"):
        return self.client.get(ruta, headers={"host": servidor})

    def test_ahi_no_existe_el_sistema_del_personal(self):
        for ruta in (
            "/admin/", "/admin/login/", "/login", "/emitir", "/static/admin/base.css",
            "/api/auth/login/", "/api/auth/yo/", "/api/documentos/", "/api/gestion/",
            "/api/pagos/fichas/", "/api/pagos/avisos", "/api/solicitudes/", "/salud/",
            "/api/privacidad/peticiones/", "/api/privacidad/avisos/",
            "/alumnosX", "/x//admin/", "/api/portal/../auth/yo/", "/assets/../admin/",
        ):  # fmt: skip
            # con mayúsculas, puerto o punto final sigue siendo la misma dirección
            for servidor in ("alumnos.fime.test", "ALUMNOS.fime.test.:443"):
                with self.subTest(ruta, servidor=servidor):
                    self.assertEqual(self.abrir(ruta, servidor).status_code, 404)

    def test_ahi_se_abre_lo_de_alumnos_y_externos(self):
        r = self.abrir("/")
        self.assertEqual((r.status_code, r["Location"]), (302, "/alumnos"))
        with (
            patch("constancias.spa.Path.is_file", return_value=True),
            patch(
                "constancias.spa.Path.open", side_effect=lambda *_: BytesIO(b"<html>")
            ),
            override_settings(FRONTEND_DIST="x"),
        ):
            for ruta in (
                "/alumnos", "/servicios", "/privacidad", "/avisar/ABCD",
                "/verificar/ABCD", "/manifest.webmanifest",
            ):  # fmt: skip
                with self.subTest(ruta):
                    self.assertEqual(self.abrir(ruta).status_code, 200)
        # contestan ellas, no el candado de la dirección
        for ruta in (
            "/api/portal/", "/api/pagos/avisos/ABCD/", "/api/verificar/ABCD/",
            "/api/privacidad/aviso/", "/api/privacidad/mis-datos/excel/",
            "/api/atencion/mis-casos/",
            "/api/extracurriculares/portal/inscribirse/",
        ):  # fmt: skip
            with self.subTest(ruta):
                self.assertEqual(self.abrir(ruta)["Content-Type"], "application/json")

    def test_en_la_del_personal_sus_paginas_mandan_a_la_suya(self):
        r = self.abrir("/avisar/ABCD?a=1", "sistema.fime.test")
        self.assertEqual(r["Location"], "https://alumnos.fime.test/avisar/ABCD?a=1")
        for ruta in ("/admin/login/", "/api/verificar/ABCD/"):
            r = self.abrir(ruta, "sistema.fime.test")
            self.assertNotIn(r.status_code, (301, 302), ruta)

    @override_settings(DOMINIO_ALUMNOS="", DIRECCION_ALUMNOS="")
    def test_sin_ella_todo_sigue_en_una_sola(self):
        self.assertEqual(self.abrir("/admin/login/").status_code, 200)
        self.assertEqual(self.abrir("/api/portal/")["Content-Type"], "application/json")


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
        z = User.objects.create_user("z", password=CLAVE)
        cliente = APIClient()
        refresco = cliente.post(
            LOGIN,
            {"username": "z", "password": CLAVE, "codigo": codigo_de(z)},
            format="json",
        ).json()["refresh"]
        r = cliente.get("/api/auth/yo/", HTTP_AUTHORIZATION=f"Bearer {refresco}")
        self.assertEqual(r.status_code, 401)


@override_settings(PASSWORD_HASHERS=HASH_RAPIDO)
class LimiteAdminLoginTest(TestCase):
    """El formulario de /admin/login/ no se puede atacar por fuerza bruta."""

    def setUp(self):
        cache.clear()

    def enviar(self, usuario="x", ip="10.0.0.1"):
        return self.client.post(
            "/admin/login/",
            {"username": usuario, "password": "mala"},
            REMOTE_ADDR=ip,
        )

    def test_corta_despues_de_diez_intentos_desde_la_misma_ip(self):
        for n in range(10):
            # Contraseña mala: vuelve a mostrar el formulario con el error.
            self.assertEqual(self.enviar(usuario=f"u{n}").status_code, 200)
        self.assertEqual(self.enviar(usuario="otro").status_code, 429)

    def test_corta_a_un_usuario_aunque_los_intentos_vengan_de_muchas_ips(self):
        for n in range(10):
            self.assertEqual(self.enviar(ip=f"10.0.1.{n}").status_code, 200)
        self.assertEqual(self.enviar(ip="10.0.9.9").status_code, 429)

    def test_ver_el_formulario_no_cuenta(self):
        for _ in range(30):
            self.assertEqual(self.client.get("/admin/login/").status_code, 200)
        self.assertEqual(self.enviar().status_code, 200)

    def test_otro_usuario_desde_otra_ip_no_se_ve_afectado(self):
        for _ in range(11):
            self.enviar()
        self.assertEqual(self.enviar(usuario="maria", ip="10.0.2.2").status_code, 200)

    @override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1})
    def test_el_limite_aplica_con_la_ip_que_declara_el_proxy(self):
        """Detrás de Caddy todos llegan de la misma conexión; cuenta X-Forwarded-For."""

        def enviar(usuario, ip):
            return self.client.post(
                "/admin/login/",
                {"username": usuario, "password": "x"},
                HTTP_X_FORWARDED_FOR=ip,
            )

        for n in range(10):
            enviar(f"a{n}", "203.0.113.7")
        self.assertEqual(enviar("b", "203.0.113.7").status_code, 429)
        self.assertEqual(enviar("c", "203.0.113.8").status_code, 200)


@override_settings(PASSWORD_HASHERS=HASH_RAPIDO)
class IpRealTest(TestCase):
    """Detrás de Railway la IP del visitante llega en X-Real-IP."""

    def setUp(self):
        cache.clear()

    def ver(self, **cabeceras):
        """Pasa una petición por el middleware y devuelve (IP, X-Forwarded-For)."""
        vista = {}

        def get_response(request):
            vista["ip"] = request.META.get("REMOTE_ADDR")
            vista["xff"] = request.META.get("HTTP_X_FORWARDED_FOR")
            # Así identifica DRF a quien hace la petición (lee request.headers).
            vista["ident"] = BaseThrottle().get_ident(request)
            return HttpResponse("ok")

        peticion = RequestFactory().get("/", REMOTE_ADDR="100.64.0.9", **cabeceras)
        IpRealMiddleware(get_response)(peticion)
        self.ident = vista["ident"]
        return vista["ip"], vista["xff"]

    def test_apagado_por_defecto_no_hace_caso_a_ninguna_cabecera(self):
        ip, xff = self.ver(HTTP_X_REAL_IP="203.0.113.7")
        self.assertEqual((ip, xff), ("100.64.0.9", None))

    @override_settings(CLIENT_IP_HEADER="X-Real-IP")
    def test_usa_la_ip_de_la_cabecera_declarada(self):
        ip, xff = self.ver(HTTP_X_REAL_IP="203.0.113.7")
        self.assertEqual((ip, xff), ("203.0.113.7", "203.0.113.7"))

    @override_settings(
        CLIENT_IP_HEADER="X-Real-IP",
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1},
    )
    def test_pisa_un_x_forwarded_for_falso_del_cliente(self):
        ip, xff = self.ver(HTTP_X_REAL_IP="203.0.113.7", HTTP_X_FORWARDED_FOR="1.2.3.4")
        self.assertEqual((ip, xff), ("203.0.113.7", "203.0.113.7"))
        # Lo que cuenta: la IP con que DRF cuenta los intentos es la real, no la falsa.
        self.assertEqual(self.ident, "203.0.113.7")

    @override_settings(CLIENT_IP_HEADER="X-Real-IP")
    def test_ipv6_y_lista_toman_la_primera(self):
        self.assertEqual(self.ver(HTTP_X_REAL_IP="2001:db8::1")[0], "2001:db8::1")
        lista = self.ver(HTTP_X_REAL_IP="203.0.113.7, 10.0.0.1")
        self.assertEqual(lista[0], "203.0.113.7")

    @override_settings(CLIENT_IP_HEADER="X-Real-IP")
    def test_si_falta_o_no_es_una_ip_la_peticion_queda_como_llego(self):
        self.assertEqual(self.ver()[0], "100.64.0.9")
        self.assertEqual(self.ver(HTTP_X_REAL_IP="no-es-ip")[0], "100.64.0.9")
        self.assertEqual(self.ver(HTTP_X_REAL_IP="")[0], "100.64.0.9")

    @override_settings(
        CLIENT_IP_HEADER="X-Real-IP",
        REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1},
    )
    def test_los_limites_de_intentos_cuentan_cada_visitante_por_separado(self):
        """Todos llegan de la misma conexión interna; solo X-Real-IP los distingue."""

        def enviar(usuario, ip, falsa=""):
            extra = {"HTTP_X_FORWARDED_FOR": falsa} if falsa else {}
            return self.client.post(
                "/admin/login/",
                {"username": usuario, "password": "x"},
                REMOTE_ADDR="100.64.0.9",
                HTTP_X_REAL_IP=ip,
                **extra,
            )

        for n in range(10):
            # Cada intento trae un X-Forwarded-For falso distinto: no sirve de nada.
            enviar(f"a{n}", "203.0.113.7", falsa=f"9.9.9.{n}")
        r = enviar("b", "203.0.113.7", falsa="9.9.9.99")
        self.assertEqual(r.status_code, 429)
        self.assertEqual(enviar("c", "203.0.113.8").status_code, 200)


class ConfiguracionDeBaseDeDatosTest(SimpleTestCase):
    def test_lee_la_url_de_postgres_de_railway(self):
        cfg = base_de_datos_desde_url(
            "postgresql://postgres:p%40ss%2Fw%3Ard@postgres.railway.internal:5432/railway"
        )
        self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(cfg["NAME"], "railway")
        self.assertEqual(cfg["USER"], "postgres")
        # Los caracteres especiales de la clave vienen codificados en la URL.
        self.assertEqual(cfg["PASSWORD"], "p@ss/w:rd")
        self.assertEqual(cfg["HOST"], "postgres.railway.internal")
        self.assertEqual(cfg["PORT"], "5432")
        self.assertEqual(cfg["OPTIONS"], {})
        self.assertEqual(cfg["CONN_MAX_AGE"], 60)

    def test_acepta_postgres_y_pasa_las_opciones_al_driver(self):
        cfg = base_de_datos_desde_url("postgres://u:c@host/base?sslmode=require")
        self.assertEqual(cfg["OPTIONS"], {"sslmode": "require"})
        self.assertEqual(cfg["PORT"], "")

    def test_rechaza_otro_tipo_de_base(self):
        for url in ("mysql://u:c@h/b", "sqlite:///x.db", "http://u:c@h/b"):
            with self.assertRaises(RuntimeError):
                base_de_datos_desde_url(url)

    def test_sin_repetidos_conserva_el_orden(self):
        self.assertEqual(sin_repetidos(["b", "a", "b", "c", "a"]), ["b", "a", "c"])


class SinNulosTest(TestCase):
    def test_un_nulo_en_la_direccion_da_400_y_no_500(self):
        cliente = APIClient()
        cliente.force_authenticate(User.objects.create_user("a", is_staff=True))
        for ruta in ("documentos/?q=%00", "documentos/?estado_pago=%00",
                     "gestion/alumnos/?q=%00", "alumnos/%00/"):  # fmt: skip
            self.assertEqual(cliente.get(f"/api/{ruta}").status_code, 400, ruta)
        # «%2500» es el texto «%00», no un nulo
        r = cliente.get("/api/documentos/?q=%2500")
        self.assertEqual(r.status_code, 200)

    def test_lo_que_no_es_un_objeto_que_se_pueda_guardar_da_400_y_no_500(self):
        cache.clear()
        cliente = APIClient()
        for malo in (
            b'{"username": "\\u0000", "password": "x"}',
            b'{"username": "\\ud800", "password": "x"}',
            b'{"username": ' + b"[" * 200 + b"]" * 200 + b"}",
            b"[" * 100_000,
            b"[]",
            b"null",
            b'"x"',
        ):
            r = cliente.generic("POST", LOGIN, malo, content_type="application/json")
            self.assertEqual(r.status_code, 400, malo[:40])

    def test_fuera_de_donde_se_suben_archivos_solo_se_acepta_json(self):
        datos = {"username": "sec", "password": CLAVE}
        r = APIClient().post(LOGIN, datos, format="multipart")
        self.assertEqual(r.status_code, 415)
