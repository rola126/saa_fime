import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'

export interface ResultadoBusqueda {
  grupo: string
  titulo: string
  detalle: string
  ruta: string
}

/** Buscador universal en la barra superior (Ctrl+K o Cmd+K). */
export default function BuscadorGlobal() {
  const { perfil } = useAuth()
  const [texto, setTexto] = useState('')
  const [abierto, setAbierto] = useState(false)
  const [buscando, setBuscando] = useState(false)
  const [resultados, setResultados] = useState<ResultadoBusqueda[]>([])
  const cajaRef = useRef<HTMLDivElement>(null)
  const entradaRef = useRef<HTMLInputElement>(null)

  const puedeBuscar = Boolean(perfil && (perfil.es_admin || perfil.modulos.length > 0))

  useEffect(() => {
    if (!puedeBuscar) return
    function atajo(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        entradaRef.current?.focus()
        setAbierto(true)
      } else if (e.key === 'Escape') {
        setAbierto(false)
        entradaRef.current?.blur()
      }
    }
    function clicFuera(e: MouseEvent) {
      if (cajaRef.current && !cajaRef.current.contains(e.target as Node)) {
        setAbierto(false)
      }
    }
    window.addEventListener('keydown', atajo)
    document.addEventListener('mousedown', clicFuera)
    return () => {
      window.removeEventListener('keydown', atajo)
      document.removeEventListener('mousedown', clicFuera)
    }
  }, [puedeBuscar])

  useEffect(() => {
    const q = texto.trim()
    if (!puedeBuscar || q.length < 2) return
    let vigente = true
    const espera = window.setTimeout(() => {
      setBuscando(true)
      api
        .get<{ resultados: ResultadoBusqueda[] }>(`/buscar/?q=${encodeURIComponent(q)}`)
        .then((r) => {
          if (!vigente) return
          setResultados(r.resultados)
          setBuscando(false)
        })
        .catch(() => {
          if (!vigente) return
          setResultados([])
          setBuscando(false)
        })
    }, 250)
    return () => {
      vigente = false
      window.clearTimeout(espera)
    }
  }, [puedeBuscar, texto])

  if (!puedeBuscar) return null

  const grupos = new Map<string, ResultadoBusqueda[]>()
  for (const r of resultados) {
    const lista = grupos.get(r.grupo) ?? []
    lista.push(r)
    grupos.set(r.grupo, lista)
  }

  return (
    <div className="buscador-global" ref={cajaRef}>
      <input
        ref={entradaRef}
        type="search"
        aria-label="Buscar en todo el sistema"
        placeholder="Buscar… (Ctrl+K)"
        value={texto}
        onFocus={() => setAbierto(true)}
        onChange={(e) => {
          const valor = e.target.value
          setTexto(valor)
          setAbierto(true)
          if (valor.trim().length < 2) {
            setResultados([])
            setBuscando(false)
          }
        }}
      />
      {abierto && texto.trim().length >= 2 && (
        <div className="buscador-resultados" role="region" aria-label="Resultados de búsqueda">
          {buscando && <p className="ayuda">Buscando…</p>}
          {!buscando && resultados.length === 0 && (
            <p className="ayuda">Sin resultados para «{texto.trim()}».</p>
          )}
          {[...grupos.entries()].map(([grupo, items]) => (
            <div key={grupo} className="buscador-grupo">
              <strong>{grupo}</strong>
              <ul>
                {items.map((item) => (
                  <li key={`${item.grupo}-${item.ruta}-${item.titulo}`}>
                    <Link
                      to={item.ruta}
                      onClick={() => {
                        setAbierto(false)
                        setTexto('')
                        setResultados([])
                        setBuscando(false)
                      }}
                    >
                      <span>{item.titulo}</span>
                      {item.detalle && <small>{item.detalle}</small>}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
