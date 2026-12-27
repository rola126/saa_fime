import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { AFUERA, ENTRAR, GUIAS, PARA_EMPEZAR, PERSONAS } from '../manual'
import type { Guia } from '../manual'
import { areasDe } from '../modulos'

function Seccion({ id, titulo, a, guia }: { id: string; titulo: string; a?: string; guia: Guia }) {
  return (
    <section id={id} className="guia">
      <h3>{a ? <Link to={a}>{titulo}</Link> : titulo}</h3>
      <p>{guia.para}</p>
      <ol>
        {guia.pasos.map((paso) => (
          <li key={paso}>{paso}</li>
        ))}
      </ol>
      {guia.saber?.map((dato) => (
        <p key={dato} className="ayuda">
          {dato}
        </p>
      ))}
    </section>
  )
}

/** Qué hace cada sección y cómo se usa; a cada quien, solo las suyas. */
export default function Manual() {
  const { perfil } = useAuth()
  const { hash, key } = useLocation()
  const areas = perfil ? areasDe(perfil) : []
  const modulos = areas.map((area) => ({
    ...area,
    enlaces: area.enlaces.filter((e) => e.a in GUIAS),
  }))

  // «Manual» abre en la guía de la pantalla en que se estaba.
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash, key])

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Manual del sistema</h1>
        <button className="btn secundario" onClick={() => window.print()}>
          Imprimir o guardar en PDF
        </button>
      </div>
      <p className="ayuda">
        Qué hace cada sección y cómo se usa. Solo salen las que tú puedes abrir. Desde cualquier
        pantalla, «Manual» te trae a la suya.
      </p>
      <nav className="indice" aria-label="Secciones del manual">
        <Link to="#entrar">Entrar al sistema</Link>
        {modulos.flatMap((area) =>
          area.enlaces.map((e) => (
            <Link key={e.a} to={`#${e.a}`}>
              {e.texto}
            </Link>
          )),
        )}
        <Link to="#afuera">Páginas para alumnos y externos</Link>
      </nav>

      {perfil?.es_admin && (
        <>
          <h2>Para dejar listo un ciclo</h2>
          <ol>
            {PARA_EMPEZAR.map((p) => (
              <li key={p.a}>
                {p.que} <Link to={p.a}>{p.donde}</Link>
              </li>
            ))}
          </ol>
          <h2>Quién hace qué</h2>
          <table className="tabla-responsiva">
            <thead>
              <tr>
                <th>Quién</th>
                <th>Qué hace</th>
                <th>Qué permisos darle</th>
              </tr>
            </thead>
            <tbody>
              {PERSONAS.map((p) => (
                <tr key={p.quien}>
                  <td data-label="Quién">{p.quien}</td>
                  <td data-label="Qué hace">{p.hace}</td>
                  <td data-label="Permisos">{p.permisos}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <h2>Para todos</h2>
      <Seccion id="entrar" titulo="Entrar al sistema" guia={ENTRAR} />
      {modulos.map((area) => (
        <div key={area.clave}>
          {area.clave !== 'inicio' && <h2>{area.nombre}</h2>}
          {area.enlaces.map((e) => (
            <Seccion key={e.a} id={e.a} titulo={e.texto} a={e.a} guia={GUIAS[e.a]} />
          ))}
        </div>
      ))}
      <h2 id="afuera">Páginas para alumnos y externos</h2>
      {AFUERA.map((s) => (
        <Seccion key={s.a} id={s.a} titulo={s.titulo} guia={s} />
      ))}
    </>
  )
}
