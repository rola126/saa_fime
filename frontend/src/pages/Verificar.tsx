import { useEffect, useState, type DragEvent, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, urlApi } from '../api/client'
import { normalizarCodigo } from '../api/codigo'
import type { Verificacion } from '../api/types'

type Origen = 'codigo' | 'archivo'

function Fecha({ valor }: { valor: string }) {
  return <>{new Date(valor).toLocaleString('es-MX', { dateStyle: 'long', timeStyle: 'short' })}</>
}

/** El PDF original: incrustado en pantallas amplias; en celular solo el enlace (no lo incrustan). */
function Original({ codigo }: { codigo: string }) {
  const url = urlApi(`/verificar/${normalizarCodigo(codigo)}/pdf/`)
  const amplia =
    typeof window.matchMedia !== 'function' || window.matchMedia('(min-width: 760px)').matches
  return (
    <>
      <p>
        <a href={url} target="_blank" rel="noreferrer">
          Abrir el documento original
        </a>
      </p>
      {amplia && (
        <object
          className="vista-pdf"
          data={url}
          type="application/pdf"
          aria-label="Documento original"
        />
      )}
    </>
  )
}

function Resultado({ r, origen }: { r: Verificacion; origen: Origen }) {
  const d = r.documento

  if (r.estado === 'no_encontrado') {
    return (
      <div className="tarjeta invalido" role="status">
        <p>
          <strong>
            ✘ {origen === 'archivo' ? 'Archivo no reconocido' : 'Código no encontrado'}
          </strong>
        </p>
        {origen === 'archivo' ? (
          <>
            <p>
              Este archivo no coincide con ningún documento emitido por la Facultad. Puede haber
              sido modificado, o no ser el archivo original (una impresión escaneada o una foto no
              coinciden).
            </p>
            {r.huella && (
              <p className="huella">
                Huella SHA-256 del archivo: <code>{r.huella}</code>
              </p>
            )}
          </>
        ) : (
          <p>No existe ningún documento con ese código. Revise que lo escribió completo.</p>
        )}
      </div>
    )
  }

  if (!d) return null
  const titulo = {
    vigente:
      origen === 'archivo'
        ? '✔ Documento auténtico: el archivo es idéntico al original emitido'
        : '✔ Documento emitido y vigente',
    cancelado: '✘ Documento cancelado: fue emitido, pero ya no tiene validez',
    alterado: '✘ Registro con inconsistencias: no lo acepte y avise a la Facultad',
    no_encontrado: '',
  }[r.estado]

  return (
    <div className={`tarjeta ${r.valido ? 'valido' : 'invalido'}`} role="status">
      <p>
        <strong>{titulo}</strong>
      </p>
      {r.valido && origen === 'codigo' && (
        <p>
          El código corresponde a un documento emitido. Compare estos datos con su hoja; para
          comprobar además que su archivo no fue modificado, cárguelo abajo.
        </p>
      )}
      <dl className="datos">
        <dt>Documento</dt>
        <dd>{d.tipo}</dd>
        <dt>A nombre de</dt>
        <dd>{d.nombre}</dd>
        {d.detalles.map((f) => (
          <div key={f.etiqueta} className="fila">
            <dt>{f.etiqueta.replace(/\s*\(ej\..*\)\s*$/i, '')}</dt>
            <dd>{f.valor}</dd>
          </div>
        ))}
        <dt>Fecha de emisión</dt>
        <dd>
          <Fecha valor={d.fecha} />
        </dd>
        <dt>Emisor</dt>
        <dd>{d.emisor}</dd>
        <dt>Folio</dt>
        <dd>{d.folio}</dd>
        <dt>Código</dt>
        <dd>{d.codigo}</dd>
        <dt>Huella SHA-256</dt>
        <dd>
          <code className="huella">{d.huella_pdf}</code>
        </dd>
      </dl>
      {r.valido && <Original codigo={d.codigo} />}
    </div>
  )
}

/** Portal público: se llega con el QR (o el código) y se puede subir el PDF a comprobar. */
export default function Verificar() {
  const { codigo = '' } = useParams()
  const navigate = useNavigate()
  const [r, setR] = useState<Verificacion | null>(null)
  const [origen, setOrigen] = useState<Origen>('codigo')
  const [error, setError] = useState('')
  const [consultado, setConsultado] = useState('') // último código de la URL ya respondido
  const [subiendo, setSubiendo] = useState(false)
  const [arrastrando, setArrastrando] = useState(false)
  const consultando = subiendo || (codigo !== '' && consultado !== codigo)

  useEffect(() => {
    if (!codigo) return
    let vigente = true
    api
      .publico<Verificacion>(`/verificar/${encodeURIComponent(normalizarCodigo(codigo))}/`)
      .then((v) => {
        if (!vigente) return
        setOrigen('codigo')
        setError('')
        setR(v)
      })
      .catch(() => vigente && setError('No se pudo consultar. Intente más tarde.'))
      .finally(() => vigente && setConsultado(codigo))
    return () => {
      vigente = false
    }
  }, [codigo])

  function buscar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const escrito = new FormData(e.currentTarget).get('codigo')
    const limpio = normalizarCodigo(typeof escrito === 'string' ? escrito : '')
    if (limpio) navigate(`/verificar/${limpio}`)
  }

  async function subir(archivo: File | undefined) {
    if (!archivo) return
    setSubiendo(true)
    setError('')
    try {
      const v = await api.publicoArchivo<Verificacion>('/verificar-archivo/', archivo)
      setOrigen('archivo')
      setR(v)
    } catch {
      setError('No se pudo revisar el archivo. Verifique que sea un PDF de tamaño normal.')
    } finally {
      setSubiendo(false)
    }
  }

  function soltar(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault()
    setArrastrando(false)
    void subir(e.dataTransfer.files[0])
  }

  return (
    <main className="contenido medio">
      <h1>Verificación de documentos</h1>
      <p>
        Los documentos de la Facultad son digitales y no llevan firma. Para comprobar que uno es
        auténtico y no fue alterado, escriba su código de verificación o cargue el archivo PDF.
      </p>

      <form key={codigo} onSubmit={buscar} className="buscar">
        <label>
          Código de verificación
          <input
            name="codigo"
            defaultValue={codigo}
            placeholder="ABCD-EFGH-JKMN"
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <button className="btn" type="submit" disabled={consultando}>
          Verificar código
        </button>
      </form>

      <label
        className={`zona-archivo${arrastrando ? ' activa' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setArrastrando(true)
        }}
        onDragLeave={() => setArrastrando(false)}
        onDrop={soltar}
      >
        <span>
          <strong>Cargar el archivo PDF</strong>
          <br />
          Compruebe que es idéntico al emitido. Arrástrelo aquí o toque para elegirlo.
        </span>
        <input
          type="file"
          accept="application/pdf,.pdf"
          onChange={(e) => {
            void subir(e.target.files?.[0])
            e.target.value = ''
          }}
        />
      </label>

      {consultando && <p>Consultando…</p>}
      {error && <p className="error">{error}</p>}
      {r && !consultando && <Resultado r={r} origen={origen} />}
    </main>
  )
}
