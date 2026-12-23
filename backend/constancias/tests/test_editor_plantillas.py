from django.core.management import call_command

from constancias import plantillas
from constancias.models import (
    ArchivoPdf,
    CampoTipo,
    Documento,
    Puesto,
    TipoDocumento,
)
from constancias.pdf import render_cuerpo
from constancias.tests.test_gestion import GestionBase

T = CampoTipo.Tipo
LARGO = "\n\n".join(f"Párrafo {i} de relleno para llenar la hoja." for i in range(120))


class EditorBase(GestionBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.tipo.cuerpo = (
            "{nombre}, matrícula {matricula}, semestre {semestre} de {duracion}."
            "[si:vacaciones] Vacaciones: {vacaciones}.[/si]"
        )
        cls.tipo.save()
        for orden, (clave, etiqueta, tipo, opciones, requerido) in enumerate(
            [
                ("semestre", "Semestre", T.SEMESTRE, "", True),
                ("situacion", "Situación", T.ELECCION, "regular\nirregular", True),
                ("vacaciones", "Vacaciones", T.TEXTO, "", False),
            ]
        ):
            CampoTipo.objects.create(
                tipo_documento=cls.tipo, clave=clave, etiqueta=etiqueta, tipo=tipo,
                opciones=opciones, requerido=requerido, orden=orden,
            )  # fmt: skip

    def emitir_con_campos(self, **campos):
        return self.emitir(campos={"semestre": "3", "situacion": "regular", **campos})

    def cambiar_texto(self, cuerpo, **extra):
        return self.api("patch", f"/tipos/{self.tipo.pk}/", {"cuerpo": cuerpo, **extra})


class VariablesTest(EditorBase):
    def test_el_tipo_trae_su_texto_campos_y_variables(self):
        r = self.api("get", "/tipos/")
        tipo = r.data[0]
        self.assertIn("{nombre}", tipo["cuerpo"])
        self.assertEqual(
            [c["clave"] for c in tipo["campos"]],
            ["semestre", "situacion", "vacaciones"],
        )
        self.assertEqual([c["orden"] for c in tipo["campos"]], [0, 1, 2])
        claves = [v["clave"] for v in tipo["variables"]]
        self.assertEqual(claves[:3], ["semestre", "situacion", "vacaciones"])
        self.assertIn("matricula", claves)
        self.assertNotIn("rango_fechas", claves)
        self.assertTrue(tipo["variables"][0]["campo"])
        self.assertFalse(tipo["variables"][-1]["campo"])
        self.assertFalse(tipo["de_fabrica"])

    def test_rango_de_fechas_solo_existe_con_fecha_inicio(self):
        CampoTipo.objects.create(
            tipo_documento=self.tipo, clave="fecha_inicio", etiqueta="Inicio",
            tipo=T.FECHA, orden=9,
        )  # fmt: skip
        claves = [v["clave"] for v in self.api("get", "/tipos/").data[0]["variables"]]
        self.assertIn("rango_fechas", claves)


class TextoTest(EditorBase):
    def test_guarda_un_texto_valido_y_lo_normaliza(self):
        r = self.cambiar_texto("  Primera línea\r\n\r\nHola {nombre}.  \n")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["cuerpo"], "Primera línea\n\nHola {nombre}.")
        self.tipo.refresh_from_db()
        self.assertEqual(self.tipo.cuerpo, "Primera línea\n\nHola {nombre}.")

    def test_lo_que_se_emite_despues_usa_el_texto_nuevo(self):
        self.assertEqual(
            self.cambiar_texto("Texto NUEVO para {nombre}").status_code, 200
        )
        self.assertEqual(self.emitir_con_campos().status_code, 201)
        self.assertIn(
            "Texto NUEVO para JUAN PEREZ", render_cuerpo(Documento.objects.get())
        )

    def comprobar_rechazo(self, cuerpo, fragmento):
        antes = TipoDocumento.objects.get(pk=self.tipo.pk).cuerpo
        r = self.cambiar_texto(cuerpo)
        self.assertEqual(r.status_code, 400, (cuerpo, r.data))
        self.assertIn(fragmento, str(r.data["cuerpo"]), cuerpo)
        self.assertEqual(TipoDocumento.objects.get(pk=self.tipo.pk).cuerpo, antes)

    def test_variable_inexistente(self):
        self.comprobar_rechazo("Hola {foo}", "La variable {foo} no existe")

    def test_llaves_sin_pareja(self):
        self.comprobar_rechazo("Hola {nombre", "sin pareja")
        self.comprobar_rechazo("Hola nombre}", "sin pareja")

    def test_llaves_escapadas_si_valen(self):
        r = self.cambiar_texto("Una llave {{ y otra }} con {nombre}")
        self.assertEqual(r.status_code, 200, r.data)

    def test_sin_formato_conversion_ni_atributos(self):
        self.comprobar_rechazo("{nombre:>10}", "sin formato extra")
        self.comprobar_rechazo("{nombre!r}", "sin formato extra")
        self.comprobar_rechazo("{nombre.upper}", "no es una variable válida")
        self.comprobar_rechazo("{nombre[0]}", "no es una variable válida")
        self.comprobar_rechazo("{__class__}", "no es una variable válida")
        self.comprobar_rechazo("{}", "no es una variable válida")
        self.comprobar_rechazo("{0}", "no es una variable válida")

    def test_bloques_opcionales(self):
        self.assertEqual(
            self.cambiar_texto("A[si:vacaciones] {vacaciones}[/si]").status_code, 200
        )
        self.comprobar_rechazo(
            "A[si:nada]x[/si]", "[si:nada] usa un campo que no existe"
        )
        self.comprobar_rechazo("A[si:vacaciones] sin cerrar", "mal cerrados")
        self.comprobar_rechazo("A cierre suelto[/si]", "mal cerrados")
        self.comprobar_rechazo("[/si]x[si:vacaciones]", "mal cerrados")
        self.comprobar_rechazo(
            "[si:vacaciones]a[si:situacion]b[/si]c[/si]", "mal cerrados"
        )

    def test_vacio_y_caracteres_que_no_se_imprimen(self):
        for vacio in ("", "   \n  "):
            self.assertEqual(self.cambiar_texto(vacio).status_code, 400)
        self.comprobar_rechazo("Muñeco de nieve ☃ {nombre}", "no se pueden imprimir")

    def test_marcas_mal_cerradas(self):
        self.comprobar_rechazo("Hola <b>{nombre}", "marca mal escrita")

    def test_marcas_bien_cerradas(self):
        r = self.cambiar_texto("<b>{nombre}</b>, <i>{matricula}</i>\n\nOtro párrafo")
        self.assertEqual(r.status_code, 200, r.data)

    def test_texto_que_no_cabe_en_la_hoja(self):
        self.comprobar_rechazo(LARGO, "no cabe en una página")

    def test_los_errores_vienen_todos_juntos(self):
        r = self.cambiar_texto("{uno} {dos} {tres")
        self.assertEqual(r.status_code, 400)
        self.assertGreaterEqual(len(r.data["cuerpo"]), 2)

    def test_un_campo_nuevo_se_puede_usar_en_el_texto_y_al_emitir(self):
        self.assertEqual(self.cambiar_texto("Grupo {grupo}").status_code, 400)
        r = self.api(
            "post", "/campos/",
            {"tipo_documento": self.tipo.pk, "clave": "grupo", "etiqueta": "Grupo",
             "tipo": "texto", "requerido": True},
        )  # fmt: skip
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.cambiar_texto("Grupo {grupo}").status_code, 200)
        self.assertEqual(self.emitir_con_campos().status_code, 400)  # grupo obligatorio
        self.assertEqual(self.emitir_con_campos(grupo="B").status_code, 201)
        self.assertIn("Grupo B", render_cuerpo(Documento.objects.get()))

    def test_cambiar_solo_el_formato(self):
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"formato": "sencillo"})
        self.assertEqual(r.status_code, 200, r.data)

    def test_las_plantillas_de_fabrica_pasan_la_validacion(self):
        call_command("cargar_inicial", verbosity=0)
        fabricas = TipoDocumento.objects.filter(
            nombre__in=plantillas.NOMBRES_DE_FABRICA
        )
        self.assertGreaterEqual(fabricas.count(), 4)
        for tipo in fabricas:
            plantillas.comprobar(tipo)  # no debe lanzar
            r = self.api("patch", f"/tipos/{tipo.pk}/", {"cuerpo": tipo.cuerpo})
            self.assertEqual(r.status_code, 200, (tipo.nombre, r.data))
            self.assertTrue(r.data["de_fabrica"])

    def test_los_ajustes_sencillos_no_vuelven_a_dibujar_la_hoja(self):
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(
            cuerpo="{foo}"
        )  # ya estaba mal
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"activo": False})
        self.assertEqual(r.status_code, 200, r.data)

    def test_una_secretaria_no_edita_textos(self):
        r = self.api(
            "patch", f"/tipos/{self.tipo.pk}/", {"cuerpo": "x"}, usuario=self.sec1
        )
        self.assertEqual(r.status_code, 403)


class NombreTest(EditorBase):
    def test_un_documento_propio_se_puede_renombrar(self):
        r = self.api(
            "patch", f"/tipos/{self.tipo.pk}/", {"nombre": "  Constancia nueva "}
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["nombre"], "Constancia nueva")

    def test_no_repetir_nombres_ni_con_otra_capitalizacion(self):
        TipoDocumento.objects.create(nombre="Otro", cuerpo="{nombre}")
        for repetido in ("Otro", "otro", "OTRO"):
            r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"nombre": repetido})
            self.assertEqual(r.status_code, 400, repetido)

    def test_el_nombre_de_un_documento_de_fabrica_no_cambia(self):
        call_command("cargar_inicial", verbosity=0)
        fabrica = TipoDocumento.objects.get(nombre="Constancia de Estudios")
        r = self.api("patch", f"/tipos/{fabrica.pk}/", {"nombre": "Otra cosa"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("nombre", r.data)
        # mandar el mismo nombre (el formulario lo envía completo) no estorba
        r = self.api(
            "patch", f"/tipos/{fabrica.pk}/", {"nombre": "Constancia de Estudios"}
        )
        self.assertEqual(r.status_code, 200)

    def test_uno_propio_no_puede_tomar_un_nombre_de_fabrica(self):
        r = self.api(
            "patch", f"/tipos/{self.tipo.pk}/", {"nombre": "Constancia de Estudios"}
        )
        self.assertEqual(r.status_code, 400)

    def test_un_nombre_largo_se_acomoda_o_se_rechaza_sin_romper(self):
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"nombre": "A" * 120})
        self.assertIn(r.status_code, (200, 400))
        r = self.api("patch", f"/tipos/{self.tipo.pk}/", {"nombre": "Muñeco ☃"})
        self.assertEqual(r.status_code, 400)


class AltaTest(EditorBase):
    def test_crea_un_documento_en_blanco_apagado(self):
        r = self.api("post", "/tipos/", {"nombre": "Constancia de Prácticas"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertFalse(r.data["activo"])
        self.assertEqual(r.data["clave"], "02")
        self.assertEqual(r.data["campos"], [])
        self.assertIn("{nombre}", r.data["cuerpo"])
        plantillas.comprobar(TipoDocumento.objects.get(pk=r.data["id"]))  # se imprime
        visibles = self.cliente(self.sec1).get("/api/tipos/").data
        self.assertEqual([t["nombre"] for t in visibles], ["Constancia"])

    def test_copia_el_texto_los_campos_y_los_ajustes_de_otro(self):
        jefe = Puesto.objects.create(cargo="Jefe")
        TipoDocumento.objects.filter(pk=self.tipo.pk).update(
            folio_prefijo="CE",
            puesto_firmante=jefe,
            lleva_pago=False,
            formato="sencillo",
        )
        r = self.api("post", "/tipos/", {"nombre": "Copia", "copiar_de": self.tipo.pk})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["cuerpo"], self.tipo.cuerpo)
        self.assertEqual(
            [(c["clave"], c["orden"]) for c in r.data["campos"]],
            [("semestre", 0), ("situacion", 1), ("vacaciones", 2)],
        )
        self.assertEqual(
            (r.data["folio_prefijo"], r.data["puesto_firmante"], r.data["lleva_pago"],
             r.data["formato"]),
            ("CE", jefe.pk, False, "sencillo"),
        )  # fmt: skip
        self.assertFalse(r.data["activo"])
        # son independientes
        copia = r.data["id"]
        self.api("patch", f"/tipos/{copia}/", {"cuerpo": "Solo la copia {nombre}"})
        self.tipo.refresh_from_db()
        self.assertIn("matrícula", self.tipo.cuerpo)
        self.assertEqual(CampoTipo.objects.filter(tipo_documento=self.tipo).count(), 3)

    def test_nombre_repetido_o_vacio(self):
        for nombre in ("Constancia", "constancia", "", "  ", "Constancia de Estudios"):
            r = self.api("post", "/tipos/", {"nombre": nombre})
            self.assertEqual(r.status_code, 400, nombre)
        r = self.api("post", "/tipos/", {"nombre": "X", "copiar_de": 9999})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(TipoDocumento.objects.count(), 1)

    def test_no_pasa_de_99_documentos(self):
        for i in range(2, 100):
            TipoDocumento.objects.create(nombre=f"Tipo {i}", cuerpo="{nombre}")
        r = self.api("post", "/tipos/", {"nombre": "Uno de más"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("99", str(r.data["nombre"]))

    def test_una_secretaria_no_crea_documentos(self):
        r = self.api("post", "/tipos/", {"nombre": "X"}, usuario=self.sec1)
        self.assertEqual(r.status_code, 403)

    def test_un_documento_nuevo_ya_activado_se_puede_emitir(self):
        r = self.api("post", "/tipos/", {"nombre": "Nuevo"})
        tipo = TipoDocumento.objects.get(pk=r.data["id"])
        self.api("patch", f"/tipos/{tipo.pk}/", {"activo": True})
        e = self.emitir(tipo=tipo, estado_pago="pagado", recibo="R-1")
        self.assertEqual(e.status_code, 201, e.data)


class CamposTest(EditorBase):
    def nuevo(self, **extra):
        return self.api(
            "post",
            "/campos/",
            {"tipo_documento": self.tipo.pk, "clave": "grupo", "etiqueta": " Grupo ",
             "tipo": "texto", "requerido": False, **extra},
        )  # fmt: skip

    def test_crea_un_campo_al_final(self):
        r = self.nuevo()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data["orden"], r.data["etiqueta"]), (3, "Grupo"))
        self.assertEqual(
            self.api("get", "/tipos/").data[0]["campos"][-1]["clave"], "grupo"
        )

    def test_el_primer_campo_de_un_documento_vacio_tiene_orden_cero(self):
        vacio = TipoDocumento.objects.create(nombre="Vacío", cuerpo="{nombre}")
        r = self.nuevo(tipo_documento=vacio.pk)
        self.assertEqual(r.data["orden"], 0)

    def test_claves_invalidas_reservadas_o_repetidas(self):
        for clave in ("Grupo", "1grupo", "con espacio", "a-b", "", "x" * 41, "nombre",
                      "matricula", "rango_fechas", "semestre"):  # fmt: skip
            r = self.nuevo(clave=clave)
            self.assertEqual(r.status_code, 400, clave)
            self.assertIn("clave", r.data, clave)

    def test_el_mismo_nombre_de_clave_en_otro_documento_si_se_permite(self):
        otro = TipoDocumento.objects.create(nombre="Otro", cuerpo="{nombre}")
        self.assertEqual(
            self.nuevo(tipo_documento=otro.pk, clave="semestre").status_code, 201
        )

    def test_lista_de_opciones(self):
        r = self.nuevo(tipo="eleccion", opciones="solo una")
        self.assertEqual(r.status_code, 400)
        self.assertIn("opciones", r.data)
        r = self.nuevo(tipo="eleccion", opciones=" A \n\n B \n", valor_inicial="B")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["opciones"], "A\nB")

    def test_valor_inicial(self):
        r = self.nuevo(tipo="eleccion", opciones="A\nB", valor_inicial="C")
        self.assertEqual(r.status_code, 400)
        self.assertIn("valor_inicial", r.data)
        r = self.nuevo(valor_inicial="Muñeco ☃")
        self.assertEqual(r.status_code, 400)
        self.assertIn("valor_inicial", r.data)
        self.assertEqual(self.nuevo(valor_inicial="Ninguno").status_code, 201)

    def test_tipo_de_dato_desconocido_o_documento_inexistente(self):
        self.assertEqual(self.nuevo(tipo="magico").status_code, 400)
        self.assertEqual(self.nuevo(tipo_documento=9999).status_code, 400)

    def test_edita_etiqueta_obligatoriedad_y_valor_inicial(self):
        campo = CampoTipo.objects.get(clave="vacaciones")
        r = self.api(
            "patch", f"/campos/{campo.pk}/",
            {"etiqueta": "Periodo", "requerido": True, "valor_inicial": "Sin"},
        )  # fmt: skip
        self.assertEqual(r.status_code, 200, r.data)
        campo.refresh_from_db()
        self.assertEqual(
            (campo.etiqueta, campo.requerido, campo.valor_inicial),
            ("Periodo", True, "Sin"),
        )

    def test_la_clave_y_el_documento_no_cambian(self):
        campo = CampoTipo.objects.get(clave="vacaciones")
        otro = TipoDocumento.objects.create(nombre="Otro", cuerpo="{nombre}")
        self.assertEqual(
            self.api("patch", f"/campos/{campo.pk}/", {"clave": "otra"}).status_code,
            400,
        )
        self.assertEqual(
            self.api(
                "patch", f"/campos/{campo.pk}/", {"tipo_documento": otro.pk}
            ).status_code,
            400,
        )
        # el formulario manda todo: lo igual no estorba
        r = self.api(
            "patch", f"/campos/{campo.pk}/",
            {"clave": "vacaciones", "tipo_documento": self.tipo.pk, "etiqueta": "V"},
        )  # fmt: skip
        self.assertEqual(r.status_code, 200, r.data)

    def test_el_tipo_de_dato_cambia_solo_si_no_hay_documentos(self):
        campo = CampoTipo.objects.get(clave="vacaciones")
        r = self.api("patch", f"/campos/{campo.pk}/", {"tipo": "parrafo"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.emitir_con_campos().status_code, 201)
        r = self.api("patch", f"/campos/{campo.pk}/", {"tipo": "fecha"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("tipo", r.data)
        # lo demás sí se puede seguir ajustando
        r = self.api("patch", f"/campos/{campo.pk}/", {"etiqueta": "Nueva etiqueta"})
        self.assertEqual(r.status_code, 200)

    def test_quita_un_campo_que_nadie_usa(self):
        nuevo = self.nuevo().data["id"]
        r = self.api("delete", f"/campos/{nuevo}/")
        self.assertEqual(r.status_code, 204)
        self.assertFalse(CampoTipo.objects.filter(pk=nuevo).exists())

    def test_no_quita_un_campo_que_el_texto_usa(self):
        for clave in ("semestre", "vacaciones"):  # variable y bloque [si:]
            campo = CampoTipo.objects.get(clave=clave)
            r = self.api("delete", f"/campos/{campo.pk}/")
            self.assertEqual(r.status_code, 409, clave)
            self.assertIn("quita primero esa variable", r.data["detail"])
            self.assertTrue(CampoTipo.objects.filter(pk=campo.pk).exists())

    def test_no_quita_campos_si_ya_hay_documentos_de_ese_tipo(self):
        nuevo = self.nuevo().data["id"]
        self.assertEqual(self.emitir_con_campos().status_code, 201)
        r = self.api("delete", f"/campos/{nuevo}/")
        self.assertEqual(r.status_code, 409)
        self.assertIn("documentos emitidos", r.data["detail"])
        self.assertTrue(CampoTipo.objects.filter(pk=nuevo).exists())

    def test_una_secretaria_no_toca_campos(self):
        campo = CampoTipo.objects.get(clave="vacaciones")
        for metodo, ruta, datos in [
            ("post", "/campos/", {"clave": "x"}),
            ("patch", f"/campos/{campo.pk}/", {"etiqueta": "x"}),
            ("delete", f"/campos/{campo.pk}/", None),
        ]:
            r = self.api(metodo, ruta, datos, usuario=self.sec1)
            self.assertEqual(r.status_code, 403, (metodo, ruta))

    def test_no_hay_get_ni_put_de_campos(self):
        campo = CampoTipo.objects.get(clave="vacaciones")
        self.assertEqual(self.api("get", f"/campos/{campo.pk}/").status_code, 405)
        self.assertEqual(self.api("put", f"/campos/{campo.pk}/", {}).status_code, 405)


class OrdenTest(EditorBase):
    def ids(self):
        return list(
            CampoTipo.objects.filter(tipo_documento=self.tipo).values_list(
                "id", flat=True
            )
        )

    def test_reordena_todos_los_campos(self):
        ids = self.ids()
        nuevo = [ids[2], ids[0], ids[1]]
        r = self.api("post", f"/tipos/{self.tipo.pk}/orden-campos/", {"ids": nuevo})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([c["id"] for c in r.data], nuevo)
        claves = [c["clave"] for c in self.api("get", "/tipos/").data[0]["campos"]]
        self.assertEqual(claves, ["vacaciones", "semestre", "situacion"])

    def test_el_formulario_de_emision_sigue_el_orden_nuevo(self):
        ids = self.ids()
        self.api("post", f"/tipos/{self.tipo.pk}/orden-campos/", {"ids": ids[::-1]})
        visibles = self.cliente(self.sec1).get("/api/tipos/").data[0]["campos"]
        self.assertEqual(
            [c["clave"] for c in visibles], ["vacaciones", "situacion", "semestre"]
        )

    def test_listas_que_no_valen(self):
        ids = self.ids()
        malas = [None, "1,2,3", [], ids[:2], ids + [999], [ids[0]] * 3, ids + ids,
                 [str(i) for i in ids], [True, 2, 3], {"a": 1}]  # fmt: skip
        for mala in malas:
            r = self.api("post", f"/tipos/{self.tipo.pk}/orden-campos/", {"ids": mala})
            self.assertEqual(r.status_code, 400, mala)
        self.assertEqual(self.ids(), ids)

    def test_campos_de_otro_documento_no_valen(self):
        otro = TipoDocumento.objects.create(nombre="Otro", cuerpo="{nombre}")
        ajeno = CampoTipo.objects.create(tipo_documento=otro, clave="x", etiqueta="X")
        ids = self.ids()
        r = self.api(
            "post",
            f"/tipos/{self.tipo.pk}/orden-campos/",
            {"ids": ids[:2] + [ajeno.pk]},
        )
        self.assertEqual(r.status_code, 400)

    def test_una_secretaria_no_reordena(self):
        r = self.api(
            "post",
            f"/tipos/{self.tipo.pk}/orden-campos/",
            {"ids": self.ids()},
            usuario=self.sec1,
        )
        self.assertEqual(r.status_code, 403)


class VistaPreviaTest(EditorBase):
    def previa(self, cuerpo=None, **extra):
        datos = {} if cuerpo is None else {"cuerpo": cuerpo}
        return self.api(
            "post", f"/tipos/{self.tipo.pk}/vista-previa/", {**datos, **extra}
        )

    def previa_pdf(self, cuerpo=None, **extra):
        datos = {} if cuerpo is None else {"cuerpo": cuerpo}
        return self.api(
            "post", f"/tipos/{self.tipo.pk}/vista-previa-pdf/", {**datos, **extra}
        )

    def test_el_texto_sale_con_datos_de_muestra(self):
        r = self.previa()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["titulo"], "Constancia")
        self.assertIn("JUAN CARLOS PÉREZ HERNÁNDEZ", r.data["texto"])
        self.assertIn("semestre 5 de 10", r.data["texto"])
        self.assertIn(
            "Vacaciones: Texto de ejemplo.", r.data["texto"]
        )  # el bloque se ve
        self.assertIn("cargo", r.data["firmante"])

    def test_usa_el_borrador_sin_guardarlo(self):
        r = self.previa("Borrador <b>{nombre}</b>")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["texto"], "Borrador <b>JUAN CARLOS PÉREZ HERNÁNDEZ</b>")
        self.tipo.refresh_from_db()
        self.assertNotIn("Borrador", self.tipo.cuerpo)

    def test_un_borrador_con_errores_dice_por_que(self):
        r = self.previa("Hola {foo} y {nombre")
        self.assertEqual(r.status_code, 400)
        self.assertGreaterEqual(len(r.data["cuerpo"]), 1)
        self.assertEqual(self.previa(LARGO).status_code, 400)

    def test_el_pdf_es_una_hoja_real(self):
        r = self.previa_pdf("Texto {nombre}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertGreater(len(r.content), 2000)

    def test_el_pdf_en_formato_sencillo(self):
        r = self.previa_pdf(formato="sencillo")
        self.assertEqual(r.status_code, 200, getattr(r, "data", ""))
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(self.previa_pdf(formato="raro").status_code, 400)

    def test_un_borrador_malo_no_da_pdf(self):
        r = self.previa_pdf("Hola <b>")
        self.assertEqual(r.status_code, 400)
        self.assertIn("cuerpo", r.data)

    def test_la_vista_previa_no_deja_rastro(self):
        siguiente = Documento.siguiente_folio(self.tipo)
        self.previa()
        self.previa_pdf()
        self.assertEqual(Documento.objects.count(), 0)
        self.assertEqual(ArchivoPdf.objects.count(), 0)
        self.assertEqual(Documento.siguiente_folio(self.tipo), siguiente)

    def test_todos_los_tipos_de_campo_tienen_dato_de_muestra(self):
        tipo = TipoDocumento.objects.create(nombre="Todos", cuerpo="{nombre}")
        campos = [
            ("c_texto", T.TEXTO), ("c_parrafo", T.PARRAFO), ("fecha_inicio", T.FECHA),
            ("fecha_fin", T.FECHA), ("c_mes", T.MES_ANIO), ("c_num", T.NUMERO),
            ("c_prom", T.PROMEDIO), ("c_anio", T.ANIO), ("c_lista", T.ELECCION),
            ("c_sem", T.SEMESTRE),
        ]  # fmt: skip
        for orden, (clave, tp) in enumerate(campos):
            CampoTipo.objects.create(
                tipo_documento=tipo, clave=clave, etiqueta=clave, tipo=tp,
                opciones="uno\ndos" if tp == T.ELECCION else "", orden=orden,
            )  # fmt: skip
        cuerpo = "\n\n".join(f"{c}: {{{c}}}" for c, _ in campos) + "\n\n{rango_fechas}"
        r = self.api("patch", f"/tipos/{tipo.pk}/", {"cuerpo": cuerpo})
        self.assertEqual(r.status_code, 200, r.data)
        texto = self.api("post", f"/tipos/{tipo.pk}/vista-previa/", {}).data["texto"]
        self.assertIn("c_lista: uno", texto)
        self.assertIn("c_sem: 5", texto)
        self.assertIn(" de ", texto)  # el rango de fechas con letra

    def test_una_secretaria_no_ve_vistas_previas(self):
        for ruta in ("vista-previa", "vista-previa-pdf"):
            r = self.api(
                "post", f"/tipos/{self.tipo.pk}/{ruta}/", {}, usuario=self.sec1
            )
            self.assertEqual(r.status_code, 403, ruta)
