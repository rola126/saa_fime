import { useState } from 'react'
import { api } from '../../api/client'
import { erroresDeFormulario, primerMensaje } from '../../api/errores'
import type { ErroresDeFormulario } from '../../api/errores'
import type { FormatoHoja, Puesto, TipoGestion } from '../../api/types'
import { useDatos } from '../../api/useDatos'
import { useAvisar } from '../../components/administracion/contextoAvisos'
import { Campo, MarcoDeFormulario } from '../../components/administracion/Formulario'
import Interruptor from '../../components/administracion/Interruptor'
import EditorDocumento from './EditorDocumento'

const SIN_ERRORES: ErroresDeFormulario = { general: '', campos: {} }

type Regla =
  | 'activo'
  | 'en_linea'
  | 'lleva_pago'
  | 'lleva_validacion'
  | 'acepta_planes_inactivos'
  | 'para_bajas'
  | 'sin_adeudos'

const REGLAS: { campo: Regla; texto: string; ayuda: string }[] = [
  {
    campo: 'activo',
    texto: 'Disponible para emitir',
    ayuda: 'Apagado, deja de aparecer al emitir; los ya emitidos no cambian.',
  },
  {
    campo: 'en_linea',
    texto: 'Se pide en línea',
    ayuda:
      'Los alumnos lo ven y lo piden en su página, si está encendido «Solicitudes en línea». Con «Acepta egresados» o «Para quien causó baja», solo lo ven ellos. Un externo nunca.',
  },
  {
    campo: 'lleva_pago',
    texto: 'Lleva control de pago',
    ayuda: 'Apagado, se emite «Sin costo» y no se pide el pago.',
  },
  {
    campo: 'lleva_validacion',
    texto: 'Lleva validación (QR y código)',
    ayuda: 'Apagado, la hoja sale sin ese recuadro y se firma a mano.',
  },
  {
    campo: 'acepta_planes_inactivos',
    texto: 'Acepta egresados',
    ayuda:
      'Solo para egresados (alumnos de planes inactivos o que no están en el padrón); un alumno activo no lo recibe hasta que sea egresado.',
  },
  {
    campo: 'para_bajas',
    texto: 'Para quien causó baja',
    ayuda: 'Solo para quien no terminó, como la de estudios parciales.',
  },
  {
    campo: 'sin_adeudos',
    texto: 'Solo si no debe nada',
    ayuda:
      'Como la de no adeudo: no se hace si debe algo o si falta revisar lo que debía de antes. Necesita «Pagos» encendido.',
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
  const [editorId, setEditorId] = useState<number | null>(null)
  const [creando, setCreando] = useState(false)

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

  /** Deja en la lista lo que devolvió el servidor, sin esperar otra consulta. */
  function reemplazar(nuevo: TipoGestion) {
    modificar((lista) => lista.map((x) => (x.id === nuevo.id ? nuevo : x)))
  }

  function creado(nuevo: TipoGestion) {
    setCreando(false)
    modificar((lista) => [...lista, nuevo])
    avisar(`Se creó «${nuevo.nombre}». Está apagado hasta que lo actives.`)
    recargar()
    setEditorId(nuevo.id)
  }

  const enEditor = datos?.find((t) => t.id === editorId) ?? null

  return (
    <>
      <div className="encabezado-seccion">
        <h1>Tipos de documento</h1>
        <button className="btn" onClick={() => setCreando(true)}>
          Nuevo documento
        </button>
      </div>
      <p className="ayuda">
        Los interruptores se guardan al instante. «Texto y campos» edita lo que dice la hoja y los
        datos que se piden al emitir, con vista previa; los cambios valen para los documentos que se
        emitan después (los ya emitidos no cambian).
      </p>
      {error && <p className="error">{error}</p>}
      <div className="tarjetas">
        {datos?.map((t) => (
          <article key={t.id} className={t.activo ? 'tarjeta-tipo' : 'tarjeta-tipo apagada'}>
            <header>
              <h3>
                <span className="clave">{t.clave}</span> {t.nombre}
                {!t.activo && <span className="etiqueta cancelado">Apagado</span>}
              </h3>
            </header>
            <p className="ayuda">
              Folio: {t.folio_prefijo || 'sin folio'} · Firma:{' '}
              {t.firmante.nombre || t.firmante.cargo} · {t.campos.length}{' '}
              {t.campos.length === 1 ? 'campo' : 'campos'} · {t.documentos}{' '}
              {t.documentos === 1 ? 'emitido' : 'emitidos'}
            </p>
            <div className="acciones-tarjeta">
              <button
                className="btn pequeno"
                aria-label={`Editar el texto y los campos de ${t.nombre}`}
                onClick={() => setEditorId(t.id)}
              >
                Texto y campos
              </button>
              <button
                className="btn pequeno secundario"
                aria-label={`Configurar ${t.nombre}`}
                onClick={() => setEditando(t)}
              >
                Configurar
              </button>
            </div>
            <ul className="reglas">
              {REGLAS.filter(
                (r) =>
                  !t.para_empleados ||
                  ['activo', 'lleva_pago', 'lleva_validacion'].includes(r.campo),
              ).map((r) => (
                <li key={r.campo}>
                  <Interruptor
                    activo={t[r.campo] !== false}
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
      {enEditor && (
        <EditorDocumento tipo={enEditor} onTipo={reemplazar} onCerrar={() => setEditorId(null)} />
      )}
      {editando && (
        <FormTipo
          key={editando.id}
          tipo={editando}
          onGuardado={guardado}
          onCancelar={() => setEditando(null)}
        />
      )}
      {creando && (
        <FormTipoNuevo tipos={datos ?? []} onCreado={creado} onCancelar={() => setCreando(false)} />
      )}
    </>
  )
}

interface FormTipoNuevoProps {
  tipos: TipoGestion[]
  onCreado: (tipo: TipoGestion) => void
  onCancelar: () => void
}

/** Alta de un documento nuevo: en blanco o partiendo de otro (copia su texto y campos). */
function FormTipoNuevo({ tipos, onCreado, onCancelar }: FormTipoNuevoProps) {
  const [nombre, setNombre] = useState('')
  const [copiarDe, setCopiarDe] = useState('')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function crear() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      onCreado(
        await api.post<TipoGestion>('/gestion/tipos/', {
          nombre: nombre.trim(),
          copiar_de: copiarDe ? Number(copiarDe) : null,
        }),
      )
    } catch (e) {
      setErrores(erroresDeFormulario(e))
      setGuardando(false)
    }
  }

  return (
    <MarcoDeFormulario
      titulo="Nuevo documento"
      onSubmit={() => void crear()}
      onCancelar={onCancelar}
      guardando={guardando}
      general={errores.general}
    >
      <Campo etiqueta="Nombre del documento" error={errores.campos.nombre}>
        <input
          value={nombre}
          maxLength={120}
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <Campo
        etiqueta="Empezar desde"
        error={errores.campos.copiar_de}
        ayuda="Copiar uno existente ahorra trabajo: se llevan su texto, sus campos y sus reglas."
      >
        <select value={copiarDe} onChange={(e) => setCopiarDe(e.target.value)}>
          <option value="">Un texto en blanco</option>
          {tipos.map((t) => (
            <option key={t.id} value={t.id}>
              Copia de «{t.nombre}»
            </option>
          ))}
        </select>
      </Campo>
      <p className="ayuda">
        El documento nuevo queda <strong>apagado</strong>: las secretarias no lo ven hasta que
        termines de editarlo y enciendas «Disponible para emitir».
      </p>
    </MarcoDeFormulario>
  )
}

interface FormTipoProps {
  tipo: TipoGestion
  onGuardado: (aviso: string) => void
  onCancelar: () => void
}

function FormTipo({ tipo, onGuardado, onCancelar }: FormTipoProps) {
  const [nombre, setNombre] = useState(tipo.nombre)
  const [formato, setFormato] = useState<FormatoHoja>(tipo.formato)
  const [prefijo, setPrefijo] = useState(tipo.folio_prefijo)
  const [puesto, setPuesto] = useState(tipo.puesto_firmante)
  const puestos = useDatos<Puesto[]>('/gestion/puestos/', 'No se pudieron cargar los puestos.')
  const [errores, setErrores] = useState(SIN_ERRORES)
  const [guardando, setGuardando] = useState(false)

  async function guardar() {
    setGuardando(true)
    setErrores(SIN_ERRORES)
    try {
      await api.patch(`/gestion/tipos/${tipo.id}/`, {
        // Los documentos de fábrica conservan su nombre: el arranque los busca por él.
        ...(tipo.de_fabrica || nombre.trim() === tipo.nombre ? {} : { nombre: nombre.trim() }),
        formato,
        folio_prefijo: prefijo.trim(),
        puesto_firmante: puesto,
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
      <Campo
        etiqueta="Nombre del documento"
        error={campo.nombre}
        ayuda={
          tipo.de_fabrica
            ? 'Este documento viene con el sistema y conserva su nombre.'
            : 'Es el que ven las secretarias y el que aparece en la hoja.'
        }
      >
        <input
          value={nombre}
          maxLength={120}
          disabled={tipo.de_fabrica}
          onChange={(e) => setNombre(e.target.value)}
          required
        />
      </Campo>
      <Campo etiqueta="Formato de la hoja" error={campo.formato}>
        <select value={formato} onChange={(e) => setFormato(e.target.value as FormatoHoja)}>
          <option value="oficial">Oficial: texto formal, con la validación al pie</option>
          <option value="sencillo">Sencillo: texto corto y letra grande</option>
        </select>
      </Campo>
      <Campo
        etiqueta="Prefijo del folio"
        error={campo.folio_prefijo}
        ayuda="Clave del área que expide, p. ej. CE → CE-2026-00001. Vacío: los documentos salen sin folio."
      >
        <input value={prefijo} maxLength={15} onChange={(e) => setPrefijo(e.target.value)} />
      </Campo>
      <Campo
        etiqueta="Quién firma"
        error={campo.puesto_firmante || puestos.error}
        ayuda="Los puestos y sus nombres se cambian en Puestos y firmas."
      >
        <select
          value={puesto ?? ''}
          onChange={(e) => setPuesto(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">El Director (por defecto)</option>
          {puestos.datos
            ?.filter((p) => !p.es_director || p.id === tipo.puesto_firmante)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.nombre ? `${p.cargo} — ${p.nombre}` : `${p.cargo} (sin nombre)`}
              </option>
            ))}
        </select>
      </Campo>
    </MarcoDeFormulario>
  )
}
