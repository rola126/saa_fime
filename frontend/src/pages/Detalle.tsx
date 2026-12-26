import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, api, urlApi } from '../api/client'
import { codigoConGuiones } from '../api/codigo'
import { AYUDA_PDF_NO_PAGADO, abrirPdf, mensajeDePdf } from '../api/pdf'
import type { DatosPago, Documento } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { useAvisar } from '../components/administracion/contextoAvisos'
import EnviarDocumento from '../components/EnviarDocumento'
import PagoBadge from '../components/PagoBadge'
import PagoCampos from '../components/PagoCampos'

function aPago(d: Documento): DatosPago {
  return {
    estado_pago: d.estado_pago,
    recibo: d.recibo,
    observaciones: d.observaciones,
  }
}

export default function Detalle() {
  const { folio = '' } = useParams()
  const { perfil } = useAuth()
  const [doc, setDoc] = useState<Documento | null>(null)
  const [pago, setPago] = useState<DatosPago | null>(null)
  const [errores, setErrores] = useState<Record<string, string>>({})
  const avisar = useAvisar()
  const [motivo, setMotivo] = useState('')

  useEffect(() => {
    api
      .get<Documento>(`/documentos/${folio}/`)
      .then((d) => {
        setDoc(d)
        setPago(aPago(d))
      })
      .catch(() => setErrores({ general: 'Documento no encontrado.' }))
  }, [folio])

  async function guardar(e: FormEvent) {
    e.preventDefault()
    if (!doc || !pago) return
    setErrores({})
    // Solo lo que cambió: así no se borra lo que caja registró con esta pantalla abierta.
    const cambios = Object.entries(pago).filter(([k, v]) => v !== doc[k as keyof DatosPago])
    try {
      const d = await api.patch<Documento>(`/documentos/${folio}/`, Object.fromEntries(cambios))
      setDoc(d)
      setPago(aPago(d))
      avisar('Datos de pago actualizados.')
    } catch (err) {
      setErrores(err instanceof ApiError ? err.campos() : { general: 'Error de conexión.' })
    }
  }

  async function cancelar(e: FormEvent) {
    e.preventDefault()
    if (!window.confirm('¿Cancelar este documento? No se puede deshacer.')) return
    try {
      const d = await api.post<Documento>(`/documentos/${folio}/cancelar/`, { motivo })
      setDoc(d)
      avisar('Documento cancelado.')
    } catch (err) {
      setErrores(err instanceof ApiError ? err.campos() : { general: 'Error de conexión.' })
    }
  }

  if (!doc || !pago) return <p>{errores.general ?? 'Cargando…'}</p>
  const registraPago =
    perfil?.es_admin || perfil?.permisos?.registra_pagos || doc.emitido_por === perfil?.username

  return (
    <>
      <h1>
        {doc.folio ?? 'Documento sin folio'}{' '}
        {doc.cancelado && <span className="etiqueta cancelado">CANCELADO</span>}
      </h1>
      <p>
        <span className="clave">{doc.tipo_clave}</span> <strong>{doc.tipo}</strong> —{' '}
        {doc.destinatario}
        <br />
        Emitido por {doc.emitido_por} el {new Date(doc.fecha).toLocaleString('es-MX')} ·{' '}
        <PagoBadge estado={doc.estado_pago} />
      </p>
      {doc.tiene_foto && !doc.cancelado && (
        <img
          className="foto-miniatura"
          src={urlApi(`/verificar/${doc.codigo}/foto/`)}
          alt="Fotografía con la que se emitió el documento"
        />
      )}
      <dl className="detalles">
        {doc.detalles.map((d) => (
          <div key={d.etiqueta}>
            <dt>{d.etiqueta}</dt>
            <dd>{d.valor}</dd>
          </div>
        ))}
        {doc.con_validacion !== false && (
          <div>
            <dt>Código de verificación</dt>
            <dd>{codigoConGuiones(doc.codigo)}</dd>
          </div>
        )}
      </dl>
      {!doc.cancelado && (
        <>
          <button
            className="btn"
            disabled={!doc.pdf_disponible}
            onClick={() =>
              abrirPdf(doc.folio ?? doc.codigo).catch((e) =>
                setErrores({ general: mensajeDePdf(e) }),
              )
            }
          >
            Descargar PDF
          </button>
          {!doc.pdf_disponible && <p className="ayuda">{AYUDA_PDF_NO_PAGADO}</p>}
        </>
      )}
      {doc.pdf_disponible && (
        <EnviarDocumento
          doc={doc}
          correoConfigurado={perfil?.correo_configurado ?? false}
          dominioCorreo={perfil?.correo_dominio}
        />
      )}
      {doc.cancelado && doc.cancelado_por && (
        <p className="ayuda">
          Cancelado por {doc.cancelado_por}: {doc.motivo_cancelacion}
        </p>
      )}
      {doc.cancelado && perfil?.permisos?.emite !== false && (
        <Link className="btn" to={`/emitir?de=${doc.folio ?? doc.codigo}`}>
          Hacer otro con estos datos
        </Link>
      )}
      {errores.general && (
        <p className="error" role="alert">
          {errores.general}
        </p>
      )}

      {doc.lleva_pago && registraPago && (
        <>
          <h2>Control de pago</h2>
          <form onSubmit={guardar} className="formulario">
            <PagoCampos
              valor={pago}
              errores={errores}
              onChange={(c) => setPago({ ...pago, ...c })}
            />
            <button className="btn">Guardar</button>
          </form>
        </>
      )}

      {(perfil?.es_admin || perfil?.permisos?.cancela) && !doc.cancelado && (
        <>
          <h2>Cancelar documento</h2>
          <p className="ayuda">
            Si salió con un error, cancélalo y podrás hacer otro sin volver a capturar los datos.
          </p>
          <form onSubmit={cancelar} className="formulario">
            <label>
              Motivo
              <input
                value={motivo}
                onChange={(e) => setMotivo(e.target.value)}
                required
                maxLength={200}
              />
              {errores.motivo && <span className="error">{errores.motivo}</span>}
            </label>
            <button className="btn peligro">Cancelar documento</button>
          </form>
        </>
      )}
    </>
  )
}
