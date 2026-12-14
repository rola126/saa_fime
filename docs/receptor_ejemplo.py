"""Receptor de ejemplo para la web de la FIME (solo biblioteca estándar de Python).

Sirve para probar la integración y como referencia de lo que debe hacer el receptor
real, en el lenguaje que use la web:

  1. Leer el cuerpo TAL CUAL llegó (sin volver a serializar el JSON).
  2. Calcular HMAC-SHA256 del cuerpo con el secreto compartido y compararlo, en tiempo
     constante, con la cabecera X-FIME-Signature. Si no coincide: responder 401.
  3. Guardar cada documento por su ``codigo`` (insertar o actualizar).
  4. Una cancelación es definitiva: un documento ya cancelado nunca vuelve a vigente.
  5. Responder 200 solo si se guardó todo; ante cualquier otra respuesta el sistema
     reintenta el lote completo más tarde.

Uso:  FIME_SYNC_SECRET=el-secreto python receptor_ejemplo.py  (escucha en el puerto 9000)
"""

import hashlib
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

SECRETO = os.environ["FIME_SYNC_SECRET"].encode()
DOCUMENTOS: dict[str, dict] = {}  # en la web real: una tabla, con "codigo" único


def firma_valida(cuerpo: bytes, recibida: str) -> bool:
    esperada = hmac.new(SECRETO, cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada, recibida or "")


def guardar(documento: dict) -> None:
    anterior = DOCUMENTOS.get(documento["codigo"])
    if anterior and anterior["cancelado"]:
        return  # cancelado es definitivo: un mensaje viejo no lo "revive"
    DOCUMENTOS[documento["codigo"]] = documento


class Receptor(BaseHTTPRequestHandler):
    def do_POST(self):
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not firma_valida(cuerpo, self.headers.get("X-FIME-Signature", "")):
            return self.responder(401, "firma inválida")
        try:
            lote = json.loads(cuerpo)["documentos"]
            for documento in lote:
                guardar(documento)
        except (ValueError, KeyError, TypeError):
            return self.responder(400, "cuerpo inválido")
        print(f"recibidos {len(lote)}; en total {len(DOCUMENTOS)}", flush=True)
        self.responder(200, "ok")

    def responder(self, codigo: int, texto: str) -> None:
        self.send_response(codigo)
        self.end_headers()
        self.wfile.write(texto.encode())

    def log_message(self, *args):  # sin ruido en consola
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 9000), Receptor).serve_forever()
