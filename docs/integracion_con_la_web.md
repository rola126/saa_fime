# Integración del sistema de constancias con la web de la FIME

Documento para quien administra la página web. Explica qué información le va a llegar del sistema de
constancias, cómo, y qué necesita construir del lado de la web.

## 1. Idea general (en cinco líneas)

- La Facultad emite **constancias y justificantes digitales**. No llevan firma: cada uno trae un **código QR** y un
  **código de verificación** (por ejemplo `NK4Q-K5WR-NGJK`) para comprobar que es auténtico.
- El sistema que los emite vive en un servidor **dentro de la Facultad**. La web es **pública**.
- Para que cualquier persona pueda verificar un documento desde internet, el sistema **le manda a la web** una
  lista mínima de lo emitido (y de lo cancelado) cada pocos minutos.
- La web **guarda** esa lista y publica una **página de verificación**: al abrir el QR o escribir el código, dice si
  el documento es vigente, está cancelado o no existe.
- El sistema **no le pide nada a la web**: solo le envía (modelo "push"). La web nunca entra al servidor de la
  Facultad.

```
 Servidor de la Facultad                         Web de la FIME (pública)
 ┌────────────────────────┐   POST cada ~10 min  ┌────────────────────────────┐
 │ emite el documento     │ ───────────────────► │ 1. Receptor (guarda)       │
 │ (PDF + QR + código)    │   JSON firmado       │ 2. Página /verificar/CÓDIGO│ ◄── QR del documento
 └────────────────────────┘                      └────────────────────────────┘
```

## 2. Lo que la web debe construir

1. **Un receptor**: una dirección HTTPS que acepte el `POST` del sistema, compruebe la firma y guarde los
   documentos (sección 3 y 4).
2. **Una página pública de verificación** (sección 5). La dirección de esa página es la que va dentro del QR.

Las dos cosas son sencillas; en `docs/` hay un receptor de ejemplo completo en **PHP** (`receptor_ejemplo.php`) y en
**Python** (`receptor_ejemplo.py`), probados contra el sistema real.

## 3. El mensaje que llega

```
POST <la dirección del receptor>
Content-Type: application/json
X-FIME-Signature: <firma en hexadecimal>

{"documentos": [ { ... }, { ... } ]}
```

Ejemplo real de un documento:

```json
{
  "documentos": [
    {
      "folio": "SACAD-2026-00001",
      "codigo": "NK4QK5WRNGJK",
      "tipo": "Constancia de Estudios",
      "tipo_clave": "01",
      "fecha": "2026-12-13T03:32:33.288385+00:00",
      "nombre": "ANA SOFÍA TREVIÑO GARZA",
      "carrera": "Ingeniería en Sistemas Computacionales",
      "huella": "93036c8c5059a62580cee1b4626203e155f3a3ede5b0cebde66d905c6181dfb8",
      "huella_pdf": "bb25e3fc59db4b71161f0483f32a9f00f50aba7199fc2a5918b76e3909476e3c",
      "cancelado": false
    }
  ]
}
```

| Campo | Qué es |
|---|---|
| `folio` | Número del documento: `SACAD-2026-00001` (constancias) o `CE-2026-00001` (justificantes). Sirve para mostrarlo. |
| `codigo` | Código de verificación: 12 caracteres, **es la llave única** del documento. Es lo que va en el QR. |
| `tipo`, `tipo_clave` | Nombre del documento y su número de tipo: `01` Estudios, `02` Terminación, `03` Promedio, `04` Justificante. |
| `fecha` | Fecha y hora de emisión, en **UTC** (ISO 8601). Conviértela a hora de Coahuila al mostrarla. |
| `nombre` | **Nombre completo** de la persona a quien se expidió el documento, en mayúsculas, tal como está impreso en la hoja. |
| `carrera` | Carrera del alumno, tal como está impresa en la hoja. |
| `huella`, `huella_pdf` | Huellas SHA-256 del contenido y del PDF. Se guardan; por ahora no se usan para mostrar nada. |
| `cancelado` | `true` si el documento fue cancelado (no tiene validez). |

**Lo que la web recibe y debe mostrar**: el **tipo de documento** (`tipo`), el **nombre del alumno** (`nombre`)
y su **carrera** (`carrera`), junto con el folio, la fecha y si sigue vigente. Con eso quien verifica compara
contra la hoja que tiene en la mano.

**Lo que la web NO recibe**: la fotografía, el PDF, la matrícula, el promedio, el motivo de las faltas
ni nada de cobro. El sistema de la Facultad tiene su propio portal con más detalle.

Un mismo mensaje puede traer hasta **100 documentos**. Cuando un documento se cancela, **se vuelve a enviar el mismo
`codigo` con `cancelado: true`**.

## 4. La firma (para saber que el mensaje viene del sistema)

El sistema y la web comparten un **secreto** (una contraseña larga que solo ellos conocen). Cada mensaje lleva en
`X-FIME-Signature` el **HMAC-SHA256 del cuerpo, en hexadecimal minúsculas**, calculado con ese secreto.

El receptor debe:

1. Leer el cuerpo **tal como llegó** (sin volver a codificar el JSON: cambiaría la firma).
2. Calcular el HMAC-SHA256 del cuerpo con el secreto y **compararlo en tiempo constante** con la cabecera
   (`hash_equals` en PHP, `hmac.compare_digest` en Python).
3. Si no coincide: responder **401** y no guardar nada.
4. Si coincide: guardar cada documento **por su `codigo`** (si ya existe, actualizarlo).
5. Responder **200** solo si todo se guardó.

```php
$esperada = hash_hmac('sha256', file_get_contents('php://input'), getenv('FIME_SYNC_SECRET'));
if (!hash_equals($esperada, $_SERVER['HTTP_X_FIME_SIGNATURE'] ?? '')) { http_response_code(401); exit; }
```

### Reglas que importan

- **Cualquier respuesta que no sea 2xx** hace que el sistema **reintente todo el lote** en la siguiente ronda; por
  eso guardar debe ser **idempotente** (recibir el mismo documento dos veces no debe fallar ni duplicar).
- **Una cancelación es definitiva.** Si la web ya tiene un documento con `cancelado: true`, **ignora** cualquier
  mensaje posterior que lo traiga como `false` (podría ser un mensaje viejo repetido). Los ejemplos ya lo hacen.
- El orden de llegada no está garantizado.
- El sistema espera respuesta hasta **30 segundos**.
- Usa **HTTPS**. Si algún día el secreto se filtra, se cambia en los dos lados y listo.
- Sin la firma correcta, el receptor no debe aceptar nada, aunque el JSON parezca válido.

## 5. La página de verificación (la que abre el QR)

- Dirección sugerida: `https://<la-web>/verificar/<codigo>`. El QR lleva el código de **12 caracteres sin guiones**
  (`NK4QK5WRNGJK`). La hoja también lo imprime en grupos (`NK4Q-K5WR-NGJK`) para teclearlo.
- Debe tener además una **caja de texto** donde se escriba el código. Antes de buscar, **normaliza**: quitar guiones y
  espacios y pasar a mayúsculas (`nk4q-k5wr-ngjk` es el mismo código).
- Los códigos usan solo estos caracteres: `ABCDEFGHJKMNPQRSTUVWXYZ23456789` (sin 0, 1, I, L ni O, que se confunden entre sí).
- Resultado según lo guardado:

| Caso | Qué mostrar |
|---|---|
| Existe y `cancelado` es `false` | "Documento emitido y vigente": **tipo de documento**, **nombre del alumno**, **carrera**, folio y fecha de emisión. |
| Existe y `cancelado` es `true` | "Documento cancelado: fue emitido, pero ya no tiene validez". Puede mostrar tipo, nombre y carrera, pero **sin** la leyenda de vigente. |
| No existe | "Código no encontrado". Añade: *"Si el documento se emitió hace menos de 15 minutos, intente de nuevo"* (el envío no es instantáneo, ver abajo). |

- **No** muestres una lista de documentos ni permitas recorrer códigos; busca solo por código exacto y limita los
  intentos por dirección IP (por ejemplo, 30 por minuto).
- Como la página muestra el nombre completo, **el código es lo único que protege esos datos**: nunca permitas buscar
  por nombre, usa HTTPS, y evita que los buscadores indexen la página (`<meta name="robots" content="noindex">` y
  `Disallow: /verificar` en `robots.txt`).
- **No** se ofrece descargar el documento desde la web.

### Retraso normal

El sistema envía los documentos nuevos **cada 10 minutos aproximadamente** (la tarea se programa en el servidor de
la Facultad). Un documento recién emitido puede tardar ese tiempo en poder verificarse en la web.

## 6. Lo que necesita el sistema de la Facultad (para configurarlo)

La persona que administra la web debe entregar **dos datos**:

| Dato | Para qué |
|---|---|
| La dirección del receptor, p. ej. `https://fime.uadec.mx/api/constancias/recibir` | Variable `FIME_SYNC_URL` del sistema |
| La dirección de la página de verificación, p. ej. `https://fime.uadec.mx/verificar` | Variable `VERIFY_BASE_URL` (es lo que lleva el QR) |

Y ponerse de acuerdo con quien administra el sistema en el **secreto compartido** (`FIME_SYNC_SECRET`). Se genera
una vez, por ejemplo con:

```
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

y se entrega **por un medio seguro** (no por correo ni chat abierto). Los QR de los documentos ya emitidos llevan la
dirección que había al emitirlos, así que conviene **definir la dirección de verificación antes de empezar a
emitir en serio**.

## 7. Cómo probarlo antes de publicar

1. Poner el receptor de ejemplo (o el propio) en un servidor de pruebas.
2. En el sistema: `FIME_SYNC_URL=<receptor>`, `FIME_SYNC_SECRET=<secreto>` y ejecutar
   `python manage.py sincronizar_web`.
3. Resultados esperados (así se probó):

| Situación | Lo que dice el sistema |
|---|---|
| Firma correcta | `5 documento(s) sincronizados.` |
| Firma incorrecta (el receptor responde 401) | `Fallo de envío (se reintentará): 401 …` y los documentos siguen pendientes |
| No hay nada nuevo | `Nada que sincronizar.` |
| Se cancela un documento | en la siguiente ejecución se reenvía con `cancelado: true` |

## 8. Alternativa sin enviar nada a la web

En lugar de construir el receptor, la Facultad puede **publicar el portal de verificación del propio sistema**
(detrás de un proxy que solo deje pasar `/verificar` y `/api/verificar`) y poner esa dirección en
`VERIFY_BASE_URL`. Ventajas: no hay nada que construir ni retraso de 10 minutos, y el portal muestra el detalle
completo y la fotografía. Desventaja: el servidor de la Facultad queda expuesto a internet (aunque solo esas
rutas). La decisión es de la Facultad; este documento describe la opción de enviar los datos a la web.
