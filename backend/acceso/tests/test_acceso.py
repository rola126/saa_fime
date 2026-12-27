from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase
from django.urls import get_resolver
from django.utils import timezone
from rest_framework.test import APIClient

from acceso import segundo_paso
from acceso.bitacora import CONSULTAS
from acceso.models import Evento, SegundoPaso
from constancias.models import INTERRUPTORES, Alumno, Permisos

from .base import codigo_de

User = get_user_model()
LOGIN = "/api/auth/login/"


class EstandarTest(SimpleTestCase):
    def test_da_los_codigos_del_rfc_6238(self):
        """Vectores del apéndice B: si cambian, ninguna app de códigos sirve."""
        clave = b"12345678901234567890"
        for segundos, esperado in [
            (59, "287082"),
            (1111111109, "081804"),
            (20000000000, "353130"),
        ]:
            self.assertEqual(segundo_paso._codigo(clave, segundos // 30), esperado)


class ConUsuarios(TestCase):
    def setUp(self):
        cache.clear()
        self.sec = User.objects.create_user("sec1", password="x")
        self.admin = User.objects.create_user(
            "jefa", password="x", is_staff=True, is_superuser=True
        )
        self.api = APIClient()

    def entrar(self, usuario="sec1", clave="x", **mas):
        datos = {"username": usuario, "password": clave, **mas}
        return self.api.post(LOGIN, datos, format="json")

    def como(self, usuario):
        self.api.force_authenticate(usuario)
        return self.api


class EntradaTest(ConUsuarios):
    def test_la_primera_vez_muestra_la_app_y_el_primer_codigo_la_configura(self):
        r = self.entrar()
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("access", r.data)
        self.assertTrue(r.data["falta_codigo"])
        self.assertEqual(len(r.data["configurar"]["clave"]), 32)
        self.assertGreater(len(r.data["configurar"]["qr"]), 20)

        r = self.entrar(codigo=codigo_de(self.sec))
        self.assertIn("access", r.data)
        self.sec.refresh_from_db()
        self.assertIsNotNone(self.sec.last_login)
        # Ya configurada, no se vuelve a mostrar la clave a quien sepa la contraseña.
        self.assertIsNone(self.entrar().data["configurar"])

    def test_un_codigo_sirve_una_sola_vez(self):
        codigo = codigo_de(self.sec)
        self.assertIn("access", self.entrar(codigo=codigo).data)
        r = self.entrar(codigo=codigo)
        self.assertEqual(r.status_code, 400)
        self.assertIn("codigo", r.data)
        self.assertIn("access", self.entrar(codigo=codigo_de(self.sec, 1)).data)

    def test_un_codigo_bueno_no_salva_una_contrasena_mala(self):
        r = self.entrar(clave="mala", codigo=codigo_de(self.sec))
        self.assertEqual(r.status_code, 401)

    def test_no_se_pueden_probar_codigos_sin_limite(self):
        bueno = codigo_de(self.sec)
        with mock.patch("acceso.views.LoginView.throttle_classes", []):
            for _ in range(segundo_paso.INTENTOS):
                self.assertEqual(self.entrar(codigo="nada").status_code, 400)
            self.assertEqual(self.entrar(codigo=bueno).status_code, 429)

    def test_cambiar_la_contrasena_cierra_las_sesiones_abiertas(self):
        tokens = self.entrar(codigo=codigo_de(self.sec)).data
        self.sec.set_password("otra")
        self.sec.save()
        r = self.api.post(
            "/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json"
        )
        for token in (tokens["access"], r.data.get("access")):
            self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
            self.assertEqual(self.api.get("/api/auth/yo/").status_code, 401)


class PanelTest(ConUsuarios):
    def panel(self, **mas):
        datos = {"username": "jefa", "password": "x", **mas}
        return self.client.post("/admin/login/?next=/admin/", datos)

    def test_pide_el_codigo(self):
        self.assertContains(self.panel(), "Entra primero al sistema")
        self.entrar("jefa", codigo=codigo_de(self.admin, -1))
        self.assertContains(self.panel(), "El código no es correcto")
        self.assertRedirects(self.panel(codigo=codigo_de(self.admin)), "/admin/")
        self.assertEqual(Evento.objects.first().accion, "Entró al panel avanzado")


class QuitarTest(ConUsuarios):
    def test_el_administrador_quita_la_app_de_quien_perdio_su_celular(self):
        self.entrar(codigo=codigo_de(self.sec))
        ruta = f"/api/gestion/usuarios/{self.sec.pk}/quitar-codigo/"
        self.assertEqual(self.como(self.sec).post(ruta).status_code, 403)
        r = self.como(self.admin).post(ruta)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["usa_codigo"])
        self.api.force_authenticate(None)
        self.assertIsNotNone(self.entrar().data["configurar"])

    def test_desde_el_servidor(self):
        codigo_de(self.admin)
        call_command("quitar_segundo_paso", "jefa", stdout=mock.Mock())
        self.assertFalse(SegundoPaso.objects.exists())
        with self.assertRaises(CommandError):
            call_command("quitar_segundo_paso", "jefa")


class BitacoraTest(ConUsuarios):
    def test_anota_las_entradas_y_los_intentos_fallidos(self):
        self.entrar(clave="mala")
        self.entrar("mi-contraseña-por-error", clave="x")
        self.entrar(codigo="000")
        self.entrar(codigo=codigo_de(self.sec))
        self.assertEqual(
            list(Evento.objects.order_by("id").values_list("usuario", "accion")),
            [
                ("sec1", "Contraseña equivocada al entrar"),
                ("(desconocido)", "Contraseña equivocada al entrar"),
                ("sec1", "Código equivocado al entrar"),
                ("sec1", "Entró al sistema"),
            ],
        )

    def test_anota_los_cambios_sin_la_contrasena(self):
        ruta = f"/api/gestion/usuarios/{self.sec.pk}/"
        cambio = {"password": "Una-clave-nueva-9", "first_name": "Ana"}
        r = self.como(self.admin).patch(ruta, cambio, format="json", REMOTE_ADDR="::1")
        self.assertEqual(r.status_code, 200, r.data)
        e = Evento.objects.get()
        self.assertEqual((e.usuario, e.objeto, e.ip), ("jefa", "sec1", "::1"))
        self.assertEqual(e.accion, "Cambió un usuario")
        self.assertEqual(e.detalle, "password: (cambiada); first_name: Ana")

    def test_los_permisos_que_se_dan_no_se_pierden_al_recortar(self):
        permisos = dict.fromkeys(INTERRUPTORES, False) | {INTERRUPTORES[-1]: True}
        r = self.como(self.admin).patch(
            f"/api/gestion/usuarios/{self.sec.pk}/",
            {"first_name": "", "permisos": permisos},
            format="json",
        )
        self.assertEqual(r.status_code, 200, r.data)
        dado = f"permisos: {{'{INTERRUPTORES[-1]}': True, "
        self.assertTrue(Evento.objects.get().detalle.startswith(dado))

    def test_no_anota_lo_que_se_rechazo_ni_las_consultas(self):
        self.como(self.admin).get("/api/gestion/usuarios/")
        self.api.patch(
            f"/api/gestion/usuarios/{self.sec.pk}/", {"password": "a"}, format="json"
        )
        self.assertFalse(Evento.objects.exists())

    def test_anota_quien_vio_los_datos_de_alguien_una_vez_por_hora(self):
        Alumno.objects.create(matricula="21000001", nombre="ANA", carrera="IME")
        Permisos.objects.update_or_create(
            usuario=self.sec,
            defaults={"usa_tramites": True, "todos_los_documentos": True},
        )
        ver = "/api/alumnos/21000001/"
        self.assertEqual(self.como(self.sec).get(ver).status_code, 200)
        self.api.get(ver)
        self.api.get("/api/alumnos/99999999/")  # no hay nadie: no vio nada
        e = Evento.objects.get()
        self.assertEqual(
            (e.usuario, e.accion, e.objeto),
            ("sec1", "Vio los datos de un alumno", "21000001"),
        )
        # otra persona, o la misma más tarde, sí
        self.como(self.admin).get(ver)
        Evento.objects.update(fecha=timezone.now() - timedelta(hours=2))
        self.api.get(ver)
        self.assertEqual(Evento.objects.count(), 3)
        # en la bitácora no tapan los cambios: se piden aparte
        ruta = "/api/gestion/bitacora/"
        self.assertEqual(self.api.get(ruta).data["count"], 0)
        busca = {"q": "21000001", "todo": 1}
        self.assertEqual(self.api.get(ruta, busca).data["count"], 3)

    def test_lo_que_se_anota_al_verlo_existe(self):
        def nombres(rutas):
            for r in rutas:
                yield from (
                    nombres(r.url_patterns) if hasattr(r, "url_patterns") else [r.name]
                )

        self.assertLessEqual(set(CONSULTAS), set(nombres(get_resolver().url_patterns)))

    def test_un_modulo_nuevo_queda_anotado_aunque_nadie_le_ponga_nombre(self):
        falla = {"titulo": "Foco", "lugar": "A1", "categoria": "electrico"}
        with mock.patch("acceso.bitacora.ACCIONES", {}):
            r = self.como(self.sec).post("/api/mantenimiento/", falla, format="json")
        e = Evento.objects.get()
        self.assertEqual((e.accion, e.objeto), ("POST solicitud-list", r.data["folio"]))

    def test_solo_la_ve_el_administrador_y_se_puede_buscar(self):
        self.entrar(clave="mala")
        ruta = "/api/gestion/bitacora/"
        self.assertEqual(self.como(self.sec).get(ruta).status_code, 403)
        self.assertEqual(self.como(self.admin).get(ruta).data["count"], 1)
        self.assertEqual(self.api.get(ruta, {"q": "sec1"}).data["count"], 1)
        self.assertEqual(self.api.get(ruta, {"q": "zz"}).data["count"], 0)
        self.assertEqual(self.api.delete(ruta).status_code, 405)

    def test_un_cambio_con_algo_ilegible_tambien_se_anota(self):
        """Mandar basura junto con el cambio no sirve para que no quede anotado."""
        ruta = f"/api/gestion/usuarios/{self.sec.pk}/quitar-codigo/"
        for tipo, basura in (
            ("application/json", b"{mal"),
            ("application/json", b'{"x": "\\ud800"}'),
            ("text/xml", b"<a/>"),
        ):
            Evento.objects.all().delete()
            r = self.como(self.admin).generic("POST", ruta, basura, content_type=tipo)
            self.assertLess(r.status_code, 300, basura)
            self.assertEqual(Evento.objects.get().accion, "Quitó la app de códigos")

    def test_sin_ip_tambien_se_anota(self):
        datos = {"username": "sec1", "password": "mala"}
        self.assertEqual(
            self.api.post(LOGIN, datos, format="json", REMOTE_ADDR="").status_code, 401
        )
        self.assertIsNone(Evento.objects.get().ip)
