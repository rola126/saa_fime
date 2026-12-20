from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from constancias.admin import UsuarioAdmin

User = get_user_model()


class PanelAdminTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.secretaria = User.objects.create_user("sec", password="x")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_la_portada_tiene_la_identidad_del_sistema_y_vuelve_al_sistema(self):
        r = self.client.get(reverse("admin:index"))
        self.assertContains(r, "Constancias FIME · Administración")
        self.assertContains(r, "Volver al sistema")
        self.assertContains(r, 'href="/"')

    def test_todas_las_listas_abren(self):
        for modelo in (
            "carrera",
            "planestudios",
            "tipodocumento",
            "alumno",
            "documento",
        ):
            r = self.client.get(reverse(f"admin:constancias_{modelo}_changelist"))
            self.assertEqual(r.status_code, 200, modelo)
        self.assertEqual(
            self.client.get(reverse("admin:auth_user_changelist")).status_code, 200
        )

    def test_el_formulario_de_un_tipo_agrupa_sus_campos(self):
        from constancias.models import TipoDocumento

        tipo = TipoDocumento.objects.create(nombre="Prueba", cuerpo="{nombre}")
        r = self.client.get(
            reverse("admin:constancias_tipodocumento_change", args=[tipo.pk])
        )
        for titulo in ("Texto de la hoja", "Folio y firma", "Reglas"):
            self.assertContains(r, titulo)
        self.assertContains(r, "Campos del documento")

    def test_la_lista_de_usuarios_muestra_el_rol_con_el_vocabulario_del_sistema(self):
        r = self.client.get(reverse("admin:auth_user_changelist"))
        self.assertContains(r, "Administrador")
        self.assertContains(r, "Secretaria")

    def test_el_filtro_por_rol_separa_administradores_y_secretarias(self):
        url = reverse("admin:auth_user_changelist")
        admins = self.client.get(url, {"rol": "administrador"})
        self.assertEqual(
            [u.username for u in admins.context["cl"].result_list], ["admin"]
        )
        secretarias = self.client.get(url, {"rol": "secretaria"})
        self.assertEqual(
            [u.username for u in secretarias.context["cl"].result_list], ["sec"]
        )
        self.assertNotContains(self.client.get(url), "Por es staff")

    def test_no_hay_grupos_ni_permisos_sueltos(self):
        from django.contrib.auth.models import Group

        self.assertNotIn(Group, admin.site._registry)  # noqa: SLF001
        self.assertNotContains(self.client.get(reverse("admin:index")), "Grupos")

    def test_el_formulario_de_usuario_habla_de_administrador_no_de_staff(self):
        r = self.client.get(
            reverse("admin:auth_user_change", args=[self.secretaria.pk])
        )
        self.assertContains(r, "Administrador")
        self.assertContains(r, "secretaria, que solo ve lo que ella emite")
        self.assertNotContains(r, "Staff status")
        self.assertNotContains(r, "Superuser status")

    def test_marcar_administrador_tambien_lo_hace_superusuario(self):
        modelo = admin.site._registry[User]  # noqa: SLF001
        self.assertIsInstance(modelo, UsuarioAdmin)
        peticion = RequestFactory().post("/admin/")
        peticion.user = self.admin
        usuario = User(username="nuevo", is_staff=True)
        modelo.save_model(peticion, usuario, form=None, change=False)
        usuario.refresh_from_db()
        self.assertTrue(usuario.is_superuser)
        usuario.is_staff = False
        modelo.save_model(peticion, usuario, form=None, change=True)
        usuario.refresh_from_db()
        self.assertFalse(usuario.is_superuser)
