"""La cuenta donde pagan los alumnos: quién la cambia y dónde sale."""

from django.test import override_settings

from acceso.models import Evento
from acceso.tests.base import codigo_de
from pagos.ficha import cuenta_de_banco
from pagos.models import CuentaDeBanco

from .test_pagos import CUENTA, RUTA, BaseDePagos

CUENTA_RUTA = "/api/pagos/cuenta-de-banco/"
# Inventada, con su dígito de control correcto.
OTRA = {
    "beneficiario": "OTRA FACULTAD FICTICIA",
    "numero": "1111111111",
    "clabe": "072000011111111119",
}
VACIA = dict.fromkeys(CUENTA, "")


class CuentaDeBancoTest(BaseDePagos):
    def cambiar(self, usuario=None, **cambios):
        usuario = usuario or self.admin
        datos = {**OTRA, "codigo": codigo_de(usuario), **cambios}
        return self.cliente(usuario).post(CUENTA_RUTA, datos, format="json")

    def test_solo_el_administrador_la_ve_y_la_cambia(self):
        for usuario in (self.sec, self.caja, self.conta):
            r = self.cliente(usuario).get(CUENTA_RUTA)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(self.cambiar(usuario).status_code, 403)
        self.assertFalse(CuentaDeBanco.objects.exists())

    def test_vale_la_de_la_pantalla_y_antes_la_del_servidor(self):
        r = self.cliente(self.admin).get(CUENTA_RUTA)
        self.assertEqual(
            r.data, {**CUENTA, "lista": True, "puesta": None, "puesta_por": None}
        )
        r = self.cambiar(clabe="072 000 01111111111 9", numero="11 1111 1111")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual({c: r.data[c] for c in OTRA}, OTRA)
        self.assertEqual((r.data["lista"], r.data["puesta_por"]), (True, "admin"))
        self.assertEqual(cuenta_de_banco(), OTRA)
        # con ella ya se imprimen las fichas y la ve el alumno, sin nada en el servidor
        ficha = self.ficha()
        with override_settings(CUENTA=VACIA):
            hoja = self.cliente(self.sec).get(f"{RUTA}{ficha['id']}/pdf/")
            self.assertEqual(hoja.status_code, 200)
            aviso = self.client.get(f"/api/pagos/avisos/{ficha['codigo']}/")
            self.assertEqual(aviso.json()["cuenta"], OTRA)

    def test_sin_el_codigo_de_su_app_no_se_cambia(self):
        for malo in ("000000x", ""):
            r = self.cambiar(codigo=malo)
            self.assertEqual((r.status_code, list(r.data)), (400, ["codigo"]))
        self.assertFalse(CuentaDeBanco.objects.exists())
        self.assertTrue(
            Evento.objects.filter(
                usuario="admin", accion__startswith="Código equivocado"
            ).exists()
        )
        # el mismo código no sirve dos veces, y a los diez malos ya no se puede probar
        codigo = codigo_de(self.admin)
        self.assertEqual(self.cambiar(codigo=codigo).status_code, 200)
        self.assertEqual(self.cambiar(codigo=codigo).status_code, 400)
        intentos = [self.cambiar(codigo="000000x").status_code for _ in range(10)]
        self.assertEqual(intentos[-1], 429)

    def test_una_cuenta_mal_escrita_no_se_guarda(self):
        for campo, malo in (
            ("clabe", OTRA["clabe"][:-1] + "0"),  # un dígito cambiado
            ("clabe", "012000000000000001"),  # bien escrita, de otro banco
            ("clabe", ""),
            ("numero", "111-111"),
            ("beneficiario", " "),
            ("beneficiario", "FACULTAD 🏦"),
        ):
            with self.subTest(campo, malo=malo):
                r = self.cambiar(**{campo: malo})
                self.assertEqual((r.status_code, list(r.data)), (400, [campo]))
        self.assertIn(
            "no es de Banorte", str(self.cambiar(clabe="012000000000000001").data)
        )
        self.assertFalse(CuentaDeBanco.objects.exists())

    def test_cada_cambio_queda_con_la_cuenta_anterior(self):
        with override_settings(CUENTA=VACIA):
            self.assertFalse(self.cliente(self.admin).get(CUENTA_RUTA).data["lista"])
            self.cambiar()
            self.cambiar(**CUENTA, codigo=codigo_de(self.admin, 1))
        cambios = Evento.objects.filter(accion="Cambió la cuenta de banco")
        segundo, primero = cambios
        self.assertIn("Antes: ninguna", primero.detalle)
        self.assertIn(f"CLABE {CUENTA['clabe']}. Antes", segundo.detalle)
        self.assertIn(f"Antes: {OTRA['beneficiario']}", segundo.detalle)
        self.assertNotIn("codigo", segundo.detalle)
        self.assertEqual(CuentaDeBanco.objects.count(), 2)
