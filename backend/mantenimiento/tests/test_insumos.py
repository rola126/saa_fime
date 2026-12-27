from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone

from acceso.models import Evento
from compras import services as compras
from constancias.models import Permisos
from mantenimiento.models import Insumo, Movimiento
from pagos.models import Concepto

from .test_mantenimiento import RUTA, _Base

INSUMOS = f"{RUTA}insumos/"


class InsumosTest(_Base):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.pide = User.objects.create_user("pide", password="x")
        Permisos.objects.create(usuario=cls.pide, usa_compras=True)

    def agregar(self, codigo=201, usuario=None, **extra):
        datos = {
            "nombre": "Cloro",
            "tipo": "limpieza",
            "unidad": "litro",
            "almacen": "Bodega A",
            "minimo": 5,
            "deseado": 20,
            "hay": 12,
            **extra,
        }
        cliente = self.cliente(usuario or self.tecnico)
        r = cliente.post(INSUMOS, datos, format="json")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def mover(self, insumo, tipo, cantidad, codigo=200, **extra):
        datos = {"tipo": tipo, "cantidad": cantidad, "almacen": "Bodega A", **extra}
        ruta = f"{INSUMOS}{insumo['id']}/mover/"
        r = self.cliente(self.tecnico).post(ruta, datos, format="json")
        self.assertEqual(r.status_code, codigo, r.data)
        return r.data

    def ver(self, insumo):
        return self.cliente(self.tecnico).get(f"{INSUMOS}{insumo['id']}/").data

    def lista(self, **filtros):
        r = self.cliente(self.tecnico).get(INSUMOS, filtros)
        return [i["nombre"] for i in r.data["results"]]

    def resumen(self):
        return self.cliente(self.tecnico).get(f"{INSUMOS}resumen/").data

    def pedida(self, unidad="litro", cantidad=10, requerido=None):
        """La orden ya la tiene el proveedor."""
        renglon = {
            "nombre": "Cloro",
            "numero": "",
            "numero_proveedor": "",
            "unidad": unidad,
            "cantidad": cantidad,
            "costo": 20,
            "requerido": requerido,
        }
        orden = compras.guardar(
            self.tecnico, proveedor="Limpio", renglones=[renglon], iva=16
        )
        compras.autorizar(orden, self.admin, orden.cambiada)
        hoy = timezone.localdate()
        compras.pedir(orden, self.admin, fecha=hoy, medio="correo")
        orden.refresh_from_db()
        return orden

    def llego(self, orden, cantidad):
        renglones = [{"id": orden.renglones.get().pk, "cantidad": Decimal(cantidad)}]
        hoy = timezone.localdate()
        compras.recibir(orden, self.admin, renglones=renglones, fecha=hoy)
        orden.refresh_from_db()

    def test_se_agrega_con_lo_que_hay_y_va_al_catalogo_de_compras(self):
        cloro = self.agregar()
        self.assertEqual((cloro["hay"], cloro["por_llegar"]), ("12.00", "0.00"))
        producto = Concepto.objects.get(nombre="Cloro")
        self.assertEqual((producto.se_compra, producto.activo), (True, False))
        self.assertEqual(self.ver(cloro)["movimientos"][0]["tipo"], "conteo")
        # Una sola vez, y solo lo que se puede comprar.
        self.assertIn("nombre", self.agregar(400, nombre=" cloro "))
        Concepto.objects.create(nombre="Constancia", clave=1, precio=50)
        self.assertIn("nombre", self.agregar(400, nombre="Constancia"))
        self.assertIn("deseado", self.agregar(400, nombre="Jabón", deseado=5))
        self.assertFalse(Concepto.objects.filter(nombre="Jabón").exists())

    def test_es_solo_de_quien_atiende(self):
        cloro = self.agregar()
        self.agregar(403, self.sec)
        cliente = self.cliente(self.sec)
        for ruta in ("", "resumen/", "inventario/", f"{cloro['id']}/"):
            self.assertEqual(cliente.get(f"{INSUMOS}{ruta}").status_code, 403)
        r = cliente.post(
            f"{INSUMOS}{cloro['id']}/mover/", {"tipo": "salida"}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_sale_solo_lo_que_hay_y_se_dice_para_que(self):
        cloro = self.agregar()
        self.assertIn("nota", self.mover(cloro, "salida", 2, 400))
        self.assertIn("cantidad", self.mover(cloro, "salida", 13, 400, nota="Baños"))
        self.assertIn("cantidad", self.mover(cloro, "salida", 0, 400, nota="Baños"))
        visto = self.mover(cloro, "salida", "2.5", nota="Baños")
        self.assertEqual((visto["hay"], visto["usado"]), ("9.50", "2.50"))
        self.assertEqual(Evento.objects.first().accion, "Movió un insumo")
        visto = self.mover(cloro, "entrada", 1, nota="Donado")
        self.assertEqual(visto["hay"], "10.50")
        # Se cuenta y hay menos: queda lo contado y cuánto faltaba.
        visto = self.mover(cloro, "conteo", 9)
        self.assertEqual(visto["hay"], "9.00")
        self.assertEqual(visto["movimientos"][0]["cantidad"], "-1.50")
        # Lo que se usó cuenta 30 días.
        Movimiento.objects.update(fecha=timezone.now() - timedelta(days=31))
        self.assertEqual(self.ver(cloro)["usado"], "0")

    def test_cada_almacen_lleva_lo_suyo(self):
        cloro = self.agregar()
        for destino in ("", "bodega a"):
            r = self.mover(cloro, "traslado", 4, 400, destino=destino)
            self.assertIn("destino", r)
        visto = self.mover(cloro, "traslado", 4, destino="Bodega B")
        self.assertEqual(visto["hay"], "12.00")
        self.assertEqual(
            visto["almacenes"],
            [
                {"almacen": "Bodega A", "hay": "8.00"},
                {"almacen": "Bodega B", "hay": "4.00"},
            ],
        )
        r = self.mover(cloro, "salida", 5, 400, almacen="BODEGA B", nota="Baños")
        self.assertIn("En Bodega B solo hay 4.", str(r["cantidad"]))
        self.agregar(nombre="Foco", tipo="mantenimiento")
        self.assertEqual(self.lista(almacen="Bodega B"), ["Cloro"])
        self.assertEqual(self.lista(tipo="mantenimiento"), ["Foco"])
        self.assertEqual(self.resumen()["almacenes"], ["Bodega A", "Bodega B"])

    def test_el_inventario_deja_lo_que_se_conto(self):
        cloro, foco = self.agregar(), self.agregar(nombre="Foco", unidad="pieza")
        self.mover(cloro, "traslado", 4, destino="Bodega B")
        cliente, ruta = self.cliente(self.tecnico), f"{INSUMOS}inventario/"
        r = cliente.get(ruta, {"almacen": "Bodega A"})
        self.assertEqual(
            [(i["nombre"], i["hay"]) for i in r.data],
            [("Cloro", "8.00"), ("Foco", "12.00")],
        )
        contados = [{"insumo": cloro["id"], "cantidad": 7}]
        datos = {"almacen": "Bodega A", "contados": contados}
        self.assertEqual(cliente.post(ruta, datos, format="json").status_code, 200)
        self.assertEqual(self.ver(cloro)["hay"], "11.00")
        # Lo que no se contó se queda como estaba.
        self.assertEqual(self.ver(foco)["hay"], "12.00")
        datos["contados"] = [{"insumo": cloro["id"], "cantidad": -1}]
        self.assertEqual(cliente.post(ruta, datos, format="json").status_code, 400)

    def test_avisa_al_llegar_al_limite_y_propone_cuanto_pedir(self):
        cloro = self.agregar(hay=6)
        self.assertEqual(self.lista(estado="por_pedir"), [])
        self.mover(cloro, "salida", 1, nota="Baños")
        self.assertEqual(self.lista(estado="por_pedir"), ["Cloro"])
        (falta,) = self.resumen()["por_pedir"]
        self.assertEqual((falta["nombre"], falta["falta"]), ("Cloro", "15.00"))

        # Lo que ya se pidió cuenta: no se pide dos veces.
        pedir = {"nombre": "CLORO", "unidad": "litro", "cantidad": 15}
        pedido = compras.solicitar(self.pide, motivo="Baños", renglones=[pedir])
        self.assertEqual(self.lista(estado="por_pedir"), [])
        self.assertEqual(self.ver(cloro)["por_llegar"], "15.00")
        orden = self.pedida(cantidad=10, requerido=pedido.renglones.get())
        self.assertEqual(self.ver(cloro)["por_llegar"], "10.00")
        self.llego(orden, 4)
        visto = self.ver(cloro)
        self.assertEqual((visto["hay"], visto["por_llegar"]), ("9.00", "6.00"))
        # Si ya no se usa, no se avisa.
        Movimiento.objects.all().delete()
        ruta = f"{INSUMOS}{cloro['id']}/"
        self.cliente(self.tecnico).patch(
            ruta, {"activo": False, "nombre": "Otro"}, format="json"
        )
        self.assertEqual(self.lista(estado="por_pedir"), [])
        self.assertEqual(self.lista(estado="sin_uso"), ["Cloro"])

    def test_lo_que_llega_de_una_compra_entra_solo(self):
        cloro = self.agregar()
        orden = self.pedida()
        self.llego(orden, 10)
        visto = self.ver(cloro)
        self.assertEqual((visto["hay"], visto["por_llegar"]), ("22.00", "0.00"))
        self.assertEqual(visto["movimientos"][0]["nota"], f"Compra {orden.folio}")
        # Se anotó mal en Compras: al deshacerlo, sale de aquí.
        compras.deshacer(orden)
        self.assertEqual(self.ver(cloro)["hay"], "12.00")
        # Por caja y se gasta por litro: no se sabe cuánto es, y se avisa.
        self.llego(self.pedida(unidad="caja", cantidad=2), 2)
        visto = self.ver(cloro)
        self.assertEqual(visto["hay"], "12.00")
        self.assertIn(
            "llegó por caja (2). Anota cuánto es", visto["movimientos"][0]["nota"]
        )

    def test_la_compra_de_algo_que_no_es_insumo_sigue_igual(self):
        self.llego(self.pedida(), 10)
        self.assertFalse(Insumo.objects.exists())
