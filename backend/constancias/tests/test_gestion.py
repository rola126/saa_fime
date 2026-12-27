from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from acceso.tests.base import codigo_de
from constancias.models import (
    Alumno,
    Carrera,
    Documento,
    PlanEstudios,
    Puesto,
    TipoDocumento,
)
from constancias.tests import personal

BASE = "/api/gestion"
CLAVE_BUENA = "Contra-segura-2026"


class GestionBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.carrera = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        cls.plan = PlanEstudios.objects.create(
            carrera=cls.carrera, clave="A34", duracion_semestres=9
        )
        cls.tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Constancia", cuerpo="{nombre}"
        )
        cls.admin = User.objects.create_user(
            "admin", password="x", is_staff=True, is_superuser=True
        )
        cls.admin2 = User.objects.create_user("admin2", password="x", is_staff=True)
        cls.sec1 = personal("sec1", password="x", first_name="Ana", last_name="López")

    def cliente(self, usuario=None):
        client = APIClient()
        if usuario:
            client.force_authenticate(usuario)
        return client

    def api(self, metodo, ruta, datos=None, usuario=None):
        cliente = self.cliente(usuario or self.admin)
        return getattr(cliente, metodo)(f"{BASE}{ruta}", datos, format="json")

    def emitir(self, usuario=None, plan="A34", carrera="IMTC", tipo=None, **extra):
        tipo = tipo or self.tipo
        cuerpo = {
            "alumno": {
                "matricula": f"{Documento.objects.count() + 1:07d}",
                "nombre": "juan perez",
                "carrera": carrera,
                "plan": plan,
            },
            "tipo": tipo.pk,
            "campos": {},
            **extra,
        }
        if tipo.lleva_pago and "estado_pago" not in cuerpo:
            cuerpo.update(estado_pago="pagado", recibo="R-1")
        return self.cliente(usuario or self.sec1).post(
            "/api/documentos/", cuerpo, format="json"
        )


class AccesoTest(GestionBase):
    RUTAS = [
        ("get", "/usuarios/"),
        ("post", "/usuarios/"),
        ("get", "/carreras/"),
        ("post", "/carreras/"),
        ("post", "/planes/"),
        ("get", "/tipos/"),
    ]

    def test_solo_el_administrador_entra(self):
        for metodo, ruta in self.RUTAS:
            r = self.cliente()
            self.assertEqual(getattr(r, metodo)(f"{BASE}{ruta}").status_code, 401, ruta)
            r = self.cliente(self.sec1)
            respuesta = getattr(r, metodo)(f"{BASE}{ruta}")
            self.assertEqual(respuesta.status_code, 403, (metodo, ruta))

    def test_una_secretaria_tampoco_edita(self):
        casos = [
            f"/usuarios/{self.sec1.pk}/",
            f"/carreras/{self.carrera.pk}/",
            f"/planes/{self.plan.pk}/",
            f"/tipos/{self.tipo.pk}/",
        ]
        for ruta in casos:
            r = self.api("patch", ruta, {"activo": False}, usuario=self.sec1)
            self.assertEqual(r.status_code, 403, ruta)

    def test_nada_se_borra_ni_se_reemplaza(self):
        casos = [
            f"/usuarios/{self.sec1.pk}/",
            f"/carreras/{self.carrera.pk}/",
            f"/planes/{self.plan.pk}/",
            f"/tipos/{self.tipo.pk}/",
        ]
        for ruta in casos:
            self.assertEqual(self.api("delete", ruta).status_code, 405, ruta)
            self.assertEqual(self.api("put", ruta, {}).status_code, 405, ruta)
        self.assertTrue(User.objects.filter(pk=self.sec1.pk).exists())


class UsuariosTest(GestionBase):
    def nuevo(self, **extra):
        return self.api(
            "post",
            "/usuarios/",
            {
                "username": "sec9",
                "first_name": "Rosa",
                "last_name": "Díaz",
                "email": "rosa@uadec.edu.mx",
                "es_admin": False,
                "password": CLAVE_BUENA,
                **extra,
            },
        )

    def test_la_lista_trae_rol_estado_y_documentos_sin_contrasenas(self):
        self.emitir()
        self.emitir()
        r = self.api("get", "/usuarios/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([u["username"] for u in r.data], ["admin", "admin2", "sec1"])
        sec = next(u for u in r.data if u["username"] == "sec1")
        self.assertEqual(
            (sec["es_admin"], sec["is_active"], sec["documentos"]), (False, True, 2)
        )
        self.assertTrue(next(u for u in r.data if u["username"] == "admin")["es_admin"])
        self.assertNotIn("password", str(r.data))

    def test_los_inactivos_van_al_final(self):
        User.objects.filter(username="admin2").update(is_active=False)
        r = self.api("get", "/usuarios/")
        self.assertEqual(r.data[-1]["username"], "admin2")

    def test_crea_una_secretaria_que_ya_puede_entrar(self):
        r = self.nuevo()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertNotIn("password", r.data)
        usuario = User.objects.get(username="sec9")
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)
        self.assertNotEqual(usuario.password, CLAVE_BUENA)  # guardada con hash
        entrada = self.cliente().post(
            "/api/auth/login/",
            {
                "username": "sec9",
                "password": CLAVE_BUENA,
                "codigo": codigo_de(usuario),
            },
            format="json",
        )
        self.assertEqual(entrada.status_code, 200)

    def test_crea_un_administrador_que_tambien_entra_a_admin(self):
        self.assertEqual(self.nuevo(username="adm9", es_admin=True).status_code, 201)
        usuario = User.objects.get(username="adm9")
        self.assertTrue(usuario.is_staff)
        self.assertTrue(usuario.is_superuser)

    def test_por_omision_se_crea_secretaria(self):
        cuerpo = {"username": "sec8", "password": CLAVE_BUENA}
        self.assertEqual(self.api("post", "/usuarios/", cuerpo).status_code, 201)
        self.assertFalse(User.objects.get(username="sec8").is_staff)

    def test_la_contrasena_es_obligatoria_al_crear(self):
        r = self.api("post", "/usuarios/", {"username": "sec9"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("password", r.data)
        self.assertFalse(User.objects.filter(username="sec9").exists())

    def test_contrasenas_debiles_se_rechazan(self):
        for debil in ("corta1", "1234567890123", "password123"):
            r = self.nuevo(password=debil)
            self.assertEqual(r.status_code, 400, debil)
            self.assertIn("password", r.data, debil)
        self.assertFalse(User.objects.filter(username="sec9").exists())

    def test_la_contrasena_no_puede_parecerse_al_usuario(self):
        r = self.nuevo(username="rosadiaz2026", password="rosadiaz2026!")
        self.assertEqual(r.status_code, 400)
        self.assertIn("password", r.data)

    def test_usuario_repetido(self):
        r = self.nuevo(username="SEC1")  # otra capitalización es otro nombre
        self.assertEqual(r.status_code, 201)
        r = self.nuevo(username="sec1")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["username"][0], "Ya existe un usuario con ese nombre.")

    def test_usuario_con_caracteres_raros(self):
        self.assertEqual(self.nuevo(username="a b").status_code, 400)
        self.assertEqual(self.nuevo(username="").status_code, 400)

    def test_correo_invalido(self):
        self.assertEqual(self.nuevo(email="no-es-correo").status_code, 400)
        self.assertEqual(self.nuevo(email="").status_code, 201)

    def test_edita_nombre_correo_y_rol(self):
        r = self.api(
            "patch",
            f"/usuarios/{self.sec1.pk}/",
            {"first_name": "Ana María", "email": "ana@uadec.edu.mx", "es_admin": True},
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.sec1.refresh_from_db()
        self.assertEqual(self.sec1.first_name, "Ana María")
        self.assertEqual(self.sec1.email, "ana@uadec.edu.mx")
        self.assertTrue(self.sec1.is_staff)
        self.assertTrue(self.sec1.is_superuser)
        # y de vuelta a secretaria: pierde también el acceso a /admin/
        self.api("patch", f"/usuarios/{self.sec1.pk}/", {"es_admin": False})
        self.sec1.refresh_from_db()
        self.assertFalse(self.sec1.is_staff)
        self.assertFalse(self.sec1.is_superuser)

    def test_el_nombre_de_usuario_no_cambia(self):
        r = self.api("patch", f"/usuarios/{self.sec1.pk}/", {"username": "otro"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("username", r.data)
        # mandar el mismo nombre no estorba (el formulario lo envía completo)
        r = self.api("patch", f"/usuarios/{self.sec1.pk}/", {"username": "sec1"})
        self.assertEqual(r.status_code, 200)

    def test_desactivar_corta_el_acceso_y_activar_lo_devuelve(self):
        antes = self.cliente().post(
            "/api/auth/login/",
            {"username": "sec1", "password": "x", "codigo": codigo_de(self.sec1)},
            format="json",
        )
        self.assertEqual(antes.status_code, 200)
        token = antes.data["access"]
        self.api("patch", f"/usuarios/{self.sec1.pk}/", {"is_active": False})
        cliente = APIClient()
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(cliente.get("/api/documentos/").status_code, 401)  # ya emitido
        nuevo = self.cliente().post(
            "/api/auth/login/", {"username": "sec1", "password": "x"}, format="json"
        )
        self.assertEqual(nuevo.status_code, 401)
        self.api("patch", f"/usuarios/{self.sec1.pk}/", {"is_active": True})
        despues = self.cliente().post(
            "/api/auth/login/", {"username": "sec1", "password": "x"}, format="json"
        )
        self.assertEqual(despues.status_code, 200)

    def test_restablecer_la_contrasena(self):
        r = self.api("patch", f"/usuarios/{self.sec1.pk}/", {"password": CLAVE_BUENA})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertNotIn("password", r.data)
        entrar = lambda clave: self.cliente().post(  # noqa: E731
            "/api/auth/login/", {"username": "sec1", "password": clave}, format="json"
        )
        self.assertEqual(entrar(CLAVE_BUENA).status_code, 200)
        self.assertEqual(entrar("x").status_code, 401)

    def test_restablecer_con_una_contrasena_debil_no_cambia_nada(self):
        r = self.api("patch", f"/usuarios/{self.sec1.pk}/", {"password": "corta"})
        self.assertEqual(r.status_code, 400)
        self.sec1.refresh_from_db()
        self.assertTrue(self.sec1.check_password("x"))

    def test_sin_contrasena_en_el_patch_no_se_toca_la_clave(self):
        self.api("patch", f"/usuarios/{self.sec1.pk}/", {"first_name": "Otra"})
        self.sec1.refresh_from_db()
        self.assertTrue(self.sec1.check_password("x"))

    def test_no_puedes_quitarte_el_rol_ni_desactivarte(self):
        ruta = f"/usuarios/{self.admin.pk}/"
        r = self.api("patch", ruta, {"es_admin": False})
        self.assertEqual(r.status_code, 400)
        self.assertIn("es_admin", r.data)
        r = self.api("patch", ruta, {"is_active": False})
        self.assertEqual(r.status_code, 400)
        self.assertIn("is_active", r.data)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_staff)
        self.assertTrue(self.admin.is_active)

    def test_puedes_editar_tus_propios_datos_y_clave(self):
        ruta = f"/usuarios/{self.admin.pk}/"
        r = self.api(
            "patch",
            ruta,
            {"first_name": "Jefe", "es_admin": True, "password": CLAVE_BUENA},
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, "Jefe")
        self.assertTrue(self.admin.check_password(CLAVE_BUENA))

    def test_un_administrador_puede_dar_de_baja_a_otro(self):
        r = self.api("patch", f"/usuarios/{self.admin2.pk}/", {"is_active": False})
        self.assertEqual(r.status_code, 200)
        self.admin2.refresh_from_db()
        self.assertFalse(self.admin2.is_active)

    def test_los_documentos_del_usuario_siguen_a_su_nombre_al_desactivarlo(self):
        self.emitir()
        self.api("patch", f"/usuarios/{self.sec1.pk}/", {"is_active": False})
        self.assertEqual(Documento.objects.filter(emitido_por=self.sec1).count(), 1)


class CarrerasTest(GestionBase):
    def test_la_lista_trae_planes_activos_e_inactivos_con_su_id(self):
        PlanEstudios.objects.create(
            carrera=self.carrera, clave="OLD", duracion_semestres=8, activo=False
        )
        r = self.api("get", "/carreras/")
        self.assertEqual(r.status_code, 200)
        planes = r.data[0]["planes"]
        self.assertEqual([p["clave"] for p in planes], ["A34", "OLD"])
        self.assertEqual([p["activo"] for p in planes], [True, False])
        self.assertTrue(all("id" in p for p in planes))

    def test_crea_una_carrera(self):
        r = self.api(
            "post", "/carreras/", {"nombre": "  Ingeniería Nueva ", "siglas": "IN"}
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["nombre"], "Ingeniería Nueva")
        self.assertTrue(r.data["activa"])
        self.assertEqual(r.data["planes"], [])

    def test_carrera_repetida_o_vacia(self):
        r = self.api("post", "/carreras/", {"nombre": "IMTC"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["nombre"][0], "Ya existe una carrera con ese nombre.")
        self.assertEqual(
            self.api("post", "/carreras/", {"nombre": ""}).status_code, 400
        )

    def test_caracteres_que_el_pdf_no_dibuja_se_rechazan(self):
        r = self.api("post", "/carreras/", {"nombre": "Ingeniería ☃"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("nombre", r.data)

    def test_desactivar_una_carrera_la_quita_de_la_emision(self):
        self.assertEqual(self.emitir().status_code, 201)
        r = self.api("patch", f"/carreras/{self.carrera.pk}/", {"activa": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.emitir().status_code, 400)
        self.api("patch", f"/carreras/{self.carrera.pk}/", {"activa": True})
        self.assertEqual(self.emitir().status_code, 201)

    def test_renombrar_actualiza_a_los_alumnos_ya_registrados(self):
        self.emitir()
        otro = Carrera.objects.create(nombre="OTRA")
        PlanEstudios.objects.create(carrera=otro, clave="Z", duracion_semestres=6)
        self.emitir(plan="Z", carrera="OTRA")
        r = self.api(
            "patch", f"/carreras/{self.carrera.pk}/", {"nombre": "Mecatrónica"}
        )
        self.assertEqual(r.status_code, 200, r.data)
        carreras = sorted(Alumno.objects.values_list("carrera", flat=True))
        self.assertEqual(carreras, ["Mecatrónica", "OTRA"])

    def test_renombrar_no_toca_los_documentos_ya_emitidos(self):
        self.emitir()
        antes = Documento.objects.get().datos
        self.api("patch", f"/carreras/{self.carrera.pk}/", {"nombre": "Mecatrónica"})
        self.assertEqual(Documento.objects.get().datos, antes)

    def test_renombrar_a_un_nombre_ocupado(self):
        otro = Carrera.objects.create(nombre="OTRA")
        r = self.api("patch", f"/carreras/{otro.pk}/", {"nombre": "IMTC"})
        self.assertEqual(r.status_code, 400)

    # --- planes -------------------------------------------------------
    def plan_nuevo(self, **extra):
        return self.api(
            "post",
            "/planes/",
            {
                "carrera": self.carrera.pk,
                "clave": "B2",
                "duracion_semestres": 10,
                **extra,
            },
        )

    def test_crea_un_plan_que_ya_se_puede_usar(self):
        r = self.plan_nuevo()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data["activo"])
        self.assertEqual(self.emitir(plan="B2").status_code, 201)
        doc = Documento.objects.get()
        self.assertEqual(doc.datos["duracion"], "10")

    def test_plan_repetido_en_la_misma_carrera(self):
        r = self.plan_nuevo(clave="A34")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(
            r.data["clave"][0], "Esa carrera ya tiene un plan con esa clave."
        )

    def test_la_misma_clave_en_otra_carrera_si_se_permite(self):
        otro = Carrera.objects.create(nombre="OTRA")
        r = self.api(
            "post",
            "/planes/",
            {"carrera": otro.pk, "clave": "A34", "duracion_semestres": 6},
        )
        self.assertEqual(r.status_code, 201)

    def test_duracion_fuera_de_rango_o_carrera_inexistente(self):
        for duracion in (0, 21, -1, "x"):
            r = self.plan_nuevo(duracion_semestres=duracion)
            self.assertEqual(r.status_code, 400, duracion)
        r = self.plan_nuevo(carrera=9999)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(PlanEstudios.objects.count(), 1)

    def test_cambia_la_duracion_y_desactiva_el_plan(self):
        ruta = f"/planes/{self.plan.pk}/"
        r = self.api("patch", ruta, {"duracion_semestres": 10})
        self.assertEqual(r.status_code, 200, r.data)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.duracion_semestres, 10)
        self.api("patch", ruta, {"activo": False})
        self.assertEqual(self.emitir().status_code, 400)  # plan inactivo
        self.api("patch", ruta, {"activo": True})
        self.assertEqual(self.emitir().status_code, 201)

    def test_la_clave_y_la_carrera_de_un_plan_no_cambian(self):
        otro = Carrera.objects.create(nombre="OTRA")
        ruta = f"/planes/{self.plan.pk}/"
        r = self.api("patch", ruta, {"clave": "NUEVA"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("clave", r.data)
        r = self.api("patch", ruta, {"carrera": otro.pk})
        self.assertEqual(r.status_code, 400)
        # el formulario manda todo junto: lo igual no estorba
        r = self.api(
            "patch",
            ruta,
            {"carrera": self.carrera.pk, "clave": "A34", "duracion_semestres": 7},
        )
        self.assertEqual(r.status_code, 200, r.data)


class TiposTest(GestionBase):
    def test_sin_prefijo_el_documento_sale_sin_folio(self):
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"folio_prefijo": ""})
        self.assertEqual(r.status_code, 200, r.data)
        self.tipo.refresh_from_db()
        primero, segundo = self.emitir(), self.emitir()  # dos sin folio no chocan
        self.assertEqual(
            (primero.status_code, segundo.status_code), (201, 201), primero.data
        )
        self.assertIsNone(primero.data["folio"])
        # sin folio, se abre, se descarga y se verifica por su código
        codigo = primero.data["codigo"]
        ruta = f"/api/documentos/{codigo}/"
        cliente = self.cliente(self.sec1)
        self.assertEqual(cliente.get(ruta).status_code, 200)
        pdf = cliente.get(f"{ruta}pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertIn(f"{codigo}.pdf", pdf["Content-Disposition"])
        verificado = self.cliente().get(f"/api/verificar/{codigo}/").data
        self.assertEqual(verificado["estado"], "vigente")
        self.assertIsNone(verificado["documento"]["folio"])

    def test_renombrar_un_documento_no_invalida_lo_ya_emitido(self):
        folio = self.emitir().data["folio"]
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"nombre": "Constancia nueva"})
        self.assertEqual(r.status_code, 200, r.data)
        codigo = Documento.objects.get(folio=folio).codigo
        verificado = self.cliente().get(f"/api/verificar/{codigo}/").data
        self.assertEqual(verificado["estado"], "vigente")
        # la hoja dice el nombre con que se emitió, y así se muestra
        self.assertEqual(verificado["documento"]["tipo"], "Constancia")
        detalle = self.cliente(self.sec1).get(f"/api/documentos/{folio}/").data
        self.assertEqual(detalle["tipo"], "Constancia")

    def test_la_lista_incluye_inactivos_y_cuenta_documentos(self):
        self.emitir()
        TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Vieja", cuerpo="{nombre}", activo=False
        )
        r = self.api("get", "/tipos/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([t["clave"] for t in r.data], ["01", "02"])
        self.assertEqual([t["documentos"] for t in r.data], [1, 0])
        self.assertEqual([t["activo"] for t in r.data], [True, False])

    def test_el_numero_de_tipo_no_se_edita_aqui(self):
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"numero": 7})
        self.assertEqual(r.status_code, 200)
        self.tipo.refresh_from_db()
        self.assertEqual(self.tipo.numero, 1)

    def test_el_prefijo_se_guarda_en_mayusculas_y_se_usa_en_el_folio(self):
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"folio_prefijo": " ce "})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["folio_prefijo"], "CE")
        folio = self.emitir().data["folio"]
        self.assertTrue(folio.startswith("CE-"), folio)

    def test_prefijo_invalido(self):
        for malo in ("a b", "CE_1", "-CE", "x" * 16):
            r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"folio_prefijo": malo})
            self.assertEqual(r.status_code, 400, malo)
        self.tipo.refresh_from_db()
        self.assertEqual(self.tipo.folio_prefijo, "SACAD")

    def test_cada_documento_elige_quien_firma(self):
        nuevo = {"cargo": " Jefe de Control Escolar ", "nombre": "Luis Paz"}
        puesto = self.api("post", "/puestos/", nuevo).data
        ruta = f"/tipos/{self.tipo.pk}/"
        r = self.api("patch", ruta, {"puesto_firmante": puesto["id"]})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(
            r.data["firmante"],
            {"nombre": "Luis Paz", "cargo": "Jefe de Control Escolar"},
        )
        # y de vuelta al Director
        r = self.api("patch", ruta, {"puesto_firmante": None})
        self.assertEqual(r.data["firmante"]["cargo"], settings.FIRMANTE_CARGO)

    def test_los_puestos_de_fabrica_y_el_nombre_del_director(self):
        puestos = self.api("get", "/puestos/").data
        self.assertEqual(
            [p["cargo"].split(" de la ")[0] for p in puestos],
            [
                "Director",
                "Secretario Académico",
                "Secretario Administrativo",
                "Control Escolar",
            ],
        )
        director = puestos[0]
        self.assertTrue(director["es_director"])
        ruta = f"/puestos/{director['id']}/"
        self.api("patch", ruta, {"nombre": "Dra. Nueva"})
        self.assertEqual(self.tipo.firmante[0], "Dra. Nueva")
        r = self.api("delete", ruta)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Director", r.data["detail"])

    def test_no_se_borra_un_puesto_que_firma_y_la_secretaria_no_entra(self):
        puesto = Puesto.objects.create(cargo="Jefe")
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(puesto_firmante=puesto)
        ruta = f"/puestos/{puesto.pk}/"
        self.assertEqual(self.api("delete", ruta).status_code, 400)
        r = self.api("patch", ruta, {"nombre": "Yo"}, usuario=self.sec1)
        self.assertEqual(r.status_code, 403)
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(puesto_firmante=None)
        self.assertEqual(self.api("delete", ruta).status_code, 204)

    def test_un_tipo_inactivo_deja_de_ofrecerse_al_emitir(self):
        visibles = lambda: [  # noqa: E731
            t["id"] for t in self.cliente(self.sec1).get("/api/tipos/").data
        ]
        self.assertIn(self.tipo.pk, visibles())
        self.api("patch", f"/tipos/{self.tipo.pk}/", {"activo": False})
        self.assertNotIn(self.tipo.pk, visibles())

    def test_quitar_el_pago_con_documentos_sin_pagar_se_rechaza(self):
        self.emitir(estado_pago="pendiente", recibo="")
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"lleva_pago": False})
        self.assertEqual(r.status_code, 400)
        self.assertIn("1 documento(s)", r.data["lleva_pago"][0])
        self.tipo.refresh_from_db()
        self.assertTrue(self.tipo.lleva_pago)

    def test_quitar_el_pago_sin_pendientes_deja_los_nuevos_como_sin_costo(self):
        self.emitir()  # pagado
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"lleva_pago": False})
        self.assertEqual(r.status_code, 200, r.data)
        nuevo = self.emitir()
        self.assertEqual(nuevo.status_code, 201, nuevo.data)
        self.assertEqual(nuevo.data["estado_pago"], "gratis")
        pagado = Documento.objects.get(estado_pago="pagado")  # el anterior no cambia
        self.assertTrue(pagado.pdf_disponible)

    def test_poner_el_pago_a_un_tipo_gratis_es_posible(self):
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(lleva_pago=False)
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"lleva_pago": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.emitir(estado_pago="pendiente").status_code, 201)

    def test_es_para_egresados_o_para_bajas_no_para_los_dos(self):
        ruta = f"/tipos/{self.tipo.pk}/"
        r = self.api("patch", ruta, {"para_bajas": True})
        self.assertEqual((r.status_code, r.data["para_bajas"]), (200, True))
        r = self.api("patch", ruta, {"acepta_planes_inactivos": True})
        self.assertEqual(
            (r.status_code, list(r.data)), (400, ["acepta_planes_inactivos"])
        )
        r = self.api("patch", ruta, {"nombre": "Otro nombre"})  # lo demás sí cambia
        self.assertEqual(r.status_code, 200)

    def test_acepta_planes_inactivos_y_formato(self):
        r = self.api(
            "patch",
            f"/tipos/{self.tipo.pk}/",
            {"acepta_planes_inactivos": True, "formato": "sencillo"},
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.tipo.refresh_from_db()
        self.assertTrue(self.tipo.acepta_planes_inactivos)
        self.assertEqual(self.tipo.formato, "sencillo")
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"formato": "raro"})
        self.assertEqual(r.status_code, 400)
