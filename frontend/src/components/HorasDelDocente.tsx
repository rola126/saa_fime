import { useState } from 'react'
import { erroresDeFormulario } from '../api/errores'
import type { Docencia, DocenciaConOpciones, MateriaQueDa } from '../api/types'
import { DIAS } from '../utils/semana'
import { Campo, Casilla } from './administracion/Formulario'

/** De cuántas horas seguidas quiere una materia. */
const DE_A = { 1: 'De 1 hora cada vez', 2: 'De 2 seguidas', 3: 'De 3 seguidas', 4: 'De 4 seguidas' }

type Marca = 'no_puede' | 'prefiere'

interface Props {
  docencia: Omit<Docencia, 'id'>
  /** Las materias que se le pueden poner; sin ellas es el propio docente y no las cambia. */
  opciones?: DocenciaConOpciones['opciones']
  onGuardar: (cuerpo: object) => Promise<void>
}

/** Qué da un docente, cómo quiere cada materia y a qué horas puede. */
export default function HorasDelDocente({ docencia, opciones, onGuardar }: Props) {
  const [materias, setMaterias] = useState(docencia.materias)
  const [maximas, setMaximas] = useState(String(docencia.horas_maximas ?? ''))
  const [horas, setHoras] = useState({ no_puede: docencia.no_puede, prefiere: docencia.prefiere })
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState(false)
  const cambiar = (materia: number, cambio: Partial<MateriaQueDa>) =>
    setMaterias(materias.map((m) => (m.materia === materia ? { ...m, ...cambio } : m)))
  const porAgregar = opciones?.filter((o) => !materias.some((m) => o.ids.includes(m.materia)))

  async function guardar() {
    setGuardando(true)
    setError('')
    try {
      await onGuardar({
        ...horas,
        ...(opciones && { horas_maximas: maximas ? Number(maximas) : null }),
        materias: materias.map(({ materia, prefiere, de_a }) => ({ materia, prefiere, de_a })),
      })
    } catch (e) {
      const { general, campos } = erroresDeFormulario(e)
      setError(general || Object.values(campos)[0] || '')
    } finally {
      setGuardando(false)
    }
  }

  return (
    <form
      className="edicion"
      onSubmit={(e) => {
        e.preventDefault()
        void guardar()
      }}
    >
      <h2>Materias que {opciones ? 'puede dar' : 'das'}</h2>
      {materias.length === 0 && <p className="ayuda">Todavía no hay ninguna anotada.</p>}
      <div className="reparto">
        {materias.map((m) => (
          <fieldset key={m.materia}>
            <legend>{m.nombre}</legend>
            <p className="ayuda">{m.de}</p>
            <Campo etiqueta={opciones ? 'Cómo la quiere' : 'Cómo la quieres'}>
              <select
                value={m.de_a ?? ''}
                onChange={(e) =>
                  cambiar(m.materia, { de_a: e.target.value ? Number(e.target.value) : null })
                }
              >
                <option value="">Como mejor acomode</option>
                {Object.entries(DE_A).map(([de, texto]) => (
                  <option key={de} value={de}>
                    {texto}
                  </option>
                ))}
              </select>
            </Campo>
            <Casilla
              etiqueta={opciones ? 'Es de las que prefiere' : 'Es de las que prefiero'}
              marcada={m.prefiere}
              onCambio={(prefiere) => cambiar(m.materia, { prefiere })}
            />
            {opciones && (
              <button
                type="button"
                className="como-enlace"
                onClick={() => setMaterias(materias.filter((x) => x !== m))}
              >
                Quitar {m.nombre}
              </button>
            )}
          </fieldset>
        ))}
      </div>
      {porAgregar && (
        <div className="reparto">
          <Campo
            etiqueta="Agregar una materia"
            ayuda="Las equivalentes de otros planes van juntas."
          >
            <select
              value=""
              onChange={(e) => {
                const o = porAgregar.find((x) => String(x.materia) === e.target.value)
                if (o) setMaterias([...materias, { ...o, prefiere: false, de_a: null }])
              }}
            >
              <option value="">Elige una</option>
              {porAgregar.map((o) => (
                <option key={o.materia} value={o.materia}>
                  {o.nombre} ({o.de})
                </option>
              ))}
            </select>
          </Campo>
          <Campo
            etiqueta="Lo más que puede dar a la semana (opcional)"
            ayuda="En horas de clase. Vacío, sin límite."
          >
            <input
              type="number"
              min={1}
              max={60}
              value={maximas}
              onChange={(e) => setMaximas(e.target.value)}
            />
          </Campo>
        </div>
      )}
      <Semana
        tramos={docencia.tramos}
        horas={horas}
        propias={!opciones}
        onCambio={(nuevas) => setHoras(nuevas)}
      />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="acciones">
        <button className="btn" type="submit" disabled={guardando}>
          {guardando ? 'Guardando…' : 'Guardar'}
        </button>
      </div>
    </form>
  )
}

interface SemanaProps {
  tramos: string[]
  horas: Record<Marca, number[]>
  propias: boolean
  onCambio: (horas: Record<Marca, number[]>) => void
}

/** Se elige qué marcar y se tocan las horas; el día o la hora marcan todo lo suyo. */
function Semana({ tramos, horas, propias, onCambio }: SemanaProps) {
  const [marca, setMarca] = useState<Marca>('no_puede')
  const nombre = {
    no_puede: propias ? 'No puedo' : 'No puede',
    prefiere: propias ? 'Prefiero' : 'Prefiere',
  }

  /** Si ya estaban todas así, se quitan. */
  function marcar(cuales: number[]) {
    const quitar = cuales.every((h) => horas[marca].includes(h))
    const otras = (de: Marca) => horas[de].filter((h) => !cuales.includes(h))
    onCambio({
      no_puede: otras('no_puede'),
      prefiere: otras('prefiere'),
      ...(!quitar && { [marca]: [...otras(marca), ...cuales] }),
    })
  }

  const dias = DIAS.map((_, i) => i + 1)
  const numeros = tramos.map((_, i) => i + 1)
  return (
    <>
      <h2>A qué horas {propias ? 'puedes' : 'puede'}</h2>
      <p className="ayuda">
        Elige qué vas a marcar y toca las horas. Toca el día para marcarlo completo, o la hora para
        marcarla toda la semana. Si la vuelves a tocar, se quita. Lo que quede en blanco es que sí{' '}
        {propias ? 'puedes' : 'puede'}.
      </p>
      <fieldset>
        <legend>Qué vas a marcar</legend>
        <div className="reparto">
          <Opcion
            titulo={nombre.no_puede}
            texto={`Ahí no se ${propias ? 'te' : 'le'} pone ninguna clase.`}
            elegida={marca === 'no_puede'}
            onElegir={() => setMarca('no_puede')}
          />
          <Opcion
            titulo={nombre.prefiere}
            texto="Se busca que sea ahí, sin que sea seguro."
            elegida={marca === 'prefiere'}
            onElegir={() => setMarca('prefiere')}
          />
        </div>
      </fieldset>
      <div className="semana compacta" role="region" aria-label="Horas de la semana" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">Hora</th>
              {dias.map((d) => (
                <th key={d} scope="col">
                  <button type="button" onClick={() => marcar(numeros.map((n) => d * 100 + n))}>
                    {DIAS[d - 1]}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {numeros.map((n) => (
              <tr key={n}>
                <th scope="row">
                  <button type="button" onClick={() => marcar(dias.map((d) => d * 100 + n))}>
                    {tramos[n - 1]}
                  </button>
                </th>
                {dias.map((d) => {
                  const hora = d * 100 + n
                  const esta = (['no_puede', 'prefiere'] as const).find((m) =>
                    horas[m].includes(hora),
                  )
                  return (
                    <td key={d} className={esta ?? ''}>
                      <button
                        type="button"
                        aria-label={`${DIAS[d - 1]} de ${tramos[n - 1]}: ${esta ? nombre[esta] : 'libre'}`}
                        onClick={() => marcar([hora])}
                      >
                        {esta && nombre[esta]}
                      </button>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

interface OpcionProps {
  titulo: string
  texto: string
  elegida: boolean
  onElegir: () => void
}

function Opcion({ titulo, texto, elegida, onElegir }: OpcionProps) {
  return (
    <label className="opcion">
      <input type="radio" name="marca" checked={elegida} onChange={onElegir} />
      <span>
        {titulo}
        <br />
        <small>{texto}</small>
      </span>
    </label>
  )
}
