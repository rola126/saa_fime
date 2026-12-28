import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, urlApi } from '../api/client'
import { normalizarCodigo } from '../api/codigo'
import { primerMensaje } from '../api/errores'
import type { VerificacionArchivoInsignia, VerificacionInsignia } from '../api/types'
import Encabezado from '../components/Encabezado'

function esUrlSegura(url: string): boolean {
  return /^https?:\/\//i.test(url.trim())
}

function Fecha({ valor }: { valor: string }) {
  return <>{new Date(valor).toLocaleString('es-MX', { dateStyle: 'long', timeStyle: 'short' })}</>
}

function ResultadoInsignia({ r }: { r: VerificacionInsignia }) {
  const [copiado, setCopiado] = useState(false)
  const c = r.credencial
  const cripto = r.verificacion_criptografica

  if (r.estado === 'no_encontrado' || !c) {
    return (
      <div className="tarjeta invalido" role="status">
        <p>
          <strong>✘ Código no encontrado</strong>
        </p>
        <p>No existe ninguna insignia digital con ese código. Revise que lo escribió completo.</p>
      </div>
    )
  }

  const titulo = {
    vigente: '✔ Insignia auténtica y vigente',
    vencida: '✘ Insignia auténtica, pero ya venció',
    revocada: '✘ Insignia revocada por la Facultad: ya no tiene validez',
    alterada: '✘ Firma criptográfica inválida: no la acepte y avise a la Facultad',
    no_encontrado: '',
  }[r.estado]

  async function copiar() {
    if (!c) return
    try {
      await navigator.clipboard.writeText(c.url_verificacion)
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2500)
    } catch {
      setCopiado(false)
    }
  }

  const rutaBase = `/badges/publico/credenciales/${encodeURIComponent(c.codigo)}`

  return (
    <div className={`tarjeta ${r.valido ? 'valido' : 'invalido'}`} role="status">
      <p>
        <strong>{titulo}</strong>
      </p>
      {r.estado === 'revocada' && c.motivo_revocacion && (
        <p>
          <strong>Motivo de revocación:</strong> {c.motivo_revocacion}
        </p>
      )}
      <div className="badge-publico-cabecera">
        <img
          className="badge-emblema"
          src={urlApi(`${rutaBase}/imagen.png`)}
          alt={`Insignia ${c.insignia_nombre}`}
        />
        <div>
          <h2>{c.insignia_nombre}</h2>
          <p className="ayuda">
            {c.insignia_tipo_texto} · {c.emisor}
          </p>
          {c.etiquetas.length > 0 && (
            <div className="badge-etiquetas">
              {c.etiquetas.map((t) => (
                <span key={t} className="etiqueta beca">
                  {t}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      <dl className="datos">
        <dt>Otorgada a</dt>
        <dd>{c.receptor_nombre}</dd>
        <dt>Descripción</dt>
        <dd>{c.descripcion}</dd>
        <dt>Criterios</dt>
        <dd>{c.criterios}</dd>
        <dt>Emitida</dt>
        <dd>
          <Fecha valor={c.emitida_en} />
        </dd>
        <dt>Vigencia</dt>
        <dd>{c.vence_en ? <Fecha valor={c.vence_en} /> : 'Permanente (sin vencimiento)'}</dd>
        <dt>Folio</dt>
        <dd>{c.folio}</dd>
        <dt>Código</dt>
        <dd>{c.codigo_formateado}</dd>
        {c.evidencia_nota && (
          <>
            <dt>Evidencia</dt>
            <dd>{c.evidencia_nota}</dd>
          </>
        )}
        {c.evidencia_url && esUrlSegura(c.evidencia_url) && (
          <>
            <dt>Enlace de evidencia</dt>
            <dd>
              <a href={c.evidencia_url} target="_blank" rel="noopener noreferrer">
                {c.evidencia_url}
              </a>
            </dd>
          </>
        )}
        {cripto && (
          <>
            <dt>Verificación OB 3.0</dt>
            <dd>
              {cripto.json_ld_valida ? '✔ JSON-LD' : '✘ JSON-LD'} ·{' '}
              {cripto.vc_jwt_valida ? '✔ VC-JWT' : '✘ VC-JWT'} ({cripto.algoritmo})
              <br />
              <span className="ayuda">Emisor DID: {cripto.did}</span>
            </dd>
          </>
        )}
      </dl>

      <div className="acciones">
        {r.valido && esUrlSegura(c.url_linkedin) && (
          <a className="btn" href={c.url_linkedin} target="_blank" rel="noopener noreferrer">
            Agregar a LinkedIn
          </a>
        )}
        <a
          className="btn secundario"
          href={urlApi(`${rutaBase}/imagen.png?descargar=1`)}
          download={`${c.folio}-ob3.png`}
        >
          Descargar PNG (OB 3.0)
        </a>
        <a
          className="btn secundario"
          href={urlApi(`${rutaBase}/pdf/`)}
          target="_blank"
          rel="noreferrer"
        >
          Certificado PDF
        </a>
        <a
          className="btn secundario"
          href={urlApi(`${rutaBase}/`)}
          target="_blank"
          rel="noreferrer"
        >
          JSON-LD
        </a>
        <a
          className="btn secundario"
          href={urlApi(`${rutaBase}/jwt/`)}
          target="_blank"
          rel="noreferrer"
        >
          VC-JWT
        </a>
        <button type="button" className="btn secundario" onClick={() => void copiar()}>
          {copiado ? 'Enlace copiado' : 'Copiar enlace'}
        </button>
      </div>
    </div>
  )
}

function VerificadorArchivo() {
  const [jwtTexto, setJwtTexto] = useState('')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [res, setRes] = useState<VerificacionArchivoInsignia | null>(null)
  const [error, setError] = useState('')
  const [revisando, setRevisando] = useState(false)

  async function revisarPng(e: ChangeEvent<HTMLInputElement>) {
    const seleccionado = e.target.files?.[0] ?? null
    setArchivo(seleccionado)
    if (!seleccionado) return
    setRevisando(true)
    setError('')
    setRes(null)
    try {
      const form = new FormData()
      form.append('archivo', seleccionado)
      setRes(
        await api.publicoForm<VerificacionArchivoInsignia>(
          '/badges/publico/verificar-archivo/',
          form,
        ),
      )
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setRevisando(false)
    }
  }

  async function revisarJwt(e: FormEvent) {
    e.preventDefault()
    if (!jwtTexto.trim()) return
    setRevisando(true)
    setError('')
    setRes(null)
    try {
      setRes(
        await api.publico<VerificacionArchivoInsignia>('/badges/publico/verificar-archivo/', {
          jwt: jwtTexto.trim(),
        }),
      )
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setRevisando(false)
    }
  }

  return (
    <section className="bloque">
      <h2>Comprobar un PNG horneado o VC-JWT</h2>
      <p className="ayuda">
        Si recibiste una imagen PNG descargada de esta plataforma o un token VC-JWT, súbelo o pégalo
        aquí para validar su firma criptográfica Ed25519 y su estado de revocación.
      </p>
      <div className="edicion-campos">
        <label>
          Archivo PNG horneado (Open Badges 3.0)
          <input type="file" accept="image/png" onChange={(e) => void revisarPng(e)} />
          {archivo && <span className="ayuda">Revisando: {archivo.name}</span>}
        </label>
        <form onSubmit={(e) => void revisarJwt(e)}>
          <label>
            O pega un token VC-JWT
            <textarea
              rows={3}
              value={jwtTexto}
              onChange={(e) => setJwtTexto(e.target.value)}
              placeholder="eyJhbGciOiJFZERTQSIs..."
            />
          </label>
          <div className="acciones">
            <button type="submit" className="btn secundario" disabled={revisando}>
              {revisando ? 'Comprobando…' : 'Verificar VC-JWT'}
            </button>
          </div>
        </form>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {res && (
        <div className={`tarjeta ${res.valido ? 'valido' : 'invalido'}`} role="status">
          <p>
            <strong>{res.valido ? '✔ Credencial válida' : `✘ No válida (${res.estado})`}</strong>
          </p>
          <p>{res.detalle}</p>
          {res.insignia_nombre && (
            <p className="ayuda">
              {res.insignia_nombre}
              {res.receptor_nombre ? ` · Otorgada a ${res.receptor_nombre}` : ''}
              {res.codigo ? ` · Código ${res.codigo}` : ''}
            </p>
          )}
        </div>
      )}
    </section>
  )
}

/** Portal público de verificación de insignias Open Badges 3.0. */
export default function InsigniaPublica() {
  const { codigo = '' } = useParams()
  const navigate = useNavigate()
  const [r, setR] = useState<VerificacionInsignia | null>(null)
  const [error, setError] = useState('')
  const [consultado, setConsultado] = useState('')
  const consultando = codigo !== '' && consultado !== codigo

  useEffect(() => {
    if (!codigo) return
    let vigente = true
    api
      .publico<VerificacionInsignia>(
        `/badges/publico/verificar/${encodeURIComponent(normalizarCodigo(codigo))}/`,
      )
      .then((v) => {
        if (!vigente) return
        setError('')
        setR(v)
      })
      .catch(() => vigente && setError('No se pudo consultar la insignia. Intente más tarde.'))
      .finally(() => vigente && setConsultado(codigo))
    return () => {
      vigente = false
    }
  }, [codigo])

  function buscar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const escrito = new FormData(e.currentTarget).get('codigo')
    const limpio = normalizarCodigo(typeof escrito === 'string' ? escrito : '')
    if (limpio) navigate(`/insignia/${limpio}`)
  }

  return (
    <>
      <Encabezado titulo="FIME Unidad Norte" />
      <main className="contenido medio">
        <h1>Verificación de insignias (Open Badges 3.0)</h1>
        <p>
          Las insignias digitales de la Facultad están firmadas criptográficamente con{' '}
          <strong>Ed25519</strong> bajo el estándar internacional Open Badges 3.0 (W3C Verifiable
          Credentials).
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
            Verificar
          </button>
        </form>

        {consultando && <p>Comprobando firma digital…</p>}
        {error && <p className="error">{error}</p>}
        {r && !consultando && !error && <ResultadoInsignia r={r} />}

        <VerificadorArchivo />

        <p className="ayuda">
          Llave pública del emisor:{' '}
          <a href="/.well-known/did.json" target="_blank" rel="noreferrer">
            /.well-known/did.json
          </a>{' '}
          ·{' '}
          <a href={urlApi('/badges/publico/revocaciones/')} target="_blank" rel="noreferrer">
            Lista de revocaciones
          </a>
        </p>
      </main>
    </>
  )
}
