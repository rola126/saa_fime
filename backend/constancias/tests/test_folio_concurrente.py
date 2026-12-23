"""Dos secretarias emitiendo a la vez nunca reciben el mismo folio.

En SQLite lo garantiza que las escrituras se serializan; en Postgres, el candado que
toma ``Documento.siguiente_folio``. Esta prueba solo corre con Postgres
(``DATABASE_URL``).
"""

import threading
from unittest import skipUnless

from django.contrib.auth.models import User
from django.db import connection, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from constancias.models import Carrera, Documento, PlanEstudios, TipoDocumento


@skipUnless(connection.vendor == "postgresql", "El candado del folio es de Postgres")
class FolioConcurrenteTest(TransactionTestCase):
    HILOS = 8

    def setUp(self):
        carrera = Carrera.objects.create(nombre="IMTC", siglas="IMTC")
        PlanEstudios.objects.create(carrera=carrera, clave="A34", duracion_semestres=9)
        self.tipo = TipoDocumento.objects.create(
            folio_prefijo="SACAD", nombre="Constancia", cuerpo="{nombre}", lleva_pago=False
        )
        self.usuarios = [
            User.objects.create_user(f"sec{n}", password="x") for n in range(self.HILOS)
        ]

    def test_ocho_emisiones_simultaneas_reciben_folios_distintos_y_seguidos(self):
        salida = []  # (estado HTTP, folio o error)
        salida_lock = threading.Lock()
        salida_a_la_vez = threading.Barrier(self.HILOS)

        def emitir(n):
            try:
                cliente = APIClient()
                cliente.force_authenticate(self.usuarios[n])
                salida_a_la_vez.wait(timeout=30)
                r = cliente.post(
                    "/api/documentos/",
                    {
                        "alumno": {
                            "matricula": f"90000{n:02d}",
                            "nombre": f"alumno {n}",
                            "carrera": "IMTC",
                            "plan": "A34",
                        },
                        "tipo": self.tipo.pk,
                        "campos": {},
                    },
                    format="json",
                )
                resultado = (r.status_code, r.data.get("folio") or r.data)
            except Exception as error:  # noqa: BLE001 - se informa en la aserción
                resultado = (0, repr(error))
            finally:
                connections.close_all()  # cada hilo tiene su propia conexión
            with salida_lock:
                salida.append(resultado)

        hilos = [threading.Thread(target=emitir, args=(n,)) for n in range(self.HILOS)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(timeout=120)

        self.assertEqual([estado for estado, _ in salida], [201] * self.HILOS, salida)
        anio = timezone.localdate().year
        esperados = {f"SACAD-{anio}-{n:05d}" for n in range(1, self.HILOS + 1)}
        self.assertEqual({folio for _, folio in salida}, esperados)
        self.assertEqual(Documento.objects.count(), self.HILOS)
