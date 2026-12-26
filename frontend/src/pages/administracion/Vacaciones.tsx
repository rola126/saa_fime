import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { PeriodoVacacional } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { periodoEscolar } from '../../utils/periodo'

const hoyIso = () => new Date().toLocaleDateString('sv-SE') // AAAA-MM-DD en hora local

export default function Vacaciones() {
  const avisar = useAvisar()
  const { datos, error, recargar } = useDatos<PeriodoVacacional[]>(
    '/gestion/vacaciones/',
    'No se pudieron cargar los periodos vacacionales.',
    60_000,
  )
  const [inicio, setInicio] = useState('')
  const [fin, setFin] = useState('')
  const [errorAlta, setErrorAlta] = useState('')

  const hoy = hoyIso()

  async function agregar(e: FormEvent) {
    e.preventDefault()
    setErrorAlta('')
    try {
      await api.post('/gestion/vacaciones/', { inicio, fin })
      setInicio('')
      setFin('')
      avisar('Periodo agregado. Valídalo para que salga en los documentos.')
      recargar()
    } catch (err) {
      const { general, campos } = erroresDeFormulario(err)
      setErrorAlta(campos.fin ?? campos.inicio ?? general)
    }
  }

  async function hacer(accion: () => Promise<unknown>, mensaje: string) {
    try {
      await accion()
      avisar(mensaje)
      recargar()
    } catch (e) {
      avisar(primerMensaje(e), 'error')
    }
  }

  function validar(p: PeriodoVacacional, validado: boolean) {
    void hacer(
      () => api.patch(`/gestion/vacaciones/${p.id}/`, { validado }),
      validado ? 'Periodo validado.' : 'El periodo ya no saldrá en documentos nuevos.',
    )
  }

  function borrar(p: PeriodoVacacional) {
    if (!window.confirm(`¿Borrar el periodo ${p.texto}? Los documentos ya emitidos no cambian.`))
      return
    void hacer(() => api.delete(`/gestion/vacaciones/${p.id}/`), 'Periodo borrado.')
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Periodos vacacionales</h1>
      </div>
      <p className="ayuda">
        En los documentos salen todos los periodos <strong>validados</strong> del semestre de la
        fecha de expedición: enero – junio o agosto – diciembre, según el día en que empiezan. Sin
        ninguno, salen sin el párrafo de vacaciones.
      </p>

      <form className="herramientas" onSubmit={agregar} aria-label="Agregar periodo">
        <label>
          Primer día
          <input type="date" required value={inicio} onChange={(e) => setInicio(e.target.value)} />
        </label>
        <label>
          Último día
          <input
            type="date"
            required
            min={inicio}
            value={fin}
            onChange={(e) => setFin(e.target.value)}
          />
        </label>
        <button className="btn">Agregar periodo</button>
      </form>
      {errorAlta && (
        <p className="error" role="alert">
          {errorAlta}
        </p>
      )}
      {error && <p className="error">{error}</p>}

      <ul className="filas compactas">
        {datos?.map((p) => (
          <li key={p.id} className={p.fin < hoy ? 'fila apagada' : 'fila'}>
            <div className="fila-datos">
              <strong>{p.texto}</strong>
              <div className="ayuda">
                {p.validado ? 'Validado' : 'Por validar'} · {periodoEscolar(p.inicio)}
                {p.fin < hoy && ' · ya terminó'}
                {p.validado &&
                  periodoEscolar(p.inicio) === periodoEscolar(hoy) &&
                  ' · sale en los documentos de hoy'}
              </div>
            </div>
            <span className="acciones">
              <button
                className={p.validado ? 'btn pequeno secundario' : 'btn pequeno'}
                onClick={() => validar(p, !p.validado)}
              >
                {p.validado ? 'Quitar validación' : 'Validar'}
              </button>
              <button className="btn pequeno secundario" onClick={() => borrar(p)}>
                Borrar
              </button>
            </span>
          </li>
        ))}
      </ul>
      {datos?.length === 0 && <p>Todavía no hay periodos registrados.</p>}
    </>
  )
}
