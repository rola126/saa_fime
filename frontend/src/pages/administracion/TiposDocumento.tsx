import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type { FormatoHoja, TipoGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Interruptor from '../../components/administracion/Interruptor'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

type Regla = 'activo' | 'lleva_pago' | 'acepta_planes_inactivos'

const REGLAS: { campo: Regla; texto: string; ayuda: string }[] = [
  {
    campo: 'activo',
    texto: 'Disponible para emitir',
    ayuda: 'Apagado, deja de aparecer al emitir; los ya emitidos no cambian.',
  },
  {
    campo: 'lleva_pago',
    texto: 'Lleva control de pago',
    ayuda: 'Apagado, se emite «Sin costo» y no se pide el pago.',
  },
  {
    campo: 'acepta_planes_inactivos',
    texto: 'Acepta egresados',
    ayuda: 'Permite alumnos de carreras o planes inactivos.',
  },
]

export default function TiposDocumento() {
  const avisar = useAvisar()
  const { datos, error, recargar, modificar } = useDatos<TipoGestion[]>(
    '/gestion/tipos/',
    'No se pudo cargar la lista de documentos.',
    60_000,
  )
  const [editando, setEditando] = useState<TipoGestion | null>(null)

  async function cambiar(t: TipoGestion, campo: Regla, valor: boolean, mensaje: string) {
    const poner = (nuevo: TipoGestion) =>
      modificar((lista) => lista.map((x) => (x.id === t.id ? nuevo : x)))
    poner({ ...t, [campo]: valor })
    try {
      poner(await api.patch<TipoGestion>(`/gestion/tipos/${t.id}/`, { [campo]: valor }))
      avisar(mensaje)
    } catch (e) {
      poner(t)
      avisar(primerMensaje(e), 'error')
    }
  }

  function guardado(texto: string) {
    setEditando(null)
    avisar(texto)
    recargar()
  }

  return (
    <>
      <div className="encabezado-seccion">
        <h2>Tipos de documento</h2>
      </div>
      <p className="ayuda">
        Los interruptores se guardan al instante. El texto de la hoja y los campos que se capturan
        se editan en el <a href="/admin/constancias/tipodocumento/">Panel avanzado</a>.
      </p>
      {error && <p className="error">{error}</p>}
      <div className="tarjetas">
        {datos?.map((t) => (
          <article key={t.id} className={t.activo ? 'tarjeta-tipo' : 'tarjeta-tipo apagada'}>
            <header>
              <h3>
                <span className="clave">{t.clave}</span> {t.nombre}
              </h3>
              <button
                className="btn pequeno secundario"
                aria-label={`Configurar ${t.nombre}`}
                onClick={() => setEditando(t)}
              >
                Configurar
              </button>
            </header>
            <p className="ayuda">
              Folio: {t.folio_prefijo || 'general'} · Firma: {t.firmante_cargo || 'Director'} ·{' '}
              {t.documentos} {t.documentos === 1 ? 'emitido' : 'emitidos'}
            </p>
            <ul className="reglas">
              {REGLAS.map((r) => (
                <li key={r.campo}>
                  <Interruptor
                    activo={t[r.campo]}
                    etiqueta={`${r.texto}: ${t.nombre}`}
                    onCambio={(v) =>
                      void cambiar(
                        t,
                        r.campo,
                        v,
                        `«${t.nombre}»: ${r.texto.toLowerCase()} ${v ? 'activado' : 'desactivado'}.`,
                      )
                    }
                  />
                  <span>
                    {r.texto}
                    <span className="ayuda">{r.ayuda}</span>
                  </span>
                </li>
              ))}
            </ul>
          </article>
        ))}
      </div>
      {editando && (
        <FormTipo
          key={editando.id}
          tipo={editando}
          onGuardado={guardado}
          onCancelar={() => setEditando(null)}
        />
      )}
    </>
  )
}

interface FormTipoProps {
  tipo: TipoGestion
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormTipo({ tipo, onGuardado, onCancelar }: FormTipoProps) {
  const [formato, setFormato] = useState<FormatoHoja>(tipo.formato)
  const [prefijo, setPrefijo] = useState(tipo.folio_prefijo)
  const [cargo, setCargo] = useState(tipo.firmante_cargo)
  const [firmante, setFirmante] = useState(tipo.firmante_nombre)
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.patch(`/gestion/tipos/${tipo.id}/`, {
        formato,
        folio_prefijo: prefijo.trim(),
        firmante_cargo: cargo.trim(),
        firmante_nombre: firmante.trim(),
      })
      onGuardado(`Se guardó «${tipo.nombre}».`)
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  const campo = errores.campos
  return (
    <MarcoDeFormulario
      titulo={`Editar ${tipo.nombre}`}
      onSubmit={() => void guardar()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Formato de la hoja" error={campo.formato}>
        <select value={formato} onChange={(e) => setFormato(e.target.value as FormatoHoja)}>
          <option value="oficial">Oficial: texto formal, con la validación al pie</option>
          <option value="sencillo">Sencillo: texto corto y letra grande</option>
        </select>
      </Campo>
      <Campo
        etiqueta="Prefijo del folio"
        error={campo.folio_prefijo}
        ayuda="Clave del área que expide, p. ej. CE → CE-2026-00001, con su propio consecutivo. Vacío = el general."
      >
        <input value={prefijo} maxLength={15} onChange={(e) => setPrefijo(e.target.value)} />
      </Campo>
      <Campo
        etiqueta="Cargo del firmante"
        error={campo.firmante_cargo}
        ayuda="Vacío = firma el Director de la Facultad."
      >
        <input value={cargo} onChange={(e) => setCargo(e.target.value)} />
      </Campo>
      <Campo
        etiqueta="Nombre del firmante"
        error={campo.firmante_nombre}
        ayuda="Solo con un cargo propio."
      >
        <input value={firmante} maxLength={120} onChange={(e) => setFirmante(e.target.value)} />
      </Campo>
    </MarcoDeFormulario>
  )
}
