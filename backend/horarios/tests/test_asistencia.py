"""La asistencia: qué clases tocaban, quién se registró y qué se justificó."""

import io
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from acceso.models import EstadoModulo
from comunicacion.models import EventoCalendario
from constancias.models import Empleado, Permisos
from horarios.models import (
    Armado,
    Celular,
    Checador,
    ClaseDelDia,
    DiasDeClase,
    Grupo,
    Hora,
    Justificacion,
    Registro,
    Salon,
)

from .test_horarios import DOCENTES, PERIODO, _Base

LUNES, MARTES = date(2027, 2, 8), date(2027, 2, 9)
AHORA = "django.utils.timezone.now"


def a_las(fecha, hora, minuto=0):
    return timezone.make_aware(datetime.combine(fecha, time(hora, minuto)))


class _ConClases(_Base):
    """Ana da Cálculo lunes y martes de 7:00 a 8:40, y Física el lunes a las 17:00."""

    def setUp(self):
        for clave in ("docentes", "comunicacion"):
            EstadoModulo.objects.update_or_create(
                clave=clave, defaults={"activo": True}
            )
        self.calculo = self.materia("A1", nombre="Cálculo")
        self.fisica = self.materia("A2", nombre="Física")
        self.grupo = Grupo.objects.get(pk=self.abierto("A"))
        self.aula = Salon.objects.create(nombre="Aula 1")
        self.clase = self.grupo.clases.get(materia=self.calculo)
        self.otra = self.grupo.clases.get(materia=self.fisica)
        self.grupo.clases.update(docente=self.ana)
        for dia, numero in ((1, 1), (1, 2), (2, 1), (2, 2)):
            Hora.objects.create(
                clase=self.clase, dia=dia, numero=numero, salon=self.aula
            )
        Hora.objects.create(clase=self.otra, dia=1, numero=13)
        Armado.objects.update_or_create(
            periodo=PERIODO, defaults={"publicado": timezone.now()}
        )
        self.curso = DiasDeClase.objects.create(
            periodo=PERIODO, desde=LUNES, hasta=date(2027, 6, 11)
        )
        self.lleva = User.objects.create_user("lleva", password="x")
        Permisos.objects.create(
            usuario=self.lleva, usa_docentes=True, lleva_asistencia=True
        )
        self.cuenta = User.objects.create_user("1", password="x")
        Permisos.objects.create(usuario=self.cuenta, usa_docentes=True)

    def a(self, fecha, hora=22, minuto=0):
        return patch(AHORA, return_value=a_las(fecha, hora, minuto))

    def checo(self, fecha, hora, minuto=0, quien=None):
        return Registro.objects.create(
            empleado=quien or self.ana,
            momento=a_las(fecha, hora, minuto),
            origen="celular",
        )

    def dia(self, fecha, usuario=None):
        r = self.cliente(usuario or self.lleva).get(
            f"{DOCENTES}asistencia/", {"fecha": str(fecha)}
        )
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def estados(self, fecha):
        return [(c["inicio"], c["estado"]) for c in self.dia(fecha)["clases"]]

    def pedir(self, metodo, ruta, usuario=None, **datos):
        cliente = self.cliente(usuario or self.lleva)
        return getattr(cliente, metodo)(DOCENTES + ruta, datos, format="json")


class ReglasTest(_ConClases):
    def test_una_vez_al_llegar_vale_para_las_clases_seguidas(self):
        self.checo(LUNES, 7, 10)
        with self.a(LUNES):
            clases = self.dia(LUNES)["clases"]
        self.assertEqual(
            [(c["inicio"], c["fin"], c["estado"]) for c in clases],
            [("07:00", "08:40", "a_tiempo"), ("17:00", "17:50", "sin_registro")],
        )
        self.assertEqual(
            (clases[0]["salon"], clases[0]["grupos"], clases[0]["registro"]["hora"]),
            ("Aula 1", "IMTC 1.º A", "07:10"),
        )

    def test_pasada_la_tolerancia_llego_tarde_y_se_dice_cuanto(self):
        self.checo(LUNES, 7, 11)
        with self.a(LUNES):
            [c, _] = self.dia(LUNES)["clases"]
        self.assertEqual((c["estado"], c["minutos"]), ("tarde", 11))

    def test_llegar_cuando_ya_termino_no_cuenta(self):
        self.checo(MARTES, 8, 45)
        with self.a(MARTES):
            self.assertEqual(self.estados(MARTES), [("07:00", "sin_registro")])

    def test_turno_partido_se_registra_otra_vez(self):
        self.checo(LUNES, 6, 50)
        self.checo(LUNES, 16, 58)
        with self.a(LUNES):
            self.assertEqual(
                self.estados(LUNES), [("07:00", "a_tiempo"), ("17:00", "a_tiempo")]
            )

    def test_haber_venido_mucho_antes_no_cuenta(self):
        Hora.objects.filter(clase=self.clase, dia=1).delete()
        self.checo(LUNES, 10)
        with self.a(LUNES):
            self.assertEqual(self.estados(LUNES), [("17:00", "sin_registro")])
            self.checo(LUNES, 15)
            self.assertEqual(self.estados(LUNES), [("17:00", "a_tiempo")])

    def test_la_salida_del_reloj_no_cuenta_como_otra_llegada(self):
        """Salió 8:41 de su clase de la mañana: a la de la tarde no ha llegado."""
        self.checo(LUNES, 7)
        self.checo(LUNES, 8, 41)
        with self.a(LUNES):
            self.assertEqual(self.estados(LUNES)[1], ("17:00", "sin_registro"))

    def test_una_hora_libre_no_pide_registrarse_otra_vez(self):
        Hora.objects.filter(clase=self.otra).update(numero=4)  # 9:30, libre a las 8:40
        self.checo(LUNES, 7)
        with self.a(LUNES):
            self.assertEqual(
                self.estados(LUNES), [("07:00", "a_tiempo"), ("09:30", "a_tiempo")]
            )

    def test_la_que_no_ha_empezado_esta_por_dar(self):
        with self.a(LUNES, 7, 5):
            self.assertEqual(
                self.estados(LUNES), [("07:00", "por_dar"), ("17:00", "por_dar")]
            )
        with self.a(LUNES, 7, 11):
            self.assertEqual(self.estados(LUNES)[0], ("07:00", "sin_registro"))

    def test_dos_grupos_juntos_son_una_sola_clase(self):
        otro = Grupo.objects.create(
            periodo=PERIODO, plan=self.otro, semestre=1, nombre="B"
        )
        suya = otro.clases.create(materia=self.calculo, docente=self.ana)
        for numero in (1, 2):
            Hora.objects.create(clase=suya, dia=2, numero=numero, salon=self.aula)
        with self.a(MARTES):
            [c] = self.dia(MARTES)["clases"]
        self.assertEqual(c["grupos"], "IMTC 1.º A, ISC 1.º B")

    def test_un_dia_inhabil_no_cuenta_aunque_se_diga_despues(self):
        with self.a(MARTES):
            self.assertEqual(len(self.estados(LUNES)), 2)
            EventoCalendario.objects.create(
                titulo="Asueto",
                categoria="inhabil",
                inicio=LUNES,
                fin=LUNES,
                creado_por=self.lleva,
            )
            self.assertEqual(self.estados(LUNES), [])

    def test_cambiar_el_horario_no_cambia_lo_de_antes(self):
        with self.a(MARTES):
            call_command("tomar_asistencia")
            self.grupo.clases.update(docente=self.beto)
            self.assertEqual(self.dia(LUNES)["clases"][0]["docente"], self.ana.pk)
            self.assertEqual(self.dia(MARTES)["clases"][0]["docente"], self.beto.pk)

    def test_sin_publicar_no_hay_clases_y_al_publicar_se_toman_las_de_antes(self):
        Armado.objects.all().delete()
        Hora.objects.update(automatica=True)
        with self.a(MARTES):
            self.assertEqual(self.dia(LUNES)["clases"], [])
            Armado.objects.create(periodo=PERIODO, publicado=timezone.now())
            self.assertEqual(len(self.dia(LUNES)["clases"]), 2)

    def test_repetirlo_no_guarda_dos_veces(self):
        with self.a(MARTES):
            call_command("tomar_asistencia")
            call_command("tomar_asistencia")
        self.assertEqual(ClaseDelDia.objects.count(), 2)

    def test_si_cambian_los_dias_se_quita_lo_que_queda_fuera(self):
        with self.a(MARTES):
            call_command("tomar_asistencia")
            r = self.pedir(
                "post", "asistencia/dias/", periodo=PERIODO, desde=str(MARTES),
                hasta="2027-06-11", tolerancia=5,
            )  # fmt: skip
            self.assertEqual(r.status_code, 204, r.data)
            self.assertEqual(self.dia(LUNES)["clases"], [])
        self.curso.refresh_from_db()
        self.assertEqual(self.curso.tolerancia, 5)

    def test_los_dias_van_en_orden(self):
        r = self.pedir(
            "post", "asistencia/dias/", periodo=PERIODO, desde="2027-06-11",
            hasta="2027-02-08", tolerancia=5,
        )  # fmt: skip
        self.assertIn("hasta", r.data)


class ChecadorTest(_ConClases):
    def setUp(self):
        super().setUp()
        self.pantalla = self.pedir("post", "checadores/", nombre="Entrada").data
        self.celular = self.enlazar()

    def enlazar(self, usuario=None):
        r = self.pedir("post", "mio/celular/", usuario or self.cuenta)
        self.assertEqual(r.status_code, 204)
        return r.cookies["fime_celular"].value

    def codigo(self, clave=None):
        """El que lleva el QR, sin leer la imagen."""
        dibujado = []
        with patch(
            "horarios.views_asistencia.cuadros_qr",
            side_effect=lambda texto: dibujado.append(texto) or [],
        ):
            r = APIClient().post(
                f"{DOCENTES}checar/codigo/",
                {"clave": clave or self.pantalla["enlace"]},
                format="json",
                headers={"origin": "https://fime.example"},
            )
        if r.status_code != 200:
            return r
        self.assertTrue(dibujado[0].startswith("https://fime.example/checar#"))
        return dibujado[0].split("#")[1]

    def checar(self, codigo, celular=None):
        cliente = APIClient()
        cliente.cookies["fime_celular"] = celular or self.celular
        return cliente.post(f"{DOCENTES}checar/", {"codigo": codigo}, format="json")

    def test_escanea_y_queda_registrado(self):
        with self.a(LUNES, 6, 58):
            r = self.checar(self.codigo())
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data["nombre"], r.data["hora"]), ("ANA PRUEBA", "06:58"))
        self.assertEqual(r.data["clases"][0]["estado"], "a_tiempo")
        [registro] = Registro.objects.all()
        self.assertEqual(registro.checador.nombre, "Entrada")

    def test_dos_veces_seguidas_es_la_misma(self):
        with self.a(LUNES, 7):
            codigo = self.codigo()
            self.checar(codigo)
            self.checar(codigo)
        with self.a(LUNES, 7, 5):
            self.checar(codigo)
        self.assertEqual(Registro.objects.count(), 2)

    def test_el_codigo_de_hace_un_minuto_ya_no_sirve(self):
        import time as reloj

        codigo, luego = self.codigo(), reloj.time() + 60
        with patch("django.core.signing.time.time", return_value=luego):
            r = self.checar(codigo)
        self.assertEqual(r.status_code, 400)
        self.assertIn("ya venció", r.data["non_field_errors"][0])
        self.assertEqual(self.checar("inventado").status_code, 400)
        self.assertFalse(Registro.objects.exists())

    def test_otro_enlace_o_quitarlo_apaga_la_pantalla(self):
        viejo = self.pantalla["enlace"]
        r = self.pedir("post", f"checadores/{self.pantalla['id']}/enlace/")
        self.assertEqual(self.codigo(viejo).status_code, 404)
        codigo = self.codigo(r.data["enlace"])
        self.pedir("delete", f"checadores/{self.pantalla['id']}/")
        self.assertEqual(self.checar(codigo).status_code, 400)

    def test_cada_quien_un_celular_y_solo_se_guarda_su_huella(self):
        nuevo = self.enlazar()
        codigo = self.codigo()
        self.assertEqual(self.checar(codigo).status_code, 404)  # el de antes
        self.assertEqual(self.checar(codigo, nuevo).status_code, 200)
        self.assertNotIn(nuevo, Celular.objects.values_list("clave", flat=True))
        guardadas = Checador.objects.values_list("clave", flat=True)
        self.assertNotIn(self.pantalla["enlace"], guardadas)
        r = self.pedir("get", "checadores/")
        self.assertEqual(r.data[0]["enlace"], "")

    def test_con_la_cuenta_cerrada_su_celular_ya_no_sirve(self):
        User.objects.filter(pk=self.cuenta.pk).update(is_active=False)
        self.assertEqual(self.checar(self.codigo()).status_code, 404)

    def test_con_el_modulo_apagado_no_existe(self):
        codigo = self.codigo()
        EstadoModulo.objects.update_or_create(
            clave="docentes", defaults={"activo": False}
        )
        self.assertEqual(self.checar(codigo).status_code, 404)
        self.assertEqual(self.codigo().status_code, 404)

    def test_la_pantalla_sigue_sin_repetir_su_enlace(self):
        cliente, ruta = APIClient(), f"{DOCENTES}checar/codigo/"
        self.assertEqual(cliente.post(ruta, {}, format="json").status_code, 404)
        r = cliente.post(ruta, {"clave": self.pantalla["enlace"]}, format="json")
        galleta = r.cookies["fime_checador"]
        self.assertTrue(galleta["httponly"])
        self.assertEqual(galleta["samesite"], "Lax")
        self.assertEqual(cliente.post(ruta, {}, format="json").status_code, 200)

    def test_sabe_si_este_es_el_celular_enlazado(self):
        cliente = self.cliente(self.cuenta)
        r = cliente.get(f"{DOCENTES}mio/asistencia/")
        self.assertEqual((r.data["celular"], r.data["es_este"]), (True, False))
        cliente.cookies["fime_celular"] = self.celular
        self.assertTrue(cliente.get(f"{DOCENTES}mio/asistencia/").data["es_este"])

    def test_el_celular_no_da_entrada_a_nada_mas(self):
        cliente = APIClient()
        cliente.cookies["fime_celular"] = self.celular
        self.assertEqual(cliente.get(f"{DOCENTES}mio/asistencia/").status_code, 401)


class LoSuyoTest(_ConClases):
    def justificar(self, usuario=None, **cambios):
        datos = {"desde": str(LUNES), "hasta": str(LUNES), "motivo": "comision"}
        return self.pedir(
            "post", "mio/justificaciones/", usuario or self.cuenta, **datos | cambios
        )

    def mia(self, usuario=None):
        return self.pedir("get", "mio/asistencia/", usuario or self.cuenta).data

    def test_el_docente_ve_la_suya_y_la_justifica(self):
        self.checo(LUNES, 7)
        with self.a(MARTES, 6):
            suya = self.mia()
            self.assertEqual(
                [(str(c["fecha"]), c["inicio"]) for c in suya["por_justificar"]],
                [("2027-02-08", "17:00")],
            )
            self.assertEqual(
                (suya["cuenta"]["clases"], suya["cuenta"]["a_tiempo"]), (2, 1)
            )
            self.assertEqual(self.justificar().status_code, 201)
            self.assertTrue(self.mia()["por_justificar"][0]["por_revisar"])
            [j] = self.dia(LUNES)["por_revisar"]
            r = self.pedir("post", f"justificaciones/{j['id']}/resolver/", acepta=True)
            self.assertEqual(r.status_code, 204, r.data)
            self.assertEqual(self.mia()["por_justificar"], [])
            self.assertEqual(self.mia()["cuenta"]["justificada"], 1)
            otra = self.pedir(
                "post", f"justificaciones/{j['id']}/resolver/", acepta=True
            )
            self.assertEqual(otra.status_code, 400)

    def test_si_no_se_acepta_se_dice_por_que(self):
        pk = self.justificar().data["id"]
        ruta = f"justificaciones/{pk}/resolver/"
        self.assertIn("respuesta", self.pedir("post", ruta, acepta=False).data)
        self.pedir("post", ruta, acepta=False, respuesta="Ese día no hubo comisión.")
        with self.a(MARTES, 6):
            suya = self.mia()
        self.assertEqual(
            suya["justificaciones"][0]["respuesta"], "Ese día no hubo comisión."
        )
        self.assertEqual(len(suya["por_justificar"]), 2)

    def test_con_otro_motivo_se_dice_cual(self):
        self.assertIn("nota", self.justificar(motivo="otro").data)

    def test_la_retira_mientras_nadie_la_revise(self):
        pk = self.justificar().data["id"]
        ajena = self.pedir("delete", f"mio/justificaciones/{pk}/", self.mira)
        self.assertEqual(ajena.status_code, 404)
        self.assertEqual(
            self.pedir("delete", f"mio/justificaciones/{pk}/", self.cuenta).status_code,
            204,
        )
        pk = self.justificar().data["id"]
        Justificacion.objects.update(estado="aceptada")
        self.assertEqual(
            self.pedir("delete", f"mio/justificaciones/{pk}/", self.cuenta).status_code,
            404,
        )

    def test_quien_no_es_docente_no_tiene_la_suya(self):
        self.assertEqual(self.mia(self.mira), {"id": None})
        self.assertEqual(self.justificar(self.mira).status_code, 404)
        r = self.pedir("post", "mio/celular/", self.mira)
        self.assertEqual(r.status_code, 404)


class LlevarlaTest(_ConClases):
    def anotar(self, usuario=None, docente=None, fecha=LUNES, inicio="17:00"):
        return self.pedir(
            "post", "asistencia/", usuario, docente=(docente or self.ana).pk,
            fecha=str(fecha), inicio=inicio,
        )  # fmt: skip

    def test_se_anota_la_clase_que_si_dio_y_se_corrige(self):
        with self.a(MARTES):
            self.assertEqual(self.anotar().status_code, 204)
            self.assertEqual(self.anotar().status_code, 204)  # dos veces, da igual
            _, c = self.dia(LUNES)["clases"]
            self.assertEqual(
                (c["estado"], c["registro"]["origen"]), ("a_tiempo", "mano")
            )
            pk = c["registro"]["id"]
            r = self.pedir("delete", f"asistencia/registros/{pk}/")
            self.assertEqual(r.status_code, 204)
            self.assertEqual(self.estados(LUNES)[1], ("17:00", "sin_registro"))
        self.assertEqual(Registro.objects.count(), 0)

    def test_solo_clases_que_tenia_y_que_ya_empezaron(self):
        with self.a(LUNES, 12):
            for datos in ({"inicio": "10:00"}, {"docente": self.beto}, {}):
                self.assertEqual(self.anotar(**datos).status_code, 400, datos)

    def test_lo_del_checador_no_se_quita(self):
        pk = self.checo(LUNES, 7).pk
        r = self.pedir("delete", f"asistencia/registros/{pk}/")
        self.assertEqual(r.status_code, 404)

    def test_nadie_anota_ni_justifica_lo_suyo(self):
        Permisos.objects.filter(usuario=self.cuenta).update(lleva_asistencia=True)
        self.cuenta = User.objects.get(pk=self.cuenta.pk)
        suya = {"desde": str(LUNES), "hasta": str(LUNES), "motivo": "permiso"}
        pk = self.pedir("post", "mio/justificaciones/", self.cuenta, **suya).data["id"]
        with self.a(MARTES):
            self.assertEqual(self.anotar(self.cuenta).status_code, 403)
        for r in (
            self.pedir(
                "post", f"justificaciones/{pk}/resolver/", self.cuenta, acepta=True
            ),
            self.pedir(
                "post", "justificaciones/", self.cuenta, docente=self.ana.pk, **suya
            ),
        ):
            self.assertEqual(r.status_code, 403, r.data)
        User.objects.filter(pk=self.cuenta.pk).update(is_staff=True)
        self.cuenta = User.objects.get(pk=self.cuenta.pk)
        with self.a(MARTES):
            self.assertEqual(self.anotar(self.cuenta).status_code, 204)

    def test_justificar_a_un_docente_queda_aceptado(self):
        r = self.pedir(
            "post", "justificaciones/", docente=self.ana.pk, desde=str(LUNES),
            hasta=str(MARTES), motivo="comision",
        )  # fmt: skip
        self.assertEqual((r.status_code, r.data["estado"]), (201, "aceptada"))
        with self.a(MARTES):
            self.assertEqual(
                {e for _, e in self.estados(LUNES) + self.estados(MARTES)},
                {"justificada"},
            )

    def test_por_docente_y_en_excel(self):
        self.checo(LUNES, 7, 20)
        with self.a(MARTES):
            rango = {"desde": str(LUNES), "hasta": str(MARTES)}
            cliente = self.cliente(self.lleva)
            [fila] = cliente.get(f"{DOCENTES}asistencia/docentes/", rango).data
            self.assertEqual(
                [fila[k] for k in ("nombre", "clases", "tarde", "sin_registro")],
                ["ANA PRUEBA", 3, 1, 2],
            )
            r = cliente.get(f"{DOCENTES}asistencia/docentes/", {**rango, "excel": 1})
            largo = {"desde": str(LUNES), "hasta": "2027-05-30", "excel": 1}
            self.assertEqual(
                cliente.get(f"{DOCENTES}asistencia/docentes/", largo).status_code, 400
            )
        hoja = openpyxl.load_workbook(io.BytesIO(r.content)).active
        filas = list(hoja.iter_rows(values_only=True))
        self.assertEqual(filas[1][2:4], ("ANA PRUEBA", "07:00"))
        self.assertEqual(filas[1][8:12], ("Tarde", 20, "07:20", "Con su celular"))

    def test_lo_pendiente_para_inicio(self):
        with self.a(LUNES, 8):
            r = self.pedir("get", "asistencia/pendientes/")
        self.assertEqual(r.data, {"sin_registro": 1, "por_revisar": 0})

    def test_solo_con_su_permiso(self):
        rutas = ("asistencia/", "asistencia/pendientes/", "asistencia/dias/",
                 "asistencia/docentes/", "checadores/")  # fmt: skip
        for usuario in (self.cuenta, self.escolar, self.mira):
            for ruta in rutas:
                r = self.pedir("get", ruta, usuario)
                self.assertEqual(r.status_code, 403, (usuario, ruta))
            for ruta in ("asistencia/", "asistencia/dias/", "asistencia/reloj/",
                         "justificaciones/", "checadores/"):  # fmt: skip
                r = self.pedir("post", ruta, usuario)
                self.assertEqual(r.status_code, 403, (usuario, ruta))

    def test_los_periodos_con_horario(self):
        r = self.pedir("get", "asistencia/dias/")
        self.assertEqual([p["clave"] for p in r.data["periodos"]], [PERIODO])
        self.assertEqual(r.data["cursos"][0]["desde"], str(LUNES))


class RelojTest(_ConClases):
    def subir(self, contenido, nombre="reloj.txt", usuario=None):
        if isinstance(contenido, str):
            contenido = contenido.encode()
        return self.cliente(usuario or self.lleva).post(
            f"{DOCENTES}asistencia/reloj/",
            {"archivo": SimpleUploadedFile(nombre, contenido)},
        )

    def libro(self, *filas):
        libro, salida = openpyxl.Workbook(), io.BytesIO()
        for fila in filas:
            libro.active.append(fila)
        libro.save(salida)
        return salida.getvalue()

    def momentos(self):
        return [
            f"{r.empleado.expediente} {timezone.localtime(r.momento):%d %H:%M}"
            for r in Registro.objects.select_related("empleado")
        ]

    def test_el_texto_que_guardan_muchos_relojes(self):
        """Número, fecha y hora juntas, y otros números que no son de nadie."""
        texto = (
            "    1\t2027-02-08 06:58:10\t1\t0\t1\t0\r\n"
            "00002\t2027-02-08 07:03:44\t1\t0\t1\t0\r\n"
            "   77\t2027-02-08 07:05:00\t1\t0\t1\t0\r\n"
        )
        with self.a(MARTES):
            r = self.subir(texto, "attlog.dat")
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(
                r.data, {"nuevos": 2, "ya_estaban": 0, "desconocidos": ["77"]}
            )
            self.assertEqual(self.momentos(), ["1 08 06:58", "2 08 07:03"])
            r = self.subir(texto, "attlog.dat")
            self.assertEqual((r.data["nuevos"], r.data["ya_estaban"]), (0, 2))
            self.assertEqual(self.estados(LUNES)[0], ("07:00", "a_tiempo"))

    def test_un_excel_con_titulos_y_columnas_aparte(self):
        contenido = self.libro(
            ["Reporte de asistencia"],
            ["Nombre", "No.", "Fecha", "Entrada", "Salida"],
            ["Ana", 1, date(2027, 2, 8), time(6, 55), time(8, 45)],
            ["Beto", 2, "08/02/2027", "07:01 a. m.", "05:30 p. m."],
        )
        with self.a(MARTES):
            r = self.subir(contenido, "reloj.xlsx")
        self.assertEqual(r.data["nuevos"], 4, r.data)
        self.assertEqual(
            self.momentos(), ["1 08 06:55", "2 08 07:01", "1 08 08:45", "2 08 17:30"]
        )

    def test_si_no_se_entiende_no_se_guarda_nada(self):
        casos = {
            "hola": "fecha y hora",
            "900,2027-02-08 07:00\n901,2027-02-08 07:01\n1,2027-02-08 07:02": "expedi",
            "1,2027-12-02 07:00\n2,2027-12-02 07:01": "todavía no llegan",
        }
        with self.a(MARTES):
            for texto, dice in casos.items():
                r = self.subir(texto)
                self.assertEqual(r.status_code, 400, texto)
                self.assertIn(dice, r.data["archivo"][0])
            self.assertEqual(self.subir(b"PK\x03\x04roto").status_code, 400)
        self.assertFalse(Registro.objects.exists())

    def test_quien_no_es_docente_tambien_se_guarda(self):
        """El reloj es de todos los trabajadores: no estorba ni aparece aquí."""
        Empleado.objects.create(expediente="3", nombre="CARLA PRUEBA")
        with self.a(MARTES):
            self.subir("1,2027-02-08 07:00\n3,2027-02-08 08:00")
            self.assertEqual(
                {c["docente"] for c in self.dia(LUNES)["clases"]}, {self.ana.pk}
            )
        self.assertEqual(Registro.objects.count(), 2)


class ChecadorDeRedTest(_ConClases):
    """El aparato habla el protocolo ADMS de ZKTeco, sin cuenta."""

    SN = "CKJF201260001"

    def setUp(self):
        super().setUp()
        r = self.pedir("post", "checadores/", nombre="Entrada", serie=self.SN.lower())
        self.assertEqual((r.status_code, r.data["serie"]), (201, self.SN), r.data)
        self.assertEqual(r.data["enlace"], "")
        self.id = r.data["id"]

    def aparato(self, pedido="cdata", cuerpo=None, serie=SN, **mas):
        ruta = f"/iclock/{pedido}?SN={serie}" + "".join(
            f"&{k}={v}" for k, v in mas.items()
        )
        if cuerpo is None:
            return APIClient().get(ruta, headers={"accept": "application/push"})
        return APIClient().post(ruta, cuerpo, content_type="text/plain")

    def manda(self, *renglones):
        cuerpo = "".join(f"{r}\n" for r in renglones)
        r = self.aparato(cuerpo=cuerpo, table="ATTLOG", Stamp=9999)
        self.assertEqual(r.content.decode(), f"OK: {len(renglones)}")

    def suyo(self):
        return self.pedir("get", "checadores/").data[0]

    def test_al_encender_se_le_pide_solo_la_asistencia(self):
        r = self.aparato(options="all", pushver="2.4.1")
        opciones = r.content.decode().split("\n")
        self.assertEqual(r["Content-Type"], "text/plain; charset=utf-8")
        self.assertEqual(opciones[0], f"GET OPTION FROM: {self.SN}")
        self.assertIn("TransFlag=TransData AttLog", opciones)
        self.assertIn("TimeZone=-6", opciones)
        for pedido in ("getrequest", "getrequest.aspx", "ping"):
            self.assertEqual(self.aparato(pedido).content, b"OK")
        self.assertTrue(self.suyo()["conectado"])

    def test_cada_registro_cuenta_y_repetirlo_no_lo_duplica(self):
        renglones = ("1\t2027-02-08 06:58:03\t0\t1\t0\t0", "1\t2027-02-08 17:20:00")
        with self.a(LUNES):
            self.manda(*renglones)
            self.manda(*renglones)
            clases = self.dia(LUNES)["clases"]
        self.assertEqual([c["estado"] for c in clases], ["a_tiempo", "tarde"])
        self.assertEqual(clases[0]["registro"]["origen_texto"], "Reloj checador")
        self.assertEqual(Registro.objects.count(), 2)
        self.assertEqual(Registro.objects.first().checador_id, self.id)

    def test_lo_que_no_se_entiende_no_detiene_lo_demas(self):
        with self.a(LUNES):
            self.manda(
                *("", "basura", "1\tayer", "99\t2027-02-08 07:00:00"),
                *("1\t2027-02-10 07:00:00", "0001\t2027-02-08 07:00:00"),
            )
            suyo = self.suyo()
            self.assertEqual((suyo["desconocidos"], suyo["adelantado"]), (["99"], True))
            Empleado.objects.create(expediente="099", nombre="CATA PRUEBA")
            self.manda("99\t2027-02-08 07:00:00")
            suyo = self.suyo()
        self.assertEqual((suyo["desconocidos"], suyo["adelantado"]), ([], False))
        self.assertEqual(Registro.objects.count(), 2)

    def test_las_huellas_y_los_rostros_no_se_reciben(self):
        for tabla in ("OPERLOG", "BIODATA", "ATTPHOTO"):
            r = self.aparato(cuerpo="FP PIN=1\tTMP=abc", table=tabla)
            self.assertEqual(r.content, b"OK")
        self.assertEqual(self.aparato("devicecmd", cuerpo="ID=1").content, b"OK")
        self.assertFalse(Registro.objects.exists())

    def test_solo_el_que_se_dio_de_alta(self):
        renglon = "1\t2027-02-08 07:00:00\n"
        self.pedir("post", "checadores/", nombre="Tableta")
        for serie in ("OTRO12345", "", "None"):
            r = self.aparato(cuerpo=renglon, serie=serie, table="ATTLOG")
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.aparato("registry").status_code, 404)
        EstadoModulo.objects.filter(clave="docentes").update(activo=False)
        r = self.aparato(cuerpo=renglon, table="ATTLOG")
        self.assertEqual(r.status_code, 404)
        self.assertFalse(Registro.objects.exists())

    def test_la_serie_no_se_repite_y_no_tiene_enlace(self):
        for serie in (self.SN, "con espacio", "corta"):
            r = self.pedir("post", "checadores/", nombre="Otro", serie=serie)
            self.assertEqual((r.status_code, list(r.data)), (400, ["serie"]))
        r = self.pedir("post", f"checadores/{self.id}/enlace/")
        self.assertEqual(r.status_code, 404)

    def test_avisa_si_deja_de_responder(self):
        self.assertEqual(self.dia(LUNES)["callados"], [])  # todavía no se conecta
        with self.a(LUNES, 7):
            self.aparato("getrequest")
            self.assertEqual(self.dia(LUNES)["callados"], [])
        with self.a(LUNES, 8):
            (callado,) = self.dia(LUNES)["callados"]
        self.assertEqual(callado["nombre"], "Entrada")

    def test_el_celular_se_ofrece_solo_si_hay_pantalla(self):
        ver = lambda: self.pedir("get", "mio/asistencia/", self.cuenta).data  # noqa: E731
        self.assertFalse(ver()["con_celular"])
        self.pedir("post", "checadores/", nombre="Tableta", serie="")
        self.assertTrue(ver()["con_celular"])


class RapidezTest(_ConClases):
    def test_muchos_dias_no_hacen_muchas_consultas(self):
        with self.a(LUNES + timedelta(days=60)):
            call_command("tomar_asistencia")
            with self.assertNumQueries(9):
                self.pedir(
                    "get", "asistencia/docentes/", desde=str(LUNES), hasta="2027-04-08"
                )
