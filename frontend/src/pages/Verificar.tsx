import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, urlApi } from '../api/client'
import { normalizarCodigo } from '../api/codigo'
import logoFime from '../assets/logo-fime.png'
import logoUadec from '../assets/logo-uadec.png'
import type { Verificacion } from '../api/types'

function Fecha({ valor }: { valor: string }) {
  return <>{new Date(valor).toLocaleString('es-MX', { dateStyle: 'long', timeStyle: 'short' })}</>
}

function Resultado({ r }: { r: Verificacion }) {
  const d = r.documento

  if (r.estado === 'no_encontrado' || !d) {
    return (
      <div className="tarjeta invalido" role="status">
        <p>
          <strong>✘ Código no encontrado</strong>
        </p>
        <p>No existe ningún documento con ese código. Revise que lo escribió completo.</p>
      </div>
    )
  }

  const titulo = {
    vigente: '✔ Documento emitido y vigente',
    cancelado: '✘ Documento cancelado: fue emitido, pero ya no tiene validez',
    alterado: '✘ Registro con inconsistencias: no lo acepte y avise a la Facultad',
    no_encontrado: '',
  }[r.estado]

  return (
    <div className={`tarjeta ${r.valido ? 'valido' : 'invalido'}`} role="status">
      <p>
        <strong>{titulo}</strong>
      </p>
      {r.valido && (
        <p>
          El código corresponde a un documento emitido por la Facultad. Compare estos datos con los
          de su documento: deben ser idénticos.
        </p>
      )}
      {r.valido && d.tiene_foto && (
        <figure className="foto-verificacion">
          <img
            src={urlApi(`/verificar/${encodeURIComponent(normalizarCodigo(d.codigo))}/foto/`)}
            alt="Fotografía de la persona a quien se expidió el documento"
          />
          <figcaption>Compare esta fotografía con la persona que presenta el documento.</figcaption>
        </figure>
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
        {d.folio && (
          <>
            <dt>Folio</dt>
            <dd>{d.folio}</dd>
          </>
        )}
        <dt>Código</dt>
        <dd>{d.codigo}</dd>
      </dl>
    </div>
  )
}

/** Portal público: se llega con el QR de la hoja o escribiendo su código de verificación. */
export default function Verificar() {
  const { codigo = '' } = useParams()
  const navigate = useNavigate()
  const [r, setR] = useState<Verificacion | null>(null)
  const [error, setError] = useState('')
  const [consultado, setConsultado] = useState('') // último código de la URL ya respondido
  const consultando = codigo !== '' && consultado !== codigo

  useEffect(() => {
    if (!codigo) return
    let vigente = true
    api
      .publico<Verificacion>(`/verificar/${encodeURIComponent(normalizarCodigo(codigo))}/`)
      .then((v) => {
        if (!vigente) return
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

  return (
    <main className="contenido medio">
      <header className="logos">
        <img src={logoFime} alt="FIME Unidad Norte" width={480} height={291} />
        <img src={logoUadec} alt="Universidad Autónoma de Coahuila" width={440} height={183} />
      </header>
      <h1>Verificación de documentos</h1>
      <p>
        Los documentos de la Facultad son digitales y no llevan firma. Para comprobar que uno es
        auténtico, escanee el código QR de la hoja o escriba su código de verificación.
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

      {consultando && <p>Consultando…</p>}
      {error && <p className="error">{error}</p>}
      {r && !consultando && !error && <Resultado r={r} />}
    </main>
  )
}
