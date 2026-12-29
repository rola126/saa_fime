"""Módulos encendidos y apagados, y quién entra a cada uno."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import get_resolver
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from acceso.models import Evento
from acceso.modulos import MODULOS
from constancias.models import (
    INTERRUPTORES,
    GrupoPermisos,
    Permisos,
    TipoDocumento,
    permisos_de,
)

CLAVE = "Clave-de-prueba-2026"


class ModulosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin", password="x", is_staff=True)
        cls.sec = User.objects.create_user("sec", password="x")
        cls.tec = User.objects.create_user("tec", password="x")
        cls.secretarias = GrupoPermisos.objects.get(nombre="Secretarias")
        cls.mantenimiento = GrupoPermisos.objects.get(nombre="Mantenimiento")
        for usuario, grupo in (
            (cls.sec, cls.secretarias),
            (cls.tec, cls.mantenimiento),
        ):
            propios = Permisos.objects.create(usuario=usuario)
            propios.grupos.add(grupo)

    def cliente(self, usuario):
        """Con sesión de verdad: ``force_authenticate`` se salta el candado."""
        cliente = APIClient()
        token = RefreshToken.for_user(usuario).access_token
        cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return cliente

    def apagar(self, clave, activo=False):
        ruta = f"/api/gestion/modulos/{clave}/"
        return self.cliente(self.admin).patch(ruta, {"activo": activo}, format="json")

    def estado(self, usuario, ruta):
        return self.cliente(usuario).get(ruta).status_code

    def test_el_catalogo_y_los_permisos_dicen_lo_mismo(self):
        campos = [campo for m in MODULOS for campo, _ in m.permisos]
        self.assertCountEqual(campos, INTERRUPTORES)
        for m in MODULOS:
            self.assertEqual(m.permisos[0][0], f"usa_{m.clave}")

    def test_materias_y_docentes_se_encienden_por_separado(self):
        Permisos.objects.filter(usuario=self.sec).update(
            usa_horarios=True, usa_docentes=True, coordina_docentes=True
        )
        Permisos.objects.filter(usuario=self.tec).update(usa_docentes=True)
        materias, suyo, todos = (
            "/api/horarios/grupos/", "/api/docentes/mio/", "/api/docentes/",
        )  # fmt: skip
        self.apagar("horarios", activo=True)
        self.assertEqual(self.estado(self.sec, materias), 200)
        self.assertEqual(self.estado(self.sec, suyo), 403)
        self.apagar("docentes", activo=True)
        self.assertEqual(self.estado(self.sec, todos), 200)
        # Un docente ve lo suyo, y ni lo de los demás ni las materias.
        self.assertEqual(self.estado(self.tec, suyo), 200)
        self.assertEqual(self.estado(self.tec, todos), 403)
        self.assertEqual(self.estado(self.tec, materias), 403)
        self.apagar("horarios")
        self.assertEqual(self.estado(self.sec, materias), 403)
        self.assertEqual(self.estado(self.sec, "/api/docentes/periodos/"), 200)

    def test_ninguna_ruta_queda_sin_modulo(self):
        """Una pantalla nueva es de un módulo, o se anota aquí a propósito."""
        base = (
            "/api/auth/",
            "/api/buscar/",
            "/api/expediente/",
            "/api/verificar/",
            "/api/carreras",
            *(
                f"/api/gestion/{x}"
                for x in (
                    "arranque", "usuarios", "grupos", "modulos", "bitacora",
                    "carreras", "planes", "alumnos", "empleados",
                )
            ),
        )  # fmt: skip
        conocidas = base + tuple(ruta for m in MODULOS for ruta in m.rutas)

        def rutas(patrones, antes="/"):
            for p in patrones:
                aqui = antes + str(p.pattern).lstrip("^")
                hijas = getattr(p, "url_patterns", None)
                yield from rutas(hijas, aqui) if hijas else [aqui]

        api = [r for r in rutas(get_resolver().url_patterns) if r.startswith("/api/")]
        self.assertGreater(len(api), 30)
        # la raíz de la API solo lista direcciones, y pide sesión
        sueltas = {r for r in api if not r.startswith(conocidas)}
        self.assertEqual(sueltas, {"/api/", "/api/<drf_format_suffix:format>"})

    def test_apagado_no_entra_nadie_y_al_encenderlo_todo_sigue_ahi(self):
        TipoDocumento.objects.create(nombre="Uno", cuerpo="{nombre}")
        self.assertEqual(self.estado(self.sec, "/api/tipos/"), 200)
        self.assertEqual(self.apagar("tramites").status_code, 200)
        for usuario in (self.sec, self.admin):
            for ruta in (
                "/api/tipos/",
                "/api/tipos.json",
                "/api/documentos/",
                "/api/alumnos/123/",
                "/api/reportes/resumen/",
                "/api/gestion/tipos/",
            ):
                r = self.cliente(usuario).get(ruta)
                self.assertEqual(r.status_code, 403, ruta)
                self.assertEqual(r.data["detail"], "El módulo Trámites está apagado.")
        yo = self.cliente(self.admin).get("/api/auth/yo/").data
        self.assertEqual(yo["modulos"], ["mantenimiento"])
        # lo que no es del módulo sigue: usuarios, y verificar lo ya emitido
        self.assertEqual(self.estado(self.admin, "/api/gestion/usuarios/"), 200)
        self.assertEqual(APIClient().get("/api/verificar/ABC/").status_code, 200)

        self.apagar("tramites", activo=True)
        self.assertEqual(len(self.cliente(self.sec).get("/api/tipos/").data), 1)
        self.assertEqual(
            Evento.objects.filter(accion="Encendió o apagó un módulo").count(), 2
        )

    def test_cada_quien_entra_solo_a_los_suyos(self):
        self.assertEqual(self.estado(self.tec, "/api/mantenimiento/"), 200)
        for ruta in ("/api/documentos/", "/api/alumnos/123/"):
            r = self.cliente(self.tec).get(ruta)
            self.assertEqual(r.status_code, 403)
            self.assertIn("No tienes permiso", r.data["detail"])
        yo = self.cliente(self.tec).get("/api/auth/yo/").data
        self.assertEqual(yo["modulos"], ["mantenimiento"])

    def test_solo_el_administrador_los_mueve(self):
        for ruta in ("/api/gestion/modulos/", "/api/gestion/grupos/"):
            self.assertEqual(self.estado(self.sec, ruta), 403)
        r = self.cliente(self.sec).patch(
            "/api/gestion/modulos/tramites/", {"activo": False}, format="json"
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.apagar("no-existe").status_code, 404)
        self.assertEqual(self.apagar("tramites", activo="quizá").status_code, 400)

    def test_lo_del_grupo_y_lo_propio_se_suman(self):
        uno, dos, tres = (
            TipoDocumento.objects.create(nombre=n, cuerpo="{nombre}")
            for n in ("Uno", "Dos", "Tres")
        )
        self.secretarias.todos_los_documentos = False
        self.secretarias.ve_reportes = False
        self.secretarias.save()
        self.secretarias.documentos.set([uno])
        r = self.cliente(self.admin).patch(
            f"/api/gestion/usuarios/{self.sec.pk}/",
            {"permisos": {"documentos": [dos.pk], "ve_reportes": True}},
            format="json",
        )
        # lo propio se ve aparte de lo que da el grupo
        self.assertEqual(r.data["grupos"], [self.secretarias.pk])
        self.assertFalse(r.data["permisos"]["puede_cancelar"])
        permisos = permisos_de(self.sec)
        self.assertTrue(permisos.puede_cancelar)
        self.assertTrue(permisos.ve_reportes)
        self.assertTrue(permisos.emite_algo)
        self.assertEqual(
            [permisos.puede_emitir(t) for t in (uno, dos, tres)], [True, True, False]
        )

    def test_lo_que_da_el_grupo_se_le_quita_a_una_sola_persona(self):
        uno, dos = (
            TipoDocumento.objects.create(nombre=n, cuerpo="{nombre}")
            for n in ("Uno", "Dos")
        )
        otra = User.objects.create_user("otra", password="x")
        Permisos.objects.create(usuario=otra).grupos.add(self.secretarias)
        ruta = f"/api/gestion/usuarios/{self.sec.pk}/"

        def guardar(**permisos):
            r = self.cliente(self.admin).patch(
                ruta, {"permisos": permisos}, format="json"
            )
            self.assertEqual(r.status_code, 200, r.data)
            return r.data["permisos"]

        def emite(usuario):
            tipos = self.cliente(usuario).get("/api/tipos/").data
            return {t["nombre"] for t in tipos if t["puede_emitir"]}

        # el grupo da todos los formatos; a ella se le deja uno, y sin reportes
        quedan = guardar(
            quitados=["todos_los_documentos", "ve_reportes"], documentos=[uno.pk]
        )
        self.assertEqual(quedan["quitados"], ["todos_los_documentos", "ve_reportes"])
        self.assertEqual(emite(self.sec), {"Uno"})
        self.assertEqual(self.estado(self.sec, "/api/reportes/resumen/"), 403)
        # sus compañeras siguen igual
        self.assertEqual(emite(otra), {"Uno", "Dos"})
        self.assertEqual(self.estado(otra, "/api/reportes/resumen/"), 200)

        # un formato quitado no se emite, lo dé el grupo completo o uno por uno
        guardar(quitados=[], documentos=[], documentos_quitados=[dos.pk])
        self.assertEqual(emite(self.sec), {"Uno"})
        self.secretarias.todos_los_documentos = False
        self.secretarias.save()
        self.secretarias.documentos.set([uno, dos])
        self.assertEqual(emite(self.sec), {"Uno"})

        # se le devuelve; y también se le puede quitar el módulo
        guardar(documentos_quitados=[])
        self.assertEqual(emite(self.sec), {"Uno", "Dos"})
        guardar(quitados=["usa_tramites"])
        self.assertEqual(self.estado(self.sec, "/api/documentos/"), 403)
        r = self.cliente(self.admin).patch(
            ruta, {"permisos": {"quitados": ["is_staff"]}}, format="json"
        )
        self.assertEqual(r.status_code, 400)

    def test_configurar_tramites_abre_solo_sus_tres_pantallas(self):
        suyas = ("tipos", "vacaciones", "puestos")
        ajenas = ("usuarios", "grupos", "modulos", "bitacora", "carreras", "alumnos",
                  "empleados")  # fmt: skip
        for ruta in suyas:
            self.assertEqual(self.estado(self.sec, f"/api/gestion/{ruta}/"), 403)
        propios = Permisos.objects.get(usuario=self.sec)
        propios.configura_tramites = True
        propios.save()
        cliente = self.cliente(self.sec)
        for ruta in suyas:
            self.assertEqual(self.estado(self.sec, f"/api/gestion/{ruta}/"), 200, ruta)
        for ruta in ajenas:
            self.assertEqual(self.estado(self.sec, f"/api/gestion/{ruta}/"), 403, ruta)
        r = cliente.post(
            "/api/gestion/puestos/", {"cargo": "Jefa", "nombre": "Ana"}, format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        tipo = cliente.post("/api/gestion/tipos/", {"nombre": "Uno"}, format="json")
        self.assertEqual(tipo.status_code, 201, tipo.data)
        # pasa el candado: lo que falta es el resto del campo
        r = cliente.post("/api/gestion/campos/", {}, format="json")
        self.assertEqual(r.status_code, 400)
        # no se da permisos a sí misma
        r = cliente.patch(
            f"/api/gestion/usuarios/{self.sec.pk}/", {"es_admin": True}, format="json"
        )
        self.assertEqual(r.status_code, 403)
        self.assertTrue(cliente.get("/api/auth/yo/").data["permisos"]["configura"])

    def test_grupos_alta_y_borrado(self):
        cliente = self.cliente(self.admin)
        nuevo = {"nombre": "Vigilancia", "usa_mantenimiento": True}
        r = cliente.post("/api/gestion/grupos/", nuevo, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        dados = [c for c in INTERRUPTORES if r.data[c]]
        self.assertEqual(dados, ["usa_mantenimiento"])  # nada que no se haya pedido
        repetido = cliente.post("/api/gestion/grupos/", nuevo, format="json")
        self.assertEqual(repetido.status_code, 400)
        ruta = f"/api/gestion/grupos/{r.data['id']}/"
        self.assertEqual(cliente.delete(ruta).status_code, 204)
        ruta = f"/api/gestion/grupos/{self.secretarias.pk}/"
        self.assertEqual(cliente.delete(ruta).status_code, 400)

    def test_nadie_nace_con_permisos(self):
        """Ni creada aquí, ni fuera, ni al dejar de ser administrador."""
        suelta = User.objects.create_user("suelta", password="x")
        otra = User.objects.create_user("otra", password="x", is_staff=True)
        cliente = self.cliente(self.admin)
        ruta = "/api/gestion/usuarios/"
        cliente.patch(f"{ruta}{otra.pk}/", {"es_admin": False}, format="json")
        r = cliente.post(ruta, {"username": "api", "password": CLAVE}, format="json")
        # mandar un permiso da ese y ninguno más
        cliente.patch(
            f"{ruta}{suelta.pk}/", {"permisos": {"ve_reportes": True}}, format="json"
        )
        for usuario, dados in (
            (suelta, ["ve_reportes"]),
            (User.objects.get(pk=otra.pk), []),
            (User.objects.get(pk=r.data["id"]), []),
        ):
            permisos = permisos_de(usuario)
            tiene = [c for c in INTERRUPTORES if getattr(permisos, c)]
            self.assertEqual(tiene, dados, usuario.username)
            self.assertFalse(permisos.emite_algo)
            self.assertEqual(self.estado(usuario, "/api/documentos/"), 403)
            self.assertEqual(self.estado(usuario, "/api/mantenimiento/"), 403)

    def test_una_cuenta_con_grupo_nace_sin_nada_propio(self):
        cliente = self.cliente(self.admin)
        r = cliente.post(
            "/api/gestion/usuarios/",
            {
                "username": "nueva",
                "password": CLAVE,
                "grupos": [self.mantenimiento.pk],
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertFalse(any(r.data["permisos"][c] for c in INTERRUPTORES))
        nueva = User.objects.get(username="nueva")
        self.assertFalse(permisos_de(nueva).usa_tramites)
        # cambiarla de grupo no le deja nada del anterior
        cliente.patch(
            f"/api/gestion/usuarios/{nueva.pk}/", {"grupos": []}, format="json"
        )
        self.assertFalse(permisos_de(nueva).mantenimiento)

    def test_plantillas_optimas_segregacion_y_migracion(self):
        from constancias.roles_optimos import PLANTILLAS_GRUPOS, PLANTILLAS_POR_CLAVE

        permiso_a_modulo = {
            campo: m.permisos[0][0] for m in MODULOS for campo, _ in m.permisos
        }
        for p in PLANTILLAS_GRUPOS:
            for campo in p.permisos:
                self.assertIn(campo, INTERRUPTORES, f"{p.clave}: {campo}")
                entrar = permiso_a_modulo[campo]
                self.assertIn(entrar, p.permisos, f"{p.clave}: {campo} sin {entrar}")

        # Segregación de funciones crítica
        caja = set(PLANTILLAS_POR_CLAVE["caja"].permisos)
        self.assertTrue({"usa_pagos", "confirma_pagos"} <= caja)
        self.assertFalse(caja & {"concilia_pagos", "pone_precios", "autoriza_compras"})

        conta = set(PLANTILLAS_POR_CLAVE["contabilidad_compras"].permisos)
        self.assertTrue(
            {"concilia_pagos", "maneja_compras", "maneja_contabilidad"} <= conta
        )
        self.assertFalse(
            conta & {"confirma_pagos", "autoriza_compras", "autoriza_contabilidad"}
        )

        sadm = set(PLANTILLAS_POR_CLAVE["secretario_administrativo"].permisos)
        self.assertTrue(
            {"pone_precios", "autoriza_compras", "autoriza_contabilidad"} <= sadm
        )
        self.assertFalse(
            sadm
            & {
                "confirma_pagos",
                "concilia_pagos",
                "maneja_compras",
                "maneja_contabilidad",
            }
        )

        # Los 8 grupos nuevos existen tras migrar y los 5 previos se conservan
        nombres = set(GrupoPermisos.objects.values_list("nombre", flat=True))
        for esperado in (
            "Secretarias",
            "Mantenimiento",
            "Docentes",
            "Control Escolar",
            "Secretaría Académica",
            "Dirección",
            "Secretario Administrativo",
            "Caja",
            "Contabilidad y Compras",
            "Coordinación de Carrera",
            "Vinculación y Cursos",
            "Talleres y Laboratorios",
            "Protección de Datos",
        ):
            self.assertIn(esperado, nombres)

    def test_aplicar_plantilla_miembros_y_grupos_nombres(self):
        # Solo admin puede listar plantillas, aplicarlas y cambiar miembros
        sec_cli = self.cliente(self.sec)
        self.assertEqual(
            sec_cli.get("/api/gestion/grupos/plantillas/").status_code, 403
        )
        self.assertEqual(
            sec_cli.post(
                "/api/gestion/grupos/aplicar-plantilla/",
                {"clave": "caja"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            sec_cli.post(
                f"/api/gestion/grupos/{self.mantenimiento.pk}/miembros/",
                {"usuarios": []},
                format="json",
            ).status_code,
            403,
        )

        cli = self.cliente(self.admin)
        r_plan = cli.get("/api/gestion/grupos/plantillas/")
        self.assertEqual(r_plan.status_code, 200)
        self.assertEqual(len(r_plan.data), 13)
        caja_info = next(p for p in r_plan.data if p["clave"] == "caja")
        self.assertTrue(caja_info["coincide"])

        # Plantilla inválida -> 400
        self.assertEqual(
            cli.post(
                "/api/gestion/grupos/aplicar-plantilla/",
                {"clave": "no_existe"},
                format="json",
            ).status_code,
            400,
        )

        # Modifica Caja, verifica coincide=False y restaura con aplicar-plantilla
        caja = GrupoPermisos.objects.get(nombre="Caja")
        caja.pone_precios = True
        caja.save()
        r_plan2 = cli.get("/api/gestion/grupos/plantillas/")
        self.assertFalse(
            next(p for p in r_plan2.data if p["clave"] == "caja")["coincide"]
        )
        r_ap = cli.post(
            "/api/gestion/grupos/aplicar-plantilla/",
            {"clave": "caja"},
            format="json",
        )
        self.assertEqual(r_ap.status_code, 200, r_ap.data)
        self.assertEqual(r_ap.data["actualizados"], ["Caja"])
        caja.refresh_from_db()
        self.assertFalse(caja.pone_precios)

        # Masivo faltantes sin tocar existentes
        r_todas = cli.post(
            "/api/gestion/grupos/aplicar-plantilla/",
            {"todas": True, "actualizar_existentes": False},
            format="json",
        )
        self.assertEqual(r_todas.status_code, 200)
        self.assertEqual(r_todas.data["creados"], [])
        self.assertEqual(r_todas.data["actualizados"], [])

        # Miembros de grupo: rechaza admin, agrega y quita personal no-admin
        ruta_m = f"/api/gestion/grupos/{caja.pk}/miembros/"
        self.assertEqual(
            cli.post(ruta_m, {"usuarios": [self.admin.pk]}, format="json").status_code,
            400,
        )
        self.assertEqual(
            cli.post(ruta_m, {"usuarios": [999999]}, format="json").status_code, 400
        )
        r_add = cli.post(ruta_m, {"usuarios": [self.sec.pk]}, format="json")
        self.assertEqual(r_add.status_code, 200, r_add.data)
        self.assertEqual(r_add.data["miembros"], [self.sec.pk])
        usuarios = cli.get("/api/gestion/usuarios/").data
        sec_data = next(u for u in usuarios if u["id"] == self.sec.pk)
        self.assertIn("Caja", sec_data["grupos_nombres"])
        r_rem = cli.post(ruta_m, {"usuarios": []}, format="json")
        self.assertEqual(r_rem.data["miembros"], [])
        self.assertTrue(
            Evento.objects.filter(accion="Cambió las personas de un grupo").exists()
        )
        self.assertTrue(
            Evento.objects.filter(accion="Aplicó una plantilla de grupo").exists()
        )
