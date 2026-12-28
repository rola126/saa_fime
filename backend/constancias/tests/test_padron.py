import io
import zipfile
from datetime import timedelta
from functools import partial
from pathlib import Path

import openpyxl
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from acceso.models import Evento
from constancias import padron
from constancias.models import (
    Alumno,
    CampoTipo,
    CargaPadron,
    Documento,
    GrupoPermisos,
    Permisos,
    PlanEstudios,
    TipoDocumento,
)
from constancias.tests.test_gestion import GestionBase

E = Alumno.Estado
EJEMPLO = Path(__file__).parent / "datos" / "padron_ejemplo.xls"
ENCABEZADO = ["No.", "Matrícula", "Nombre", "Cuenta de Correo", "Estatus", "Grado"]


def hacer_xlsx(filas, ciclo="202620271", encabezado=ENCABEZADO, antes=4) -> bytes:
    """Un padrón en .xlsx con el mismo aspecto que el que exporta el sistema."""
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["UNIVERSIDAD DE PRUEBA"])
    hoja.append([None, f"Ciclo: {ciclo} "])
    hoja.append([None, "Fecha:20-dic.-2026  "])
    for _ in range(antes):
        hoja.append([])
    hoja.append(encabezado)
    for i, fila in enumerate(filas, 1):
        hoja.append([float(i), *fila])
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def fila(n, nombre=None, correo=None, estatus="AR", grado=4.0):
    matricula = f"2000{n:04d}"
    return (
        matricula,
        nombre or f"ALUMNO NUMERO {n}",
        correo if correo is not None else f"a{n}@uadec.edu.mx",
        estatus,
        grado,
    )


class LecturaTest(SimpleTestCase):
    def test_lee_el_xls_tal_como_lo_exporta_el_sistema(self):
        leido = padron.leer(EJEMPLO.read_bytes())
        self.assertEqual((leido.ciclo, leido.fecha), ("202620271", "20-dic.-2026"))
        self.assertEqual(len(leido.filas), 5)
        primero = leido.filas[0]
        self.assertEqual(
            (primero.matricula, primero.nombre, primero.estatus, primero.semestre),
            ("10000001", "PEREZ LOPEZ ANA MARIA", "AR", 4),
        )
        self.assertEqual(primero.correo, "ana.perez@uadec.edu.mx")
        self.assertEqual(leido.filas[1].nombre, "NUÑEZ DIAZ LUIS")
        self.assertEqual(leido.filas[2].correo, "")  # el padrón pone «-»
        self.assertEqual(leido.advertencias, [])

    def test_lee_tambien_xlsx(self):
        leido = padron.leer(hacer_xlsx([fila(1), fila(2)]))
        self.assertEqual([f.matricula for f in leido.filas], ["20000001", "20000002"])
        self.assertEqual(leido.ciclo, "202620271")

    def test_encuentra_el_encabezado_donde_este(self):
        leido = padron.leer(hacer_xlsx([fila(1)], antes=0))
        self.assertEqual(len(leido.filas), 1)
        leido = padron.leer(hacer_xlsx([fila(1)], antes=20))
        self.assertEqual(len(leido.filas), 1)

    def test_las_columnas_se_buscan_por_su_titulo_no_por_su_lugar(self):
        encabezado = ["Grado", "Estatus", "Nombre", "Matrícula", "Cuenta de Correo"]
        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.append(encabezado)
        hoja.append([6.0, "AI", "ROSA DIAZ", "20001111", "rosa@uadec.edu.mx"])
        salida = io.BytesIO()
        libro.save(salida)
        leido = padron.leer(salida.getvalue())
        alumno = leido.filas[0]
        self.assertEqual(
            (alumno.matricula, alumno.nombre, alumno.estatus, alumno.semestre),
            ("20001111", "ROSA DIAZ", "AI", 6),
        )

    def test_matricula_numerica_de_excel_no_lleva_punto_cero(self):
        libro = openpyxl.Workbook()
        hoja = libro.active
        hoja.append(["Matrícula", "Nombre"])
        hoja.append([90000001.0, "ANA"])
        salida = io.BytesIO()
        libro.save(salida)
        self.assertEqual(padron.leer(salida.getvalue()).filas[0].matricula, "90000001")

    def test_sin_las_columnas_de_matricula_y_nombre_se_rechaza(self):
        with self.assertRaisesMessage(padron.PadronInvalidoError, "Matrícula"):
            padron.leer(hacer_xlsx([], encabezado=["Folio", "Alumno"]))

    def test_un_archivo_que_no_es_excel_se_rechaza(self):
        with self.assertRaisesMessage(padron.PadronInvalidoError, "no es un Excel"):
            padron.leer(b"Matricula,Nombre\n1,ANA\n")

    def test_un_excel_danado_se_rechaza(self):
        for roto in (b"\xd0\xcf\x11\xe0" + b"x" * 50, b"PK\x03\x04" + b"x" * 50):
            with self.assertRaisesMessage(
                padron.PadronInvalidoError, "No se pudo leer"
            ):
                padron.leer(roto)

    def test_un_padron_sin_alumnos_se_rechaza(self):
        with self.assertRaisesMessage(padron.PadronInvalidoError, "ningún alumno"):
            padron.leer(hacer_xlsx([]))

    def test_un_archivo_enorme_se_rechaza(self):
        grande = b"\xd0\xcf\x11\xe0" + b"0" * padron.TAMANO_MAXIMO
        with self.assertRaisesMessage(padron.PadronInvalidoError, "demasiado grande"):
            padron.leer(grande)

    def test_un_excel_chico_que_se_infla_no_se_acaba_la_memoria(self):
        def con_hoja(hoja: bytes) -> bytes:
            salida = io.BytesIO()
            with (
                zipfile.ZipFile(io.BytesIO(hacer_xlsx([fila(1)]))) as bueno,
                zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as trampa,
            ):
                for parte in bueno.namelist():
                    es_la_hoja = parte.endswith("sheet1.xml")
                    trampa.writestr(parte, hoja if es_la_hoja else bueno.read(parte))
            return salida.getvalue()

        xml = (
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/'
            'main"><sheetData>{}</sheetData></worksheet>'
        )
        for nombre, renglones in {
            "pesa mucho al abrirlo": " " * padron.DESCOMPRIMIDO_MAXIMO,
            "trae demasiadas celdas": "<row/>" * padron.ETIQUETAS_MAXIMO,
            "se salta hasta un renglón lejano": '<row r="999999999"/>',
            "cada renglón mide miles de columnas": '<row><c r="XFD1"/></row>' * 500,
        }.items():
            trampa = con_hoja(xml.format(renglones).encode())
            self.assertLess(len(trampa), 50_000)
            with (
                self.subTest(nombre),
                self.assertRaisesMessage(padron.PadronInvalidoError, "No se pudo leer"),
            ):
                padron.leer(trampa)

    def test_un_grado_imposible_se_ignora(self):
        leido = padron.leer(hacer_xlsx([fila(1, grado="inf")]))
        self.assertIsNone(leido.filas[0].semestre)

    def test_filas_invalidas_y_repetidas_se_omiten_y_se_avisa(self):
        leido = padron.leer(
            hacer_xlsx(
                [
                    fila(1),
                    ("ABC", "SIN MATRICULA VALIDA", "x@uadec.edu.mx", "AR", 3.0),
                    fila(1, nombre="REPETIDO"),
                    ("20009999", "", "x@uadec.edu.mx", "AR", 3.0),
                    fila(2),
                ]
            )
        )
        self.assertEqual([f.matricula for f in leido.filas], ["20000001", "20000002"])
        self.assertEqual(leido.filas[0].nombre, "ALUMNO NUMERO 1")  # la primera gana
        avisos = " ".join(leido.advertencias)
        self.assertIn("2 fila(s) no se leyeron", avisos)
        self.assertIn("1 matrícula(s) venían repetidas", avisos)

    def test_correos_invalidos_o_guion_quedan_vacios(self):
        leido = padron.leer(
            hacer_xlsx([fila(1, correo="-"), fila(2, correo="no es correo"), fila(3)])
        )
        self.assertEqual([f.correo for f in leido.filas][:2], ["", ""])
        self.assertEqual(leido.filas[2].correo, "a3@uadec.edu.mx")

    def test_el_correo_se_guarda_en_minusculas(self):
        leido = padron.leer(hacer_xlsx([fila(1, correo="Ana.Perez@UADEC.edu.mx")]))
        self.assertEqual(leido.filas[0].correo, "ana.perez@uadec.edu.mx")

    def test_grados_fuera_de_rango_o_vacios_quedan_sin_semestre(self):
        leido = padron.leer(
            hacer_xlsx([fila(1, grado=""), fila(2, grado=0.0), fila(3, grado=99.0)])
        )
        self.assertEqual([f.semestre for f in leido.filas], [None, None, None])

    def test_avisa_de_nombres_posiblemente_cortados(self):
        largo = "A" * 40
        leido = padron.leer(hacer_xlsx([fila(1, nombre=largo), fila(2)]))
        self.assertTrue(
            any("miden 40 caracteres o más" in a for a in leido.advertencias)
        )

    def test_avisa_de_estatus_desconocidos(self):
        leido = padron.leer(hacer_xlsx([fila(1, estatus="ZZ"), fila(2), fila(3)]))
        self.assertTrue(any("«ZZ» (1)" in a for a in leido.advertencias))

    def test_avisa_de_nombres_que_el_pdf_no_dibuja(self):
        leido = padron.leer(hacer_xlsx([fila(1, nombre="ŁUIS PEREZ")]))
        self.assertTrue(any("no puede imprimir" in a for a in leido.advertencias))


class CargaTest(TestCase):
    def cargar(self, filas, reactivar=(), **extra):
        leido = padron.leer(hacer_xlsx(filas, **{"ciclo": "202620271", **extra}))
        from django.contrib.auth.models import User

        usuario = User.objects.get_or_create(username="admin")[0]
        return padron.cargar(
            leido, usuario=usuario, archivo="padron.xls", reactivar=reactivar
        )

    def test_la_primera_carga_crea_a_todos(self):
        carga = self.cargar([fila(1), fila(2, estatus="AI", grado=6.0)])
        self.assertEqual(
            (carga.nuevos, carga.actualizados, carga.desactivados), (2, 0, 0)
        )
        alumno = Alumno.objects.get(matricula="20000002")
        self.assertEqual(
            (alumno.nombre, alumno.nombre_padron, alumno.estatus, alumno.semestre),
            ("ALUMNO NUMERO 2", "ALUMNO NUMERO 2", "AI", 6),
        )
        self.assertEqual((alumno.carrera, alumno.plan), ("", ""))
        self.assertEqual(alumno.estado, E.ACTIVO)
        self.assertEqual(alumno.situacion, "irregular")

    def test_cargar_otra_vez_lo_mismo_no_duplica_ni_cambia_nada(self):
        self.cargar([fila(1), fila(2)])
        carga = self.cargar([fila(1), fila(2)])
        self.assertEqual(Alumno.objects.count(), 2)
        self.assertEqual(
            (carga.nuevos, carga.actualizados, carga.sin_cambios, carga.desactivados),
            (0, 0, 2, 0),
        )
        self.assertEqual(CargaPadron.objects.count(), 2)

    def test_actualiza_semestre_estatus_y_correo_de_quien_ya_existe(self):
        self.cargar([fila(1, grado=4.0, estatus="AR")])
        carga = self.cargar(
            [fila(1, grado=5.0, estatus="AI", correo="nuevo@uadec.edu.mx")]
        )
        alumno = Alumno.objects.get()
        self.assertEqual(
            (alumno.semestre, alumno.estatus, alumno.correo),
            (5, "AI", "nuevo@uadec.edu.mx"),
        )
        self.assertEqual((carga.nuevos, carga.actualizados), (0, 1))

    def test_un_correo_que_el_padron_ya_no_trae_no_se_borra(self):
        self.cargar([fila(1, correo="ana@uadec.edu.mx")])
        self.cargar([fila(1, correo="-")])
        self.assertEqual(Alumno.objects.get().correo, "ana@uadec.edu.mx")

    def test_la_carrera_y_el_plan_que_ya_tenia_no_se_tocan(self):
        self.cargar([fila(1)])
        Alumno.objects.update(carrera="IMTC", plan="A34")
        self.cargar([fila(1, grado=7.0)])
        alumno = Alumno.objects.get()
        self.assertEqual(
            (alumno.carrera, alumno.plan, alumno.semestre), ("IMTC", "A34", 7)
        )

    def test_un_nombre_corregido_con_acentos_no_se_pisa(self):
        self.cargar([fila(1, nombre="PEREZ LOPEZ ANA")])
        Alumno.objects.update(nombre="PÉREZ LÓPEZ ANA")  # corrección al emitir
        self.cargar([fila(1, nombre="PEREZ LOPEZ ANA", grado=5.0)])
        self.assertEqual(Alumno.objects.get().nombre, "PÉREZ LÓPEZ ANA")

    def test_un_nombre_que_el_padron_cambia_si_se_actualiza(self):
        self.cargar([fila(1, nombre="PEREZ LOPEZ ANA")])
        self.cargar([fila(1, nombre="PEREZ LOPEZ ANA MARIA")])
        self.assertEqual(Alumno.objects.get().nombre, "PEREZ LOPEZ ANA MARIA")

    def test_un_alumno_de_antes_del_padron_toma_el_nombre_del_padron(self):
        Alumno.objects.create(
            matricula="20000001", nombre="ANA LOPEZ PEREZ", carrera="IMTC", plan="A34"
        )
        self.cargar([fila(1, nombre="LOPEZ PEREZ ANA")])
        alumno = Alumno.objects.get()
        self.assertEqual(
            (alumno.nombre, alumno.nombre_padron), ("LOPEZ PEREZ ANA",) * 2
        )
        self.assertEqual(alumno.carrera, "IMTC")

    def test_el_mismo_nombre_con_otros_acentos_solo_se_anota(self):
        Alumno.objects.create(matricula="20000001", nombre="PÉREZ ANA", carrera="X")
        self.cargar([fila(1, nombre="PEREZ ANA")])
        alumno = Alumno.objects.get()
        self.assertEqual(
            (alumno.nombre, alumno.nombre_padron), ("PÉREZ ANA", "PEREZ ANA")
        )

    # --- quien deja de aparecer ---------------------------------------------
    def padron_y_se_van(self, estrategia="despues", **grados):
        """Carga 1, 2 y 3 (cada una con su grado); luego solo la 1: las demás se van."""
        self.cargar(
            [
                fila(1),
                fila(2, grado=grados.get("g2", 10.0)),
                fila(3, grado=grados.get("g3", 5.0)),
            ]
        )
        leido = padron.leer(hacer_xlsx([fila(1)]))
        from django.contrib.auth.models import User

        usuario = User.objects.get(username="admin")
        return padron.cargar(
            leido, usuario=usuario, archivo="p.xls", al_irse=estrategia
        )

    def estados(self):
        return dict(Alumno.objects.values_list("matricula", "estado"))

    def test_por_omision_quien_se_va_queda_por_clasificar(self):
        carga = self.padron_y_se_van()
        self.assertEqual(carga.desactivados, 2)
        self.assertEqual(
            self.estados(),
            {
                "20000001": E.ACTIVO,
                "20000002": E.POR_CLASIFICAR,
                "20000003": E.POR_CLASIFICAR,
            },
        )

    def test_se_puede_decidir_que_todos_son_egresados_o_todos_bajas(self):
        self.padron_y_se_van("egresados")
        self.assertEqual(self.estados()["20000003"], E.EGRESADO)
        Alumno.objects.all().delete()
        self.padron_y_se_van("bajas")
        self.assertEqual(self.estados()["20000002"], E.BAJA)

    def test_segun_el_semestre_de_noveno_en_adelante_es_egresado(self):
        self.padron_y_se_van("semestre", g2=10.0, g3=5.0)
        self.assertEqual(self.estados()["20000002"], E.EGRESADO)
        self.assertEqual(self.estados()["20000003"], E.BAJA)

    def test_con_constancia_de_terminacion_emitida_es_egresado(self):
        # (sin semestre alto y sin elegir: igual se sabe que terminó)
        self.cargar([fila(1), fila(2, grado=3.0)])
        terminacion = TipoDocumento.objects.create(
            folio_prefijo="SACAD",
            nombre="Terminación",
            cuerpo="{nombre}",
            acepta_planes_inactivos=True,
        )
        from django.contrib.auth.models import User

        Documento.objects.create(
            folio="T-1", codigo="CODIGO0001", tipo=terminacion,
            alumno=Alumno.objects.get(matricula="20000002"),
            emitido_por=User.objects.get(username="admin"), datos={},
        )  # fmt: skip
        leido = padron.leer(hacer_xlsx([fila(1)]))
        padron.cargar(
            leido, usuario=User.objects.get(username="admin"), archivo="p.xls"
        )
        self.assertEqual(self.estados()["20000002"], E.EGRESADO)

    def test_quien_ya_estaba_clasificado_no_cambia_al_seguir_ausente(self):
        self.padron_y_se_van("bajas")
        Alumno.objects.filter(matricula="20000002").update(estado=E.EGRESADO)
        self.cargar([fila(1)])
        self.assertEqual(self.estados()["20000002"], E.EGRESADO)
        self.assertEqual(self.estados()["20000003"], E.BAJA)

    # --- quien vuelve a aparecer: se pregunta, no se reactiva solo -------------
    def test_quien_vuelve_a_aparecer_no_se_reactiva_solo(self):
        self.padron_y_se_van("bajas")
        carga = self.cargar([fila(1), fila(2)])
        self.assertEqual(self.estados()["20000002"], E.BAJA)
        self.assertEqual(self.estados()["20000003"], E.BAJA)
        self.assertEqual(carga.reactivados, 0)

    def test_si_se_elige_reactivarlo_vuelve_a_estar_activo(self):
        self.padron_y_se_van("bajas")
        carga = self.cargar([fila(1), fila(2), fila(3)], reactivar=["20000002"])
        self.assertEqual(self.estados()["20000002"], E.ACTIVO)
        self.assertEqual(self.estados()["20000003"], E.BAJA)  # no se eligió
        self.assertEqual(carga.reactivados, 1)

    def test_conserva_su_estado_pero_actualiza_sus_datos(self):
        self.padron_y_se_van("egresados")
        self.cargar([fila(1), fila(2, grado=9.0, correo="nuevo@uadec.edu.mx")])
        alumno = Alumno.objects.get(matricula="20000002")
        self.assertEqual(alumno.estado, E.EGRESADO)
        self.assertEqual((alumno.semestre, alumno.correo), (9, "nuevo@uadec.edu.mx"))

    def test_se_anota_que_dia_cambio_de_estado(self):
        """De ahí sale a quién falta cobrarle la baja o el reingreso."""

        def cambios():
            return dict(Alumno.objects.values_list("matricula", "cambio"))

        hoy = timezone.localdate()
        self.cargar([fila(1), fila(2)])
        self.assertEqual(set(cambios().values()), {None})  # nuevos: no reingresan
        self.cargar([fila(1)])
        self.assertEqual(cambios(), {"20000001": None, "20000002": hoy})
        Alumno.objects.update(cambio=None)
        self.cargar([fila(1), fila(2)])  # reaparece, pero nadie lo reactivó
        self.assertEqual(set(cambios().values()), {None})
        self.cargar([fila(1), fila(2)], reactivar=["20000002"])
        self.assertEqual(cambios(), {"20000001": None, "20000002": hoy})

    def test_reactivar_solo_vale_para_quien_reaparece_siendo_inactivo(self):
        self.padron_y_se_van("bajas")
        # 20000003 no viene en el archivo; 20000001 ya está activo; 99999999 no existe
        carga = self.cargar(
            [fila(1), fila(2)], reactivar=["20000003", "20000001", "99999999"]
        )
        self.assertEqual(self.estados()["20000003"], E.BAJA)
        self.assertEqual(self.estados()["20000001"], E.ACTIVO)
        self.assertNotIn("99999999", self.estados())
        self.assertEqual(carga.reactivados, 0)

    def test_la_vista_previa_lista_a_los_que_reaparecen_y_no_cambia_nada(self):
        self.padron_y_se_van("bajas")
        Alumno.objects.filter(matricula="20000003").update(estado=E.EGRESADO)
        leido = padron.leer(
            hacer_xlsx([fila(1), fila(3, grado=5.0), fila(2, grado=10.0)])
        )
        resumen = padron.resumen(leido, padron.comparar(leido))
        self.assertEqual(resumen["reaparecen"], 2)
        self.assertEqual(
            [
                (r["matricula"], r["estado"], r["estado_etiqueta"])
                for r in resumen["reaparecidos"]
            ],
            [
                ("20000002", "baja", "Baja"),
                ("20000003", "egresado", "Egresado"),
            ],
        )
        self.assertEqual(resumen["nuevos"] + resumen["cambian"], 0)
        # La vista previa no guarda nada.
        self.assertEqual(self.estados()["20000002"], E.BAJA)

    def test_la_vista_previa_lista_a_todos_los_que_reaparecen_no_solo_ejemplos(self):
        total = padron.EJEMPLOS + 10
        self.cargar([fila(i) for i in range(1, total + 2)])
        Alumno.objects.update(estado=E.BAJA)
        leido = padron.leer(hacer_xlsx([fila(i) for i in range(1, total + 2)]))
        resumen = padron.resumen(leido, padron.comparar(leido))
        self.assertEqual(len(resumen["reaparecidos"]), total + 1)

    # --- seguridad ------------------------------------------------------------
    def test_desactivar_a_muchos_exige_confirmacion_y_no_toca_nada_sin_ella(self):
        self.cargar([fila(i) for i in range(1, 41)])
        leido = padron.leer(hacer_xlsx([fila(1)]))
        from django.contrib.auth.models import User

        usuario = User.objects.get(username="admin")
        with self.assertRaises(padron.BajasMasivasError) as contexto:
            padron.cargar(leido, usuario=usuario, archivo="p.xls")
        self.assertEqual(
            (contexto.exception.bajas, contexto.exception.activos), (39, 40)
        )
        self.assertEqual(Alumno.objects.filter(estado=E.ACTIVO).count(), 40)
        self.assertEqual(CargaPadron.objects.count(), 1)  # solo la primera
        padron.cargar(leido, usuario=usuario, archivo="p.xls", confirmar_bajas=True)
        self.assertEqual(Alumno.objects.filter(estado=E.ACTIVO).count(), 1)

    def test_pocas_bajas_no_piden_confirmacion(self):
        self.cargar([fila(i) for i in range(1, 11)])
        self.cargar([fila(1)])  # se van 9 de 10, pero son pocos
        self.assertEqual(Alumno.objects.filter(estado=E.ACTIVO).count(), 1)

    def test_avisa_si_el_padron_es_de_un_ciclo_anterior(self):
        self.cargar([fila(1)], ciclo="202620271")
        leido = padron.leer(hacer_xlsx([fila(1)], ciclo="202520262"))
        padron.comparar(leido)
        self.assertTrue(any("anterior al último" in a for a in leido.advertencias))

    def test_la_vista_previa_no_guarda_nada(self):
        leido = padron.leer(hacer_xlsx([fila(1), fila(2)]))
        resumen = padron.resumen(leido, padron.comparar(leido))
        self.assertEqual((resumen["total"], resumen["nuevos"]), (2, 2))
        self.assertEqual(Alumno.objects.count(), 0)
        self.assertEqual(CargaPadron.objects.count(), 0)

    def test_la_vista_previa_cuenta_cada_estrategia(self):
        self.cargar([fila(1), fila(2, grado=10.0), fila(3, grado=5.0)])
        leido = padron.leer(hacer_xlsx([fila(1)]))
        resumen = padron.resumen(leido, padron.comparar(leido))
        self.assertEqual(resumen["bajas"], 2)
        self.assertEqual(
            resumen["al_irse"]["semestre"],
            {"egresados": 1, "bajas": 1, "por_clasificar": 0},
        )
        self.assertEqual(
            resumen["al_irse"]["despues"],
            {"egresados": 0, "bajas": 0, "por_clasificar": 2},
        )
        self.assertEqual(resumen["al_irse"]["egresados"]["egresados"], 2)


class SinLimites:
    """Estas pruebas hacen muchas peticiones como el mismo usuario; el contador del
    límite por minuto se comparte en toda la corrida y haría fallar a las que siguen."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)


class PadronApiTest(SinLimites, GestionBase):
    def subir(self, contenido, ruta="padron-vista-previa", usuario=None, **extra):
        archivo = SimpleUploadedFile("Padron.xlsx", contenido)
        cliente = self.cliente(usuario or self.admin)
        return cliente.post(
            f"/api/gestion/alumnos/{ruta}/",
            {"archivo": archivo, **extra},
            format="multipart",
        )

    def cargar(self, filas, **extra):
        r = self.subir(hacer_xlsx(filas), "padron-importar", **extra)
        self.assertEqual(r.status_code, 201, r.data)
        return r

    def test_solo_el_administrador_entra(self):
        for metodo, ruta in (
            ("get", "/alumnos/"),
            ("get", "/alumnos/resumen/"),
            ("post", "/alumnos/padron-vista-previa/"),
            ("post", "/alumnos/padron-importar/"),
            ("post", "/alumnos/clasificar/"),
            ("post", "/alumnos/cambiar-carrera/"),
        ):
            anonimo = getattr(self.cliente(), metodo)(f"/api/gestion{ruta}")
            self.assertEqual(anonimo.status_code, 401, ruta)
            secretaria = getattr(self.cliente(self.sec1), metodo)(f"/api/gestion{ruta}")
            self.assertEqual(secretaria.status_code, 403, ruta)

    def test_vista_previa_resume_y_no_guarda(self):
        r = self.subir(hacer_xlsx([fila(1), fila(2, estatus="AI")]))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["archivo"], "Padron.xlsx")
        self.assertEqual(
            (r.data["total"], r.data["nuevos"], r.data["bajas"]), (2, 2, 0)
        )
        self.assertEqual(r.data["ciclo"], "202620271")
        self.assertEqual(
            {e["codigo"]: e["total"] for e in r.data["por_estatus"]}, {"AR": 1, "AI": 1}
        )
        self.assertEqual(Alumno.objects.count(), 0)

    def test_importar_crea_y_deja_bitacora(self):
        r = self.cargar([fila(1), fila(2)])
        self.assertEqual((r.data["nuevos"], r.data["usuario"]), (2, "admin"))
        self.assertEqual(Alumno.objects.count(), 2)

    def test_sin_archivo_o_con_un_archivo_malo_es_400_con_el_motivo(self):
        r = self.cliente(self.admin).post(
            "/api/gestion/alumnos/padron-vista-previa/", {}, format="multipart"
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("archivo", r.data)
        r = self.subir(b"esto no es un excel")
        self.assertEqual(r.status_code, 400)
        self.assertIn("no es un Excel", r.data["archivo"][0])

    def test_un_archivo_enorme_se_rechaza_antes_de_leerlo(self):
        r = self.subir(b"0" * (padron.TAMANO_MAXIMO + 1))
        self.assertEqual(r.status_code, 400)
        self.assertIn("demasiado grande", str(r.data["archivo"]))

    def test_bajas_masivas_piden_confirmar_y_con_ella_pasan(self):
        self.cargar([fila(i) for i in range(1, 41)])
        r = self.subir(hacer_xlsx([fila(1)]), "padron-importar")
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.data["requiere_confirmar_bajas"])
        self.assertIn("39 de 40", r.data["detail"])
        self.assertEqual(Alumno.objects.filter(estado=E.ACTIVO).count(), 40)
        previa = self.subir(hacer_xlsx([fila(1)]))
        self.assertTrue(previa.data["requiere_confirmar_bajas"])
        self.cargar([fila(1)], confirmar_bajas="true", al_irse="egresados")
        self.assertEqual(Alumno.objects.filter(estado=E.EGRESADO).count(), 39)

    def test_reaparecidos_en_la_vista_previa_y_reactivar_al_cargar(self):
        self.cargar([fila(1), fila(2), fila(3)])
        Alumno.objects.filter(matricula__in=["20000002", "20000003"]).update(
            estado=E.BAJA
        )
        previa = self.subir(hacer_xlsx([fila(1), fila(2), fila(3)]))
        self.assertEqual(previa.status_code, 200, previa.data)
        self.assertEqual(previa.data["reaparecen"], 2)
        self.assertEqual(
            {r["matricula"]: r["estado_etiqueta"] for r in previa.data["reaparecidos"]},
            {"20000002": "Baja", "20000003": "Baja"},
        )
        # Cargar sin elegir a nadie no reactiva a nadie.
        self.cargar([fila(1), fila(2), fila(3)])
        self.assertEqual(Alumno.objects.filter(estado=E.BAJA).count(), 2)
        # Eligiendo a uno (el campo se repite en el formulario), solo ese vuelve.
        r = self.subir(
            hacer_xlsx([fila(1), fila(2), fila(3)]),
            "padron-importar",
            reactivar=["20000002"],
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["reactivados"], 1)
        self.assertEqual(
            dict(Alumno.objects.values_list("matricula", "estado")),
            {"20000001": E.ACTIVO, "20000002": E.ACTIVO, "20000003": E.BAJA},
        )

    def test_la_estrategia_no_valida_es_400(self):
        r = self.subir(hacer_xlsx([fila(1)]), "padron-importar", al_irse="cualquiera")
        self.assertEqual(r.status_code, 400)
        self.assertIn("al_irse", r.data)

    # --- listado, búsqueda y clasificación ------------------------------------
    def lista(self, **params):
        r = self.api(
            "get", "/alumnos/?" + "&".join(f"{k}={v}" for k, v in params.items())
        )
        self.assertEqual(r.status_code, 200, r.data)
        return r

    def prueba_con_alumnos(self):
        self.cargar(
            [
                fila(1, nombre="PEREZ LOPEZ ANA"),
                fila(2, nombre="NUÑEZ DIAZ LUIS"),
                fila(3),
            ]
        )
        self.cargar(
            [fila(1, nombre="PEREZ LOPEZ ANA")], confirmar_bajas="true"
        )  # 2 y 3 se van

    def test_el_listado_trae_activos_y_se_filtra_por_estado(self):
        self.prueba_con_alumnos()
        self.assertEqual(
            [a["matricula"] for a in self.lista().data["results"]], ["20000001"]
        )
        self.assertEqual(self.lista(estado="por_clasificar").data["count"], 2)
        self.assertEqual(self.lista(estado="todos").data["count"], 3)
        self.assertEqual(self.lista(estado="egresados").data["count"], 0)

    def test_busca_por_matricula_o_por_nombre_sin_importar_mayusculas_ni_acentos(self):
        self.prueba_con_alumnos()
        for q in ("2000000", "nuñez", "NUNEZ DIAZ", "diaz nunez"):
            r = self.lista(estado="todos", q=q)
            self.assertGreaterEqual(r.data["count"], 1, q)
        self.assertEqual(self.lista(estado="todos", q="20000002").data["count"], 1)
        self.assertEqual(self.lista(estado="todos", q="zzz").data["count"], 0)

    def test_el_listado_va_por_paginas(self):
        self.cargar([fila(i) for i in range(1, 61)])
        r = self.lista()
        self.assertEqual((r.data["count"], len(r.data["results"])), (60, 50))
        self.assertIsNotNone(r.data["next"])
        self.assertEqual(len(self.lista(page=2).data["results"]), 10)

    def test_resumen_cuenta_por_estado_y_trae_la_ultima_carga(self):
        self.prueba_con_alumnos()
        r = self.api("get", "/alumnos/resumen/")
        self.assertEqual(
            {
                k: r.data[k]
                for k in ("total", "activos", "egresados", "bajas", "por_clasificar")
            },
            {"total": 3, "activos": 1, "egresados": 0, "bajas": 0, "por_clasificar": 2},
        )
        self.assertEqual(r.data["ultima_carga"]["ciclo"], "202620271")
        self.assertEqual(r.data["ultima_carga"]["desactivados"], 2)

    def test_resumen_sin_padron(self):
        r = self.api("get", "/alumnos/resumen/")
        self.assertEqual((r.data["total"], r.data["ultima_carga"]), (0, None))

    def test_se_cambia_el_estado_de_un_alumno(self):
        self.prueba_con_alumnos()
        alumno = Alumno.objects.get(matricula="20000002")
        r = self.api("patch", f"/alumnos/{alumno.pk}/", {"estado": "egresado"})
        self.assertEqual(r.status_code, 200, r.data)
        alumno.refresh_from_db()
        self.assertEqual(alumno.estado, E.EGRESADO)

    def test_solo_se_edita_el_estado(self):
        self.prueba_con_alumnos()
        alumno = Alumno.objects.get(matricula="20000001")
        self.api(
            "patch", f"/alumnos/{alumno.pk}/", {"nombre": "OTRO", "matricula": "1"}
        )
        alumno.refresh_from_db()
        self.assertEqual(
            (alumno.nombre, alumno.matricula), ("PEREZ LOPEZ ANA", "20000001")
        )
        self.assertEqual(
            self.api("patch", f"/alumnos/{alumno.pk}/", {"estado": "otro"}).status_code,
            400,
        )

    def test_no_se_borra_a_nadie(self):
        self.prueba_con_alumnos()
        alumno = Alumno.objects.first()
        self.assertEqual(self.api("delete", f"/alumnos/{alumno.pk}/").status_code, 405)

    def test_clasificar_en_bloque_solo_toca_a_los_inactivos(self):
        self.prueba_con_alumnos()
        ids = list(Alumno.objects.values_list("pk", flat=True))
        r = self.api("post", "/alumnos/clasificar/", {"ids": ids, "estado": "baja"})
        self.assertEqual(r.data["actualizados"], 2)  # el activo no se toca
        self.assertEqual(self.api("get", "/alumnos/resumen/").data["bajas"], 2)
        self.assertEqual(Alumno.objects.get(matricula="20000001").estado, E.ACTIVO)

    def test_se_cambia_la_carrera_de_varios_y_queda_la_anterior(self):
        self.cargar([fila(1), fila(2), fila(3)])
        Alumno.objects.filter(matricula="20000002").update(carrera="OTRA", plan="B1")
        self.assertEqual(self.lista(estado="sin_carrera").data["count"], 2)
        ids = list(
            Alumno.objects.exclude(matricula="20000003").values_list("pk", flat=True)
        )
        cuerpo = {"ids": ids, "plan": self.plan.pk}
        r = self.api("post", "/alumnos/cambiar-carrera/", cuerpo)
        self.assertEqual((r.status_code, r.data), (200, {"actualizados": 2}))
        self.assertEqual(
            list(Alumno.objects.order_by("matricula").values_list("carrera", "plan")),
            [("IMTC", "A34"), ("IMTC", "A34"), ("", "")],
        )
        self.assertEqual(self.api("get", "/alumnos/resumen/").data["sin_carrera"], 1)
        eventos = Evento.objects.filter(accion="Cambió la carrera de alumnos")
        detalle = eventos.get().detalle
        self.assertEqual(detalle, "2 en total. Antes: 20000002 (OTRA, plan B1)")
        # Repetirlo no cambia nada ni se anota otra vez.
        r = self.api("post", "/alumnos/cambiar-carrera/", cuerpo)
        self.assertEqual(r.data["actualizados"], 0)
        self.assertEqual(eventos.count(), 1)

    def test_control_escolar_y_academica_cambian_carrera_y_estado(self):
        self.cargar([fila(1)])
        alumno = Alumno.objects.get()
        cuerpo = {"ids": [alumno.pk], "plan": self.plan.pk}
        for nombre in ("Control Escolar", "Secretaría Académica"):
            Alumno.objects.update(carrera="", plan="", estado=E.ACTIVO)
            quien = User.objects.create_user(nombre[:7], password="x")
            propios = Permisos.objects.create(usuario=quien)
            propios.grupos.add(GrupoPermisos.objects.get(nombre=nombre))
            pide = partial(self.api, usuario=quien)
            self.assertEqual(pide("get", "/alumnos/").data["count"], 1)
            self.assertEqual(pide("get", "/alumnos/resumen/").status_code, 200)
            r = pide("post", "/alumnos/cambiar-carrera/", cuerpo)
            self.assertEqual(r.data, {"actualizados": 1})
            uno = f"/alumnos/{alumno.pk}/"
            r = pide("patch", uno, {"estado": "baja"})
            self.assertEqual(r.data["estado"], E.BAJA)
            varios = {"ids": [alumno.pk], "estado": "egresado"}
            r = pide("post", "/alumnos/clasificar/", varios)
            self.assertEqual(r.data, {"actualizados": 1})
            # El padrón sigue siendo del administrador.
            for ruta in ("importar", "vista-previa"):
                r = pide("post", f"/alumnos/padron-{ruta}/", {})
                self.assertEqual(r.status_code, 403, ruta)
            # Si se le quita entrar a Trámites, tampoco.
            propios.quitados = ["usa_tramites"]
            propios.save()
            r = pide("post", "/alumnos/cambiar-carrera/", cuerpo)
            self.assertEqual(r.status_code, 403)
            r = pide("patch", uno, {"estado": "activo"})
            self.assertEqual(r.status_code, 403)

    def test_la_carrera_sale_del_catalogo(self):
        self.cargar([fila(1)])
        ids = [Alumno.objects.get().pk]
        for cuerpo in ({"ids": ids, "plan": 0}, {"ids": ids}, {"plan": self.plan.pk}):
            r = self.api("post", "/alumnos/cambiar-carrera/", cuerpo)
            self.assertEqual(r.status_code, 400, cuerpo)
        self.assertEqual(Alumno.objects.get().carrera, "")

    def test_a_mano_tambien_se_anota_el_dia_y_solo_si_de_verdad_cambio(self):
        self.cargar([fila(1), fila(2)])
        a, b = Alumno.objects.order_by("matricula")
        ayer = timezone.localdate() - timedelta(days=1)

        def dia(alumno):
            return Alumno.objects.values_list("cambio", flat=True).get(pk=alumno.pk)

        self.api("patch", f"/alumnos/{a.pk}/", {"estado": "activo"})
        self.assertIsNone(dia(a))
        self.api("patch", f"/alumnos/{a.pk}/", {"estado": "baja"})
        self.assertEqual(dia(a), timezone.localdate())
        Alumno.objects.update(estado="baja", cambio=ayer)
        datos = {"ids": [a.pk, b.pk], "estado": "baja"}
        r = self.api("post", "/alumnos/clasificar/", datos)
        self.assertEqual((r.data["actualizados"], dia(a)), (0, ayer))
        self.api("post", "/alumnos/clasificar/", {**datos, "estado": "egresado"})
        self.assertEqual(dia(b), timezone.localdate())

    def test_clasificar_no_activa_a_nadie_y_valida_lo_que_recibe(self):
        self.prueba_con_alumnos()
        ids = list(Alumno.objects.values_list("pk", flat=True))
        for cuerpo in (
            {"ids": ids, "estado": "activo"},
            {"ids": [], "estado": "baja"},
            {"ids": ["x"], "estado": "baja"},
            {"estado": "baja"},
        ):
            self.assertEqual(
                self.api("post", "/alumnos/clasificar/", cuerpo).status_code,
                400,
                cuerpo,
            )

    # --- lo que ve el formulario -------------------------------------------------
    def test_el_formulario_sabe_si_hay_padron(self):
        self.assertFalse(self.cliente(self.sec1).get("/api/padron/").data["cargado"])
        self.cargar([fila(1)])
        r = self.cliente(self.sec1).get("/api/padron/")
        self.assertEqual((r.data["cargado"], r.data["ciclo"]), (True, "202620271"))
        self.assertEqual(self.cliente().get("/api/padron/").status_code, 401)

    def test_la_consulta_por_matricula_trae_lo_del_padron(self):
        self.cargar([fila(1, estatus="AI", grado=6.0)])
        r = self.cliente(self.sec1).get("/api/alumnos/20000001/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            (r.data["estado"], r.data["semestre"], r.data["situacion"]),
            ("activo", 6, "irregular"),
        )
        self.assertNotIn("correo", r.data)


class EmitirConPadronTest(SinLimites, GestionBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.terminacion = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Terminación", cuerpo="{nombre}",
            acepta_planes_inactivos=True,
            lleva_pago=False,
        )  # fmt: skip
        cls.tipo.lleva_pago = False
        cls.tipo.save()

    def emitir_a(self, matricula, tipo=None):
        alumno = {
            "matricula": matricula,
            "nombre": "juan perez",
            "carrera": "IMTC",
            "plan": "A34",
        }
        return self.emitir(tipo=tipo or self.tipo, alumno=alumno)

    def con_padron(self, **estados):
        """Deja cargado un padrón y alumnos 1..n con el estado dado."""
        from django.contrib.auth.models import User

        CargaPadron.objects.create(
            usuario=User.objects.get(username="admin"), archivo="x"
        )
        for matricula, estado in estados.items():
            Alumno.objects.create(
                matricula=matricula[1:], nombre="JUAN PEREZ", carrera="", estado=estado
            )

    def test_sin_padron_cargado_todo_sigue_como_siempre(self):
        self.assertEqual(self.emitir_a("20000001").status_code, 201)
        self.assertEqual(self.emitir_a("20000002", self.terminacion).status_code, 201)

    def test_un_activo_recibe_los_documentos_normales(self):
        self.con_padron(m20000001=E.ACTIVO)
        self.assertEqual(self.emitir_a("20000001").status_code, 201)

    def test_la_terminacion_no_va_a_un_activo_hasta_que_sea_egresado(self):
        self.con_padron(m20000001=E.ACTIVO)
        r = self.emitir_a("20000001", self.terminacion)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Sigue como alumno activo", r.data["alumno"]["matricula"])
        self.assertIn("solo se emite a egresados", r.data["alumno"]["matricula"])
        self.assertEqual(Documento.objects.count(), 0)
        # Cuando el administrador lo marca egresado, ya se le puede emitir.
        Alumno.objects.filter(matricula="20000001").update(estado=E.EGRESADO)
        self.assertEqual(self.emitir_a("20000001", self.terminacion).status_code, 201)

    def test_los_documentos_normales_solo_van_a_activos(self):
        self.con_padron(
            m20000001=E.EGRESADO, m20000002=E.BAJA, m20000003=E.POR_CLASIFICAR
        )
        casos = {
            "20000001": "Es egresado",
            "20000002": "Está dado de baja",
            "20000003": "No aparece en el padrón de estudiantes activos",
            "29999999": "No aparece en el padrón de estudiantes activos",  # no existe
        }
        for matricula, texto in casos.items():
            r = self.emitir_a(matricula)
            self.assertEqual(r.status_code, 400, matricula)
            self.assertIn(texto, r.data["alumno"]["matricula"], matricula)
        self.assertEqual(Documento.objects.count(), 0)

    def test_la_terminacion_va_a_egresados_y_a_quien_el_sistema_no_conoce(self):
        self.con_padron(m20000001=E.EGRESADO)
        self.assertEqual(self.emitir_a("20000001", self.terminacion).status_code, 201)
        self.assertEqual(self.emitir_a("29999999", self.terminacion).status_code, 201)

    def test_la_terminacion_no_va_a_bajas_ni_a_quien_falta_clasificar(self):
        self.con_padron(m20000001=E.BAJA, m20000002=E.POR_CLASIFICAR)
        r = self.emitir_a("20000001", self.terminacion)
        self.assertEqual(r.status_code, 400)
        self.assertIn("dado de baja", r.data["alumno"]["matricula"])
        self.assertIn("solo se emite a egresados", r.data["alumno"]["matricula"])
        r = self.emitir_a("20000002", self.terminacion)
        self.assertEqual(r.status_code, 400)
        self.assertIn("clasificado como egresado", r.data["alumno"]["matricula"])

    def test_quien_recibe_la_terminacion_sin_estar_en_el_padron_queda_egresado(self):
        self.con_padron()
        self.assertEqual(self.emitir_a("29999999", self.terminacion).status_code, 201)
        self.assertEqual(Alumno.objects.get(matricula="29999999").estado, E.EGRESADO)
        # y ya no se le puede emitir un documento de alumno activo
        self.assertEqual(self.emitir_a("29999999").status_code, 400)

    def test_la_de_estudios_parciales_solo_va_a_quien_causo_baja(self):
        self.con_padron(
            m20000001=E.BAJA,
            m20000002=E.ACTIVO,
            m20000003=E.EGRESADO,
            m20000004=E.POR_CLASIFICAR,
        )
        parciales = TipoDocumento.objects.create(
            nombre="Parciales", cuerpo="{ciclo}", para_bajas=True, lleva_pago=False
        )
        CampoTipo.objects.create(
            tipo_documento=parciales, clave="ciclo", etiqueta="Ciclo", tipo="ciclo"
        )
        alumno = {"nombre": "juan perez", "carrera": "IMTC", "plan": "A34"}

        def emitir(matricula, ciclo="2026-1"):
            suyo = {**alumno, "matricula": matricula}
            return self.emitir(tipo=parciales, alumno=suyo, campos={"ciclo": ciclo})

        for matricula, texto in {
            "20000002": "Sigue como alumno activo",
            "20000003": "Es egresado: Parciales solo se emite a quien causó baja",
            "20000004": "aún no está clasificado",
        }.items():
            r = emitir(matricula)
            self.assertEqual(r.status_code, 400, matricula)
            self.assertIn(texto, r.data["alumno"]["matricula"])
        for ciclo in ("2999-1", "2026-3", "1949-2", "agosto"):
            r = emitir("20000001", ciclo)
            self.assertEqual(list(r.data["campos"]), ["ciclo"], ciclo)
        # También con un plan ya cerrado, y a quien el sistema no conoce.
        PlanEstudios.objects.update(activo=False)
        self.assertEqual(emitir("20000001", "1998-2").status_code, 201)
        self.assertEqual(emitir("29999999").status_code, 201)
        self.assertEqual(Alumno.objects.get(matricula="29999999").estado, E.BAJA)

    def test_sin_padron_el_alumno_nuevo_nace_activo(self):
        self.assertEqual(self.emitir_a("20000005").status_code, 201)
        self.assertEqual(Alumno.objects.get(matricula="20000005").estado, E.ACTIVO)

    def test_la_regla_sale_del_interruptor_acepta_egresados_de_cada_documento(self):
        propio = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Propio", cuerpo="{nombre}", lleva_pago=False
        )
        self.con_padron(m20000001=E.EGRESADO)
        self.assertEqual(self.emitir_a("20000001", propio).status_code, 400)
        propio.acepta_planes_inactivos = True
        propio.save()
        self.assertEqual(self.emitir_a("20000001", propio).status_code, 201)

    def test_emitir_no_cambia_el_estado_de_quien_ya_existe(self):
        self.con_padron(m20000001=E.EGRESADO)
        self.emitir_a("20000001", self.terminacion)
        self.assertEqual(Alumno.objects.get(matricula="20000001").estado, E.EGRESADO)
