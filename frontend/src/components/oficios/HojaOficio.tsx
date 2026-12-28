import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { ConfigHojaOficio, EstadoOficio, OficioFirmante } from '../../api/types'
import logoFime from '../../assets/logo-fime.png'
import logoUadec from '../../assets/logo-uadec.png'
import { fechaLargaOficio, parseBloquesOficio } from '../../utils/formatoOficio'
import type { RunOficio } from '../../utils/formatoOficio'

export interface DatosHojaOficio {
  folio: string | null
  fecha: string
  lugar: string
  destinatario: string
  cargo_destinatario: string
  dependencia: string
  asunto: string
  cuerpo: string
  con_copia: string
  incluir_lema: boolean
  con_validacion: boolean
  codigo_visible?: string
  estado?: EstadoOficio
  motivo_cancelacion?: string
  firmantes: OficioFirmante[]
}

interface Props {
  datos: DatosHojaOficio
  config?: ConfigHojaOficio
  puestosConFirma?: Set<number>
}

function Runs({ runs }: { runs: RunOficio[] }) {
  return (
    <>
      {runs.map((r, idx) => {
        let nodo: React.ReactNode = r.texto
        if (r.subrayado) nodo = <u>{nodo}</u>
        if (r.cursiva) nodo = <em>{nodo}</em>
        if (r.negrita) nodo = <strong>{nodo}</strong>
        return <span key={idx}>{nodo}</span>
      })}
    </>
  )
}

function CeldaFirmante({ firmante, firmaUrl }: { firmante: OficioFirmante; firmaUrl?: string }) {
  return (
    <div className="hoja-oficio-firmante">
      {firmante.encabezado ? (
        <div className="hoja-oficio-firma-enc">{firmante.encabezado.toUpperCase()}</div>
      ) : (
        <div className="hoja-oficio-firma-enc">&nbsp;</div>
      )}
      <div className="hoja-oficio-firma-espacio">
        {firmaUrl && (
          <img
            src={firmaUrl}
            alt={`Firma digital de ${firmante.nombre || firmante.cargo}`}
            className="hoja-oficio-firma-img"
          />
        )}
      </div>
      <div className="hoja-oficio-firma-linea" />
      {firmante.nombre && <strong>{firmante.nombre}</strong>}
      {firmante.cargo && <span>{firmante.cargo}</span>}
    </div>
  )
}

/**
 * Vista previa fiel de la hoja oficial membretada FIME/UAdeC.
 * Renderizada en React puro sin dangerouslySetInnerHTML.
 */
export default function HojaOficio({ datos, config, puestosConFirma }: Props) {
  const [firmasUrls, setFirmasUrls] = useState<Record<number, string>>({})

  const idsFirma = Array.from(
    new Set(
      datos.firmantes
        .filter(
          (f) =>
            f.usar_firma_digital &&
            f.puesto !== null &&
            (!puestosConFirma || puestosConFirma.has(f.puesto)),
        )
        .map((f) => f.puesto as number),
    ),
  )
    .sort((a, b) => a - b)
    .join(',')

  useEffect(() => {
    if (!idsFirma) {
      setFirmasUrls({})
      return
    }
    let activo = true
    const creadas: string[] = []
    const ids = idsFirma.split(',').map(Number)
    Promise.all(
      ids.map(async (id) => {
        try {
          const blob = await api.blob(`/oficios/firmas/${id}/`)
          const url = URL.createObjectURL(blob)
          creadas.push(url)
          return [id, url] as const
        } catch {
          return null
        }
      }),
    ).then((pares) => {
      if (!activo) {
        creadas.forEach((u) => URL.revokeObjectURL(u))
        return
      }
      const mapa: Record<number, string> = {}
      for (const par of pares) {
        if (par) mapa[par[0]] = par[1]
      }
      setFirmasUrls(mapa)
    })
    return () => {
      activo = false
      creadas.forEach((u) => URL.revokeObjectURL(u))
    }
  }, [idsFirma])

  const lugar = datos.lugar.trim() || config?.ciudad || 'Monclova, Coahuila'
  const lema = config?.lema ?? 'En el bien fincamos el saber'
  const pieLineas = (
    config?.pie_direccion ||
    'Barranquilla S/N, Col. Guadalupe, C.P. 25750 Monclova, Coah. México.|Tel. 866 635 3847, www.uadec.mx/fime-un/'
  )
    .split('|')
    .map((l) => l.trim())
    .filter(Boolean)

  const bloques = parseBloquesOficio(datos.cuerpo || '')
  const esBorrador = !datos.folio || datos.estado === 'borrador'
  const esCancelado = datos.estado === 'cancelado'
  const lineasCopia = datos.con_copia
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)

  return (
    <article className="hoja-oficio" aria-label="Vista previa de la hoja oficial">
      {(esBorrador || esCancelado) && (
        <div
          className={esCancelado ? 'hoja-oficio-marca cancelado' : 'hoja-oficio-marca'}
          aria-hidden="true"
        >
          {esCancelado ? 'CANCELADO' : 'BORRADOR'}
        </div>
      )}

      <header className="hoja-oficio-membrete">
        <img src={logoUadec} alt="UAdeC" className="hoja-oficio-logo-uadec" />
        <img src={logoFime} alt="FIME" className="hoja-oficio-logo-fime" />
      </header>
      <div className="hoja-oficio-franja-azul" />

      <div className="hoja-oficio-cuerpo">
        <div className="hoja-oficio-encabezado">
          <div className="hoja-oficio-fecha">
            {lugar}, a {fechaLargaOficio(datos.fecha)}.
          </div>
          <div className="hoja-oficio-folio">
            {datos.folio ? `Oficio No. ${datos.folio}` : 'BORRADOR — SIN FOLIO'}
          </div>
          <div className="hoja-oficio-asunto">
            <strong>Asunto:</strong> {datos.asunto || '(Sin asunto)'}
          </div>
        </div>
        <hr className="hoja-oficio-filete-oro" />

        {esCancelado && datos.motivo_cancelacion && (
          <p className="hoja-oficio-cancelado">CANCELADO — {datos.motivo_cancelacion}</p>
        )}

        <div className="hoja-oficio-destinatario">
          {datos.destinatario && <strong>{datos.destinatario}</strong>}
          {datos.cargo_destinatario && <div>{datos.cargo_destinatario}</div>}
          {datos.dependencia && <div>{datos.dependencia}</div>}
          <strong>PRESENTE.</strong>
        </div>

        <div className="hoja-oficio-texto">
          {bloques.length === 0 ? (
            <p className="ayuda">(Escribe el cuerpo del oficio para verlo aquí.)</p>
          ) : (
            bloques.map((b, i) => {
              if (b.tipo === 'salto') {
                return (
                  <div key={i} className="hoja-oficio-salto">
                    <span>— Salto de página —</span>
                  </div>
                )
              }
              if (b.tipo === 'regla') return <hr key={i} className="hoja-oficio-regla" />
              if (b.tipo === 'subtitulo') {
                return (
                  <h5 key={i} className="hoja-oficio-subtitulo">
                    <Runs runs={b.runs} />
                  </h5>
                )
              }
              if (b.tipo === 'lista') {
                const Tag = b.ordenada ? 'ol' : 'ul'
                return (
                  <Tag key={i} className="hoja-oficio-lista">
                    {b.items.map((item, idx) => (
                      <li key={idx}>
                        <Runs runs={item} />
                      </li>
                    ))}
                  </Tag>
                )
              }
              if (b.tipo === 'tabla') {
                return (
                  <table key={i} className="hoja-oficio-tabla">
                    <tbody>
                      {b.filas.map((fila, rIdx) => {
                        const esEnc = b.conEncabezado && rIdx === 0
                        return (
                          <tr key={rIdx} className={esEnc ? 'encabezado' : undefined}>
                            {fila.map((celda, cIdx) =>
                              esEnc ? (
                                <th key={cIdx}>
                                  <Runs runs={celda} />
                                </th>
                              ) : (
                                <td key={cIdx}>
                                  <Runs runs={celda} />
                                </td>
                              ),
                            )}
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                )
              }
              const claseP = [
                'hoja-oficio-parrafo',
                `al-${b.alineacion}`,
                b.sangria && (b.alineacion === 'justify' || b.alineacion === 'left')
                  ? 'con-sangria'
                  : '',
              ]
                .filter(Boolean)
                .join(' ')
              return (
                <p key={i} className={claseP}>
                  {b.lineas.map((ln, lIdx) => (
                    <span key={lIdx}>
                      {lIdx > 0 && <br />}
                      <Runs runs={ln} />
                    </span>
                  ))}
                </p>
              )
            })
          )}
        </div>

        <div className="hoja-oficio-cierre">
          <div className="hoja-oficio-atentamente">ATENTAMENTE</div>
          {datos.incluir_lema && lema && <div className="hoja-oficio-lema">«{lema}»</div>}
          {datos.firmantes.length === 0 ? (
            <div className="hoja-oficio-firmantes uno">
              <div className="hoja-oficio-firmante">
                <div className="hoja-oficio-firma-espacio" />
                <div className="hoja-oficio-firma-linea" />
              </div>
            </div>
          ) : (
            <div
              className={
                datos.firmantes.length === 1
                  ? 'hoja-oficio-firmantes uno'
                  : 'hoja-oficio-firmantes varios'
              }
            >
              {datos.firmantes.map((f, idx) => {
                const esUltimoImpar =
                  datos.firmantes.length > 1 &&
                  datos.firmantes.length % 2 === 1 &&
                  idx === datos.firmantes.length - 1
                const url =
                  f.usar_firma_digital && f.puesto !== null ? firmasUrls[f.puesto] : undefined
                return (
                  <div key={idx} className={esUltimoImpar ? 'firmante-centrado' : undefined}>
                    <CeldaFirmante firmante={f} firmaUrl={url} />
                  </div>
                )
              })}
            </div>
          )}
        </div>

        {lineasCopia.length > 0 && (
          <div className="hoja-oficio-ccp">
            <strong>c.c.p.</strong>{' '}
            {lineasCopia.map((ln, idx) => (
              <span key={idx}>
                {idx > 0 && <br />}
                {ln}
              </span>
            ))}
          </div>
        )}

        {datos.con_validacion && (
          <div className="hoja-oficio-qr">
            <div className="hoja-oficio-qr-cuadro" aria-hidden="true">
              QR
            </div>
            <div>
              <div className="hoja-oficio-qr-rot">VALIDACIÓN DOCUMENTAL</div>
              <div>
                Código: <code>{datos.codigo_visible || 'XXXX-XXXX-XXXX'}</code>
              </div>
              <small>Verificable públicamente en el portal de la Facultad.</small>
            </div>
          </div>
        )}
      </div>

      <footer className="hoja-oficio-pie">
        <div className="hoja-oficio-franja-azul" />
        <div className="hoja-oficio-franja-oro" />
        {pieLineas.map((ln, idx) => (
          <div key={idx}>{ln}</div>
        ))}
      </footer>
    </article>
  )
}
