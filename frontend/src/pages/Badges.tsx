import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, urlApi } from '../api/client'
import { primerMensaje } from '../api/errores'
import { abrirArchivo, mensajeDePdf } from '../api/pdf'
import { guardarArchivo } from '../api/reportes'
import type {
  Credencial,
  EstadoCredencial,
  Insignia,
  Pagina,
  ResultadoEmisionMasiva,
  ResumenBadges,
} from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { Campo } from '../components/administracion/Formulario'
import Panel from '../components/administracion/Panel'
import Paginacion from '../components/Paginacion'
import { manejaBadges } from '../modulos'
import { conHora, soloDia } from '../utils/fecha'

const ETIQUETA_ESTADO: Record<EstadoCredencial, string> = {
  vigente: 'Vigente',
  vencida: 'Vencida',
  revocada: 'Revocada',
}

const CLASE_ESTADO: Record<EstadoCredencial, string> = {
  vigente: 'etiqueta pagado',
  vencida: 'etiqueta pendiente',
  revocada: 'etiqueta cancelado',
}

function esUrlSegura(url: string): boolean {
  return /^https?:\/\//i.test(url.trim())
}

export default function Badges() {
  const { perfil } = useAuth()
  const gestiona = Boolean(perfil && manejaBadges(perfil))
  const [params, setParams] = useSearchParams()
  const [pagina, setPagina] = useState(1)
  const [busqueda, setBusqueda] = useState('')
  const [filtroEstado, setFiltroEstado] = useState('')
  const [filtroInsignia, setFiltroInsignia] = useState('')
  const [lista, setLista] = useState<Pagina<Credencial> | null>(null)
  const [insignias, setInsignias] = useState<Insignia[]>([])
  const [resumen, setResumen] = useState<ResumenBadges | null>(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [detalle, setDetalle] = useState<Credencial | null>(null)
  const [modalEmitir, setModalEmitir] = useState(false)
  const [modalMasivo, setModalMasivo] = useState(false)

  // Emisión individual
  const [insSel, setInsSel] = useState('')
  const [tipoRec, setTipoRec] = useState<'alumno' | 'empleado' | 'externo'>('alumno')
  const [matricula, setMatricula] = useState('')
  const [expediente, setExpediente] = useState('')
  const [recNombre, setRecNombre] = useState('')
  const [recCorreo, setRecCorreo] = useState('')
  const [evUrl, setEvUrl] = useState('')
  const [evNota, setEvNota] = useState('')
  const [errEmitir, setErrEmitir] = useState('')
  const [enviando, setEnviando] = useState(false)

  // Emisión masiva
  const [masIns, setMasIns] = useState('')
  const [masTipo, setMasTipo] = useState<'alumno' | 'empleado' | 'externo'>('alumno')
  const [masLista, setMasLista] = useState('')
  const [masEvUrl, setMasEvUrl] = useState('')
  const [masEvNota, setMasEvNota] = useState('')
  const [resMasivo, setResMasivo] = useState<ResultadoEmisionMasiva | null>(null)
  const [errMasivo, setErrMasivo] = useState('')

  // Revocación
  const [motivoRev, setMotivoRev] = useState('')
  const [errRev, setErrRev] = useState('')

  const cargar = useCallback(async () => {
    const q = new URLSearchParams({ page: String(pagina) })
    if (busqueda.trim()) q.set('q', busqueda.trim())
    if (filtroEstado) q.set('estado', filtroEstado)
    if (filtroInsignia) q.set('insignia', filtroInsignia)
    try {
      const [l, cat, r] = await Promise.all([
        api.get<Pagina<Credencial>>(`/badges/credenciales/?${q}`),
        api.get<Pagina<Insignia>>('/badges/insignias/?activa=true&page=1'),
        api.get<ResumenBadges>('/badges/resumen/'),
      ])
      setLista(l)
      setInsignias(cat.results)
      setResumen(r)
      setError('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }, [pagina, busqueda, filtroEstado, filtroInsignia])

  useEffect(() => {
    void cargar()
  }, [cargar])

  const credParam = params.get('credencial')
  useEffect(() => {
    if (!credParam || !/^\d+$/.test(credParam)) return
    let vigente = true
    api
      .get<Credencial>(`/badges/credenciales/${credParam}/`)
      .then((c) => {
        if (!vigente) return
        setDetalle(c)
        setMotivoRev('')
        setErrRev('')
      })
      .catch(() => undefined)
    return () => {
      vigente = false
    }
  }, [credParam])

  function cerrarDetalle() {
    setDetalle(null)
    if (params.has('credencial')) {
      const copia = new URLSearchParams(params)
      copia.delete('credencial')
      setParams(copia, { replace: true })
    }
  }

  async function abrirDetalle(id: number) {
    try {
      setDetalle(await api.get<Credencial>(`/badges/credenciales/${id}/`))
      setMotivoRev('')
      setErrRev('')
    } catch (e) {
      setError(primerMensaje(e))
    }
  }

  async function emitir(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setErrEmitir('')
    try {
      const creada = await api.post<Credencial>('/badges/credenciales/', {
        insignia: Number(insSel),
        matricula: tipoRec === 'alumno' ? matricula.trim() : '',
        expediente: tipoRec === 'empleado' ? expediente.trim() : '',
        receptor_nombre: tipoRec === 'externo' ? recNombre.trim() : '',
        receptor_correo: tipoRec === 'externo' ? recCorreo.trim() : '',
        evidencia_url: evUrl.trim(),
        evidencia_nota: evNota.trim(),
      })
      setModalEmitir(false)
      setAviso(`Insignia ${creada.folio} emitida y firmada.`)
      setDetalle(creada)
      await cargar()
    } catch (err) {
      setErrEmitir(primerMensaje(err))
    } finally {
      setEnviando(false)
    }
  }

  async function emitirEnLote(e: FormEvent) {
    e.preventDefault()
    setEnviando(true)
    setErrMasivo('')
    setResMasivo(null)
    const lineas = masLista
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean)
    try {
      const cuerpo =
        masTipo === 'alumno'
          ? { insignia: Number(masIns), matriculas: lineas }
          : masTipo === 'empleado'
            ? { insignia: Number(masIns), expedientes: lineas }
            : {
                insignia: Number(masIns),
                externos: lineas.map((linea) => {
                  const [nombre, correo = ''] = linea.split(',').map((s) => s.trim())
                  return { nombre, correo }
                }),
              }
      const resp = await api.post<ResultadoEmisionMasiva>('/badges/credenciales/masivo/', {
        ...cuerpo,
        evidencia_url: masEvUrl.trim(),
        evidencia_nota: masEvNota.trim(),
      })
      setResMasivo(resp)
      setAviso(`Lote procesado: ${resp.emitidas_count} emitida(s).`)
      await cargar()
    } catch (err) {
      setErrMasivo(primerMensaje(err))
    } finally {
      setEnviando(false)
    }
  }

  async function revocar(e: FormEvent) {
    e.preventDefault()
    if (!detalle) return
    setEnviando(true)
    setErrRev('')
    try {
      const act = await api.post<Credencial>(`/badges/credenciales/${detalle.id}/revocar/`, {
        motivo: motivoRev.trim(),
      })
      setDetalle(act)
      setMotivoRev('')
      setAviso(`Credencial ${act.folio} revocada y publicada en la lista OB 3.0.`)
      await cargar()
    } catch (err) {
      setErrRev(primerMensaje(err))
    } finally {
      setEnviando(false)
    }
  }

  async function descargarPdf(cred: Credencial) {
    try {
      await abrirArchivo(`/badges/credenciales/${cred.id}/pdf/`, `${cred.folio}.pdf`)
    } catch (err) {
      setError(mensajeDePdf(err))
    }
  }

  async function descargarPng(cred: Credencial) {
    try {
      const blob = await api.blob(`/badges/credenciales/${cred.id}/imagen/`)
      guardarArchivo(blob, `${cred.folio}-ob3.png`)
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  async function descargarExcel() {
    try {
      const q = new URLSearchParams()
      if (busqueda.trim()) q.set('q', busqueda.trim())
      if (filtroEstado) q.set('estado', filtroEstado)
      if (filtroInsignia) q.set('insignia', filtroInsignia)
      const blob = await api.blob(`/badges/credenciales/excel/?${q}`)
      guardarArchivo(blob, 'badges-emitidas.xlsx')
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  const hayCatalogo = insignias.length > 0

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Insignias emitidas</h1>
        <div className="acciones">
          {gestiona && (
            <>
              <button
                className="btn"
                disabled={!hayCatalogo}
                onClick={() => {
                  setErrEmitir('')
                  setInsSel(String(insignias[0]?.id ?? ''))
                  setMatricula('')
                  setExpediente('')
                  setRecNombre('')
                  setRecCorreo('')
                  setEvUrl('')
                  setEvNota('')
                  setModalEmitir(true)
                }}
              >
                Emitir insignia
              </button>
              <button
                className="btn secundario"
                disabled={!hayCatalogo}
                onClick={() => {
                  setErrMasivo('')
                  setResMasivo(null)
                  setMasIns(String(insignias[0]?.id ?? ''))
                  setMasLista('')
                  setMasEvUrl('')
                  setMasEvNota('')
                  setModalMasivo(true)
                }}
              >
                Emisión masiva
              </button>
              <button className="btn secundario" onClick={() => void descargarExcel()}>
                Descargar Excel
              </button>
            </>
          )}
        </div>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {aviso && <p className="aviso">{aviso}</p>}

      {resumen && (
        <div className="cifras">
          <div className="cifra">
            <strong>{resumen.emitidas_vigentes}</strong>
            <span>vigentes</span>
          </div>
          <div className="cifra">
            <strong>{resumen.emitidas_mes}</strong>
            <span>emitidas este mes</span>
          </div>
          <div className="cifra">
            <strong>{resumen.insignias_activas}</strong>
            <span>insignias activas</span>
          </div>
          <div className="cifra">
            <strong>{resumen.revocadas}</strong>
            <span>revocadas</span>
          </div>
        </div>
      )}

      {!hayCatalogo && (
        <div className="bloque">
          <p className="ayuda">
            Aún no hay insignias activas en el catálogo. Crea la primera en{' '}
            <Link to="/catalogo-badges">Catálogo de insignias</Link> (por ejemplo, «Programador Jr.
            en Python») para empezar a emitir credenciales Open Badges 3.0.
          </p>
        </div>
      )}

      <div className="herramientas">
        <input
          type="search"
          placeholder="Buscar por folio BG-, código, receptor o insignia…"
          value={busqueda}
          onChange={(e) => {
            setBusqueda(e.target.value)
            setPagina(1)
          }}
        />
        <select
          aria-label="Filtrar por insignia"
          value={filtroInsignia}
          onChange={(e) => {
            setFiltroInsignia(e.target.value)
            setPagina(1)
          }}
        >
          <option value="">Todas las insignias</option>
          {insignias.map((ins) => (
            <option key={ins.id} value={String(ins.id)}>
              {ins.nombre}
            </option>
          ))}
        </select>
        <div className="chips" role="group" aria-label="Estado">
          {[
            ['', 'Todas'],
            ['vigente', 'Vigentes'],
            ['vencida', 'Vencidas'],
            ['revocada', 'Revocadas'],
          ].map(([valor, etiqueta]) => (
            <button
              key={valor}
              type="button"
              className={filtroEstado === valor ? 'chip activo' : 'chip'}
              onClick={() => {
                setFiltroEstado(valor)
                setPagina(1)
              }}
            >
              {etiqueta}
            </button>
          ))}
        </div>
      </div>

      {lista && lista.results.length === 0 ? (
        <p className="vacio">No hay insignias emitidas que coincidan.</p>
      ) : (
        <table className="tabla-responsiva">
          <thead>
            <tr>
              <th>Folio</th>
              <th>Insignia</th>
              <th>Receptor</th>
              <th>Emitida</th>
              <th>Estado</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {lista?.results.map((c) => (
              <tr key={c.id}>
                <td data-label="Folio">
                  <button
                    type="button"
                    className="como-enlace"
                    onClick={() => void abrirDetalle(c.id)}
                  >
                    {c.folio}
                  </button>
                  <br />
                  <span className="ayuda">{c.codigo_formateado}</span>
                </td>
                <td data-label="Insignia">{c.insignia_nombre}</td>
                <td data-label="Receptor">
                  {c.receptor_nombre}
                  <br />
                  <span className="ayuda">
                    {c.alumno_matricula
                      ? `Alumno ${c.alumno_matricula}`
                      : c.empleado_expediente
                        ? `Empleado ${c.empleado_expediente}`
                        : 'Externo'}
                  </span>
                </td>
                <td data-label="Emitida">{soloDia(c.emitida_en)}</td>
                <td data-label="Estado">
                  <span className={CLASE_ESTADO[c.estado]}>{ETIQUETA_ESTADO[c.estado]}</span>
                </td>
                <td data-label="Acciones">
                  <button
                    type="button"
                    className="como-enlace"
                    onClick={() => void abrirDetalle(c.id)}
                  >
                    Ver
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {lista && <Paginacion pagina={pagina} total={lista.count} onCambio={setPagina} />}

      {modalEmitir && (
        <Panel titulo="Emitir insignia" onCerrar={() => setModalEmitir(false)}>
          <form onSubmit={(e) => void emitir(e)}>
            <Campo etiqueta="Insignia">
              <select required value={insSel} onChange={(e) => setInsSel(e.target.value)}>
                {insignias.map((ins) => (
                  <option key={ins.id} value={String(ins.id)}>
                    {ins.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <div className="chips" role="group" aria-label="Tipo de receptor">
              {[
                ['alumno', 'Alumno'],
                ['empleado', 'Empleado'],
                ['externo', 'Externo'],
              ].map(([val, lbl]) => (
                <button
                  key={val}
                  type="button"
                  className={tipoRec === val ? 'chip activo' : 'chip'}
                  onClick={() => setTipoRec(val as 'alumno' | 'empleado' | 'externo')}
                >
                  {lbl}
                </button>
              ))}
            </div>
            {tipoRec === 'alumno' && (
              <Campo etiqueta="Matrícula">
                <input
                  required
                  value={matricula}
                  placeholder="Ej. 25001122"
                  onChange={(e) => setMatricula(e.target.value)}
                />
              </Campo>
            )}
            {tipoRec === 'empleado' && (
              <Campo etiqueta="Expediente">
                <input
                  required
                  value={expediente}
                  placeholder="Ej. EMP-901"
                  onChange={(e) => setExpediente(e.target.value)}
                />
              </Campo>
            )}
            {tipoRec === 'externo' && (
              <>
                <Campo etiqueta="Nombre completo">
                  <input
                    required
                    value={recNombre}
                    onChange={(e) => setRecNombre(e.target.value)}
                  />
                </Campo>
                <Campo etiqueta="Correo electrónico (opcional)">
                  <input
                    type="email"
                    value={recCorreo}
                    onChange={(e) => setRecCorreo(e.target.value)}
                  />
                </Campo>
              </>
            )}
            <Campo etiqueta="Enlace de evidencia (opcional, https://…)">
              <input
                type="url"
                value={evUrl}
                placeholder="https://github.com/..."
                onChange={(e) => setEvUrl(e.target.value)}
              />
            </Campo>
            <Campo etiqueta="Nota de evidencia (opcional)">
              <textarea rows={2} value={evNota} onChange={(e) => setEvNota(e.target.value)} />
            </Campo>
            {errEmitir && (
              <p className="error" role="alert">
                {errEmitir}
              </p>
            )}
            <div className="acciones">
              <button type="submit" className="btn" disabled={enviando}>
                {enviando ? 'Firmando…' : 'Emitir y firmar'}
              </button>
              <button
                type="button"
                className="btn secundario"
                onClick={() => setModalEmitir(false)}
              >
                Cancelar
              </button>
            </div>
          </form>
        </Panel>
      )}

      {modalMasivo && (
        <Panel titulo="Emisión masiva de insignias" onCerrar={() => setModalMasivo(false)}>
          <form onSubmit={(e) => void emitirEnLote(e)}>
            <Campo etiqueta="Insignia">
              <select required value={masIns} onChange={(e) => setMasIns(e.target.value)}>
                {insignias.map((ins) => (
                  <option key={ins.id} value={String(ins.id)}>
                    {ins.nombre}
                  </option>
                ))}
              </select>
            </Campo>
            <div className="chips" role="group" aria-label="Tipo de destinatarios">
              {[
                ['alumno', 'Matrículas'],
                ['empleado', 'Expedientes'],
                ['externo', 'Externos (Nombre, correo)'],
              ].map(([val, lbl]) => (
                <button
                  key={val}
                  type="button"
                  className={masTipo === val ? 'chip activo' : 'chip'}
                  onClick={() => setMasTipo(val as 'alumno' | 'empleado' | 'externo')}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <Campo etiqueta="Una entrada por línea">
              <textarea
                required
                rows={6}
                value={masLista}
                placeholder={
                  masTipo === 'alumno'
                    ? '25001122\n25003344'
                    : masTipo === 'empleado'
                      ? 'EMP-901\nEMP-902'
                      : 'Ana López, ana@ejemplo.org\nCarlos Ruiz, carlos@ejemplo.org'
                }
                onChange={(e) => setMasLista(e.target.value)}
              />
            </Campo>
            <Campo etiqueta="Enlace de evidencia común (opcional)">
              <input type="url" value={masEvUrl} onChange={(e) => setMasEvUrl(e.target.value)} />
            </Campo>
            <Campo etiqueta="Nota de evidencia común (opcional)">
              <textarea rows={2} value={masEvNota} onChange={(e) => setMasEvNota(e.target.value)} />
            </Campo>
            {errMasivo && (
              <p className="error" role="alert">
                {errMasivo}
              </p>
            )}
            <div className="acciones">
              <button type="submit" className="btn" disabled={enviando}>
                {enviando ? 'Emitiendo…' : 'Emitir lote'}
              </button>
              <button
                type="button"
                className="btn secundario"
                onClick={() => setModalMasivo(false)}
              >
                Cerrar
              </button>
            </div>
          </form>
          {resMasivo && (
            <section className="bloque">
              <h3>Resultado</h3>
              <p>
                Emitidas: <strong>{resMasivo.emitidas_count}</strong> · Omitidas (ya vigentes):{' '}
                <strong>{resMasivo.omitidas.length}</strong> · Errores:{' '}
                <strong>{resMasivo.errores.length}</strong>
              </p>
              {resMasivo.errores.length > 0 && (
                <ul>
                  {resMasivo.errores.map((er) => (
                    <li key={er.referencia}>
                      {er.referencia}: {er.motivo}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </Panel>
      )}

      {detalle && (
        <Panel titulo={`${detalle.folio} · ${detalle.insignia_nombre}`} onCerrar={cerrarDetalle}>
          <div className="badge-publico-cabecera">
            <img
              className="badge-emblema-mini"
              src={urlApi(`/badges/publico/credenciales/${detalle.codigo}/imagen.png`)}
              alt={detalle.insignia_nombre}
            />
            <div>
              <p>
                <span className={CLASE_ESTADO[detalle.estado]}>
                  {ETIQUETA_ESTADO[detalle.estado]}
                </span>
              </p>
              <p>
                <strong>{detalle.receptor_nombre}</strong>
              </p>
              <p className="ayuda">Código: {detalle.codigo_formateado}</p>
            </div>
          </div>

          <dl className="datos">
            <dt>Emitida</dt>
            <dd>
              {conHora(detalle.emitida_en)} ({detalle.emitida_por_nombre})
            </dd>
            <dt>Vigencia</dt>
            <dd>{detalle.vence_en ? soloDia(detalle.vence_en) : 'Permanente'}</dd>
            {detalle.evidencia_url && esUrlSegura(detalle.evidencia_url) && (
              <>
                <dt>Evidencia</dt>
                <dd>
                  <a href={detalle.evidencia_url} target="_blank" rel="noopener noreferrer">
                    {detalle.evidencia_url}
                  </a>
                </dd>
              </>
            )}
            {detalle.evidencia_nota && (
              <>
                <dt>Nota</dt>
                <dd>{detalle.evidencia_nota}</dd>
              </>
            )}
            {detalle.revocada_en && (
              <>
                <dt>Revocada</dt>
                <dd>
                  {conHora(detalle.revocada_en)} ({detalle.revocada_por_nombre}) —{' '}
                  {detalle.motivo_revocacion}
                </dd>
              </>
            )}
          </dl>

          <div className="acciones">
            <Link className="btn" to={`/insignia/${detalle.codigo}`}>
              Ver página pública
            </Link>
            {detalle.estado === 'vigente' && esUrlSegura(detalle.url_linkedin) && (
              <a
                className="btn secundario"
                href={detalle.url_linkedin}
                target="_blank"
                rel="noopener noreferrer"
              >
                Agregar a LinkedIn
              </a>
            )}
            <button
              type="button"
              className="btn secundario"
              onClick={() => void descargarPng(detalle)}
            >
              PNG (OB 3.0)
            </button>
            <button
              type="button"
              className="btn secundario"
              onClick={() => void descargarPdf(detalle)}
            >
              PDF
            </button>
          </div>

          {gestiona && detalle.estado !== 'revocada' && (
            <section className="bloque">
              <h3>Revocar credencial</h3>
              <p className="ayuda">
                No se borra: se marca como revocada y aparece en la lista pública{' '}
                <code>1EdTechRevocationList</code>.
              </p>
              <form onSubmit={(e) => void revocar(e)}>
                <Campo etiqueta="Motivo de revocación">
                  <input
                    required
                    value={motivoRev}
                    placeholder="Ej. Error en registro de evaluación"
                    onChange={(e) => setMotivoRev(e.target.value)}
                  />
                </Campo>
                {errRev && (
                  <p className="error" role="alert">
                    {errRev}
                  </p>
                )}
                <div className="acciones">
                  <button type="submit" className="btn secundario" disabled={enviando}>
                    Revocar insignia
                  </button>
                </div>
              </form>
            </section>
          )}
        </Panel>
      )}
    </>
  )
}
