import { useState } from 'react'
import { api } from '../api/client'
import { primerMensaje } from '../api/errores'
import type { Justificacion, MiAsistencia as Datos } from '../api/types'
import { useDatos } from '../api/useDatos'
import ClaseDelDia from '../components/ClaseDelDia'
import FormJustificacion from '../components/FormJustificacion'
import { useAvisar } from '../components/administracion/contextoAvisos'
import { enDias } from '../utils/asistencia'
import { comoCampo, soloDia } from '../utils/fecha'

const EN_QUE_VA: Record<Justificacion['estado'], string> = {
  pendiente: 'Por revisar',
  aceptada: 'Aceptada',
  rechazada: 'No aceptada',
}

/** Las clases del docente que entra, con qué se registró y lo que ha justificado. */
export default function MiAsistencia() {
  const avisar = useAvisar()
  const [periodo, setPeriodo] = useState('')
  const [justificando, setJustificando] = useState('')
  const { datos, error, recargar } = useDatos<Datos>(
    `/docentes/mio/asistencia/${periodo && `?periodo=${periodo}`}`,
    'No se pudo cargar tu asistencia.',
  )

  async function hacer(accion: Promise<unknown>, listo: string) {
    try {
      await accion
      avisar(listo)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  function enlazar() {
    if (
      datos?.celular &&
      !window.confirm('El celular que tenías enlazado dejará de servir. ¿Usar este?')
    )
      return
    void hacer(api.post('/docentes/mio/celular/', {}), 'Listo: ya te registras con este celular.')
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Mi asistencia</h1>
        {datos?.id && (
          <button className="btn" onClick={() => setJustificando(comoCampo())}>
            Justificar
          </button>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      {datos?.id === null && (
        <p className="vacio">
          Tu cuenta no es de un docente. La de cada docente es su número de expediente: el
          administrador las crea en Personas, Empleados.
        </p>
      )}
      {datos?.id && (
        <>
          <p>
            Regístrate en el checador al llegar. Una vez basta para las clases seguidas; si vuelves
            más tarde, hazlo otra vez.
          </p>
          {datos.con_celular && <h2>Tu celular</h2>}
          {!datos.con_celular ? null : datos.es_este ? (
            <p>
              Este es. Donde el checador sea una tableta, escanea con su cámara el código que
              muestra.
            </p>
          ) : (
            <>
              <p>
                {datos.celular
                  ? 'Ya tienes otro enlazado. Solo puede ser uno.'
                  : 'Donde el checador sea una tableta, te registras con tu celular. Abre ahí esta página y enlázalo: es una sola vez.'}
              </p>
              <button className="btn secundario" onClick={enlazar}>
                Usar este celular
              </button>
            </>
          )}
          {datos.periodo ? (
            <>
              <h2>Cómo vas</h2>
              {datos.periodos.length > 1 && (
                <div className="herramientas">
                  <label>
                    Semestre
                    <select value={datos.periodo} onChange={(e) => setPeriodo(e.target.value)}>
                      {datos.periodos.map((p) => (
                        <option key={p.clave} value={p.clave}>
                          {p.texto}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              )}
              <p role="status">
                {datos.cuenta.clases === 0
                  ? 'Todavía no hay clases que contar.'
                  : `De ${datos.cuenta.clases} clases: ${datos.cuenta.a_tiempo} a tiempo, ${datos.cuenta.tarde} tarde, ${datos.cuenta.sin_registro} sin registro y ${datos.cuenta.justificada} justificadas.`}
              </p>
              {datos.hoy.length > 0 && (
                <>
                  <h2>Hoy</h2>
                  <ul className="derivaciones">
                    {datos.hoy.map((c) => (
                      <ClaseDelDia key={c.inicio} c={c} titulo={c.materia} />
                    ))}
                  </ul>
                </>
              )}
              {datos.por_justificar.length > 0 && (
                <>
                  <h2>Sin registro o tarde</h2>
                  <ul className="derivaciones">
                    {datos.por_justificar.map((c) => (
                      <ClaseDelDia key={`${c.fecha} ${c.inicio}`} c={c} titulo={soloDia(c.fecha)}>
                        <span className="entero">
                          {c.por_revisar ? (
                            'Ya la justificaste; falta que la revisen.'
                          ) : (
                            <button
                              className="como-enlace"
                              aria-label={`Justificar ${c.materia} del ${soloDia(c.fecha)}`}
                              onClick={() => setJustificando(c.fecha)}
                            >
                              Justificar
                            </button>
                          )}
                        </span>
                      </ClaseDelDia>
                    ))}
                  </ul>
                </>
              )}
            </>
          ) : (
            <p className="ayuda">Todavía no se empieza a llevar la asistencia.</p>
          )}
          {datos.justificaciones.length > 0 && (
            <>
              <h2>Lo que has justificado</h2>
              <ul className="derivaciones">
                {datos.justificaciones.map((j) => (
                  <li key={j.id}>
                    <strong>{enDias(j.desde, j.hasta, soloDia)}</strong>
                    <span>{EN_QUE_VA[j.estado]}</span>
                    <span className="entero texto-libre">
                      {[j.motivo_texto, j.nota].filter(Boolean).join('. ')}
                    </span>
                    {j.respuesta && <span className="entero texto-libre">{j.respuesta}</span>}
                    {j.estado === 'pendiente' && (
                      <span className="entero">
                        <button
                          className="como-enlace"
                          aria-label={`Retirar la del ${soloDia(j.desde)}`}
                          onClick={() =>
                            void hacer(
                              api.delete(`/docentes/mio/justificaciones/${j.id}/`),
                              'Se retiró.',
                            )
                          }
                        >
                          Retirar
                        </button>
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
      {justificando && (
        <FormJustificacion
          fecha={justificando}
          onGuardada={() => {
            setJustificando('')
            avisar('Se mandó. Aquí ves si la aceptan.')
            recargar()
          }}
          onCancelar={() => setJustificando('')}
        />
      )}
    </>
  )
}
