import { useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { api } from '../../api/client'
import { primerMensaje } from '../../api/errores'
import { abrirArchivo, mensajeDePdf } from '../../api/pdf'
import { guardarArchivo } from '../../api/reportes'
import type {
  Oficio,
  OficioFirmante,
  OpcionesOficios,
  PlantillaOficio,
  TipoOficio,
} from '../../api/types'
import { Campo } from '../administracion/Formulario'
import Panel from '../administracion/Panel'
import { envolverTexto, generarTablaMarkdown, prefijarLineas } from '../../utils/formatoOficio'
import { comoCampo } from '../../utils/fecha'
import HojaOficio from './HojaOficio'

const FRASES_RAPIDAS: [string, string][] = [
  [
    'Apertura formal',
    '[sangria] Por medio de la presente le envío un cordial saludo y, a la vez, me permito someter a su consideración lo siguiente:',
  ],
  [
    'Para conocimiento',
    '[sangria] Hago de su conocimiento que la actividad referida se llevará a cabo en las fechas y condiciones acordadas.',
  ],
  [
    'Solicitud de apoyo',
    '[sangria] Por lo anterior, solicito de la manera más atenta su valioso apoyo para la atención favorable de esta petición.',
  ],
  [
    'Agradecimiento y cierre',
    '[sangria] Sin más por el momento, agradezco de antemano las atenciones que se sirva brindar al presente y quedo a sus apreciables órdenes.',
  ],
]

interface Props {
  oficioInicial?: Oficio | null
  opciones: OpcionesOficios
  plantillas: PlantillaOficio[]
  onGuardado: (oficio: Oficio, mensaje: string) => void
  onPlantillaCreada: () => void
  onCerrar: () => void
}

interface BorradorForm {
  serie: string
  tipo: TipoOficio
  fecha: string
  lugar: string
  folio_externo: string
  destinatario: string
  cargo_destinatario: string
  dependencia: string
  asunto: string
  cuerpo: string
  con_copia: string
  incluir_lema: boolean
  con_validacion: boolean
  turnado_a: string
  fecha_limite: string
  firmantes: OficioFirmante[]
}

function inicializar(
  oficioInicial: Oficio | null | undefined,
  opciones: OpcionesOficios,
): BorradorForm {
  if (oficioInicial) {
    return {
      serie: String(oficioInicial.serie),
      tipo: oficioInicial.tipo,
      fecha: oficioInicial.fecha,
      lugar: oficioInicial.lugar || opciones.config_hoja.ciudad,
      folio_externo: oficioInicial.folio_externo,
      destinatario: oficioInicial.destinatario,
      cargo_destinatario: oficioInicial.cargo_destinatario,
      dependencia: oficioInicial.dependencia,
      asunto: oficioInicial.asunto,
      cuerpo: oficioInicial.cuerpo,
      con_copia: oficioInicial.con_copia,
      incluir_lema: oficioInicial.incluir_lema,
      con_validacion: oficioInicial.con_validacion,
      turnado_a: oficioInicial.turnado_a ? String(oficioInicial.turnado_a) : '',
      fecha_limite: oficioInicial.fecha_limite || '',
      firmantes: oficioInicial.firmantes.length
        ? oficioInicial.firmantes.map((f) => ({
            encabezado: f.encabezado,
            puesto: f.puesto,
            nombre: f.nombre,
            cargo: f.cargo,
            usar_firma_digital: f.usar_firma_digital,
          }))
        : [],
    }
  }
  const primerPuesto = opciones.puestos[0]
  return {
    serie: opciones.series[0] ? String(opciones.series[0].id) : '',
    tipo: 'emitido',
    fecha: comoCampo(),
    lugar: opciones.config_hoja.ciudad,
    folio_externo: '',
    destinatario: '',
    cargo_destinatario: '',
    dependencia: '',
    asunto: '',
    cuerpo: '',
    con_copia: 'Archivo / Minutario.',
    incluir_lema: true,
    con_validacion: false,
    turnado_a: '',
    fecha_limite: '',
    firmantes: primerPuesto
      ? [
          {
            encabezado: '',
            puesto: primerPuesto.id,
            nombre: primerPuesto.nombre,
            cargo: primerPuesto.cargo,
            usar_firma_digital: false,
          },
        ]
      : [],
  }
}

export default function EditorOficio({
  oficioInicial,
  opciones,
  plantillas,
  onGuardado,
  onPlantillaCreada,
  onCerrar,
}: Props) {
  const areaRef = useRef<HTMLTextAreaElement>(null)
  const [form, setForm] = useState<BorradorForm>(() => inicializar(oficioInicial, opciones))
  const [pestana, setPestana] = useState<'redactar' | 'vista'>('redactar')
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [verTabla, setVerTabla] = useState(false)
  const [tablaCols, setTablaCols] = useState(3)
  const [tablaFilas, setTablaFilas] = useState(3)
  const [verGuardarMachote, setVerGuardarMachote] = useState(false)
  const [nombreMachote, setNombreMachote] = useState('')
  const [descMachote, setDescMachote] = useState('')

  const esEdicionEmitido = Boolean(oficioInicial && oficioInicial.estado !== 'borrador')
  const puestosConFirma = new Set(opciones.puestos.filter((p) => p.con_firma).map((p) => p.id))

  function actualizarCuerpo(nuevo: string, selInicio?: number, selFin?: number) {
    setForm((prev) => ({ ...prev, cuerpo: nuevo }))
    if (selInicio !== undefined) {
      const fin = selFin ?? selInicio
      setTimeout(() => {
        areaRef.current?.focus()
        areaRef.current?.setSelectionRange(selInicio, fin)
      }, 0)
    }
  }

  function aplicarFormato(antes: string, despues: string, ejemplo = 'texto') {
    const el = areaRef.current
    const ini = el?.selectionStart ?? form.cuerpo.length
    const fin = el?.selectionEnd ?? form.cuerpo.length
    const res = envolverTexto(form.cuerpo, ini, fin, antes, despues, ejemplo)
    actualizarCuerpo(res.texto, res.selInicio, res.selFin)
  }

  function aplicarBloque(
    modo:
      | 'vineta'
      | 'numerada'
      | 'justificado'
      | 'centro'
      | 'derecha'
      | 'izquierda'
      | 'sangria'
      | 'subtitulo',
  ) {
    const el = areaRef.current
    const ini = el?.selectionStart ?? form.cuerpo.length
    const fin = el?.selectionEnd ?? form.cuerpo.length
    const res = prefijarLineas(form.cuerpo, ini, fin, modo)
    actualizarCuerpo(res.texto, res.cursor, res.cursor)
  }

  function insertarEnCursor(fragmento: string) {
    const el = areaRef.current
    const ini = el?.selectionStart ?? form.cuerpo.length
    const fin = el?.selectionEnd ?? form.cuerpo.length
    const pref = ini > 0 && form.cuerpo[ini - 1] !== '\n' ? '\n\n' : ''
    const suf = fin < form.cuerpo.length && form.cuerpo[fin] !== '\n' ? '\n\n' : '\n'
    const nuevo = form.cuerpo.slice(0, ini) + pref + fragmento + suf + form.cuerpo.slice(fin)
    const pos = ini + pref.length + fragmento.length + suf.length
    actualizarCuerpo(nuevo, pos, pos)
  }

  function atajoTeclado(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (!e.ctrlKey && !e.metaKey) return
    const tecla = e.key.toLowerCase()
    if (tecla === 'b') {
      e.preventDefault()
      aplicarFormato('**', '**', 'negrita')
    } else if (tecla === 'i') {
      e.preventDefault()
      aplicarFormato('*', '*', 'cursiva')
    } else if (tecla === 'u') {
      e.preventDefault()
      aplicarFormato('__', '__', 'subrayado')
    }
  }

  function cargarMachote(idStr: string) {
    const tpl = plantillas.find((p) => String(p.id) === idStr)
    if (!tpl) return
    setForm((prev) => ({
      ...prev,
      serie: tpl.serie ? String(tpl.serie) : prev.serie,
      asunto: tpl.asunto || prev.asunto,
      destinatario: tpl.destinatario || prev.destinatario,
      cargo_destinatario: tpl.cargo_destinatario || prev.cargo_destinatario,
      dependencia: tpl.dependencia || prev.dependencia,
      cuerpo: tpl.cuerpo || prev.cuerpo,
      con_copia: tpl.con_copia || prev.con_copia,
      incluir_lema: tpl.incluir_lema,
      con_validacion: esEdicionEmitido ? prev.con_validacion : tpl.con_validacion,
      firmantes:
        tpl.firmantes_base.length > 0
          ? tpl.firmantes_base.map((f) => ({
              encabezado: f.encabezado || '',
              puesto: f.puesto ?? null,
              nombre: f.nombre || '',
              cargo: f.cargo || '',
              usar_firma_digital: Boolean(f.usar_firma_digital),
            }))
          : prev.firmantes,
    }))
    setAviso(`Machote «${tpl.nombre}» cargado.`)
  }

  async function guardarComoMachote() {
    if (!nombreMachote.trim()) {
      setError('Escribe un nombre para el machote.')
      return
    }
    setError('')
    try {
      await api.post('/oficios/plantillas/', {
        nombre: nombreMachote.trim(),
        descripcion: descMachote.trim(),
        serie: form.serie ? Number(form.serie) : null,
        asunto: form.asunto.trim(),
        destinatario: form.destinatario.trim(),
        cargo_destinatario: form.cargo_destinatario.trim(),
        dependencia: form.dependencia.trim(),
        cuerpo: form.cuerpo,
        con_copia: form.con_copia.trim(),
        incluir_lema: form.incluir_lema,
        con_validacion: form.con_validacion,
        firmantes_base: form.firmantes,
        activa: true,
        orden: plantillas.length + 1,
      })
      setNombreMachote('')
      setDescMachote('')
      setVerGuardarMachote(false)
      setAviso('Machote guardado para reutilizar.')
      onPlantillaCreada()
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  function agregarFirmante(encabezado: string) {
    setForm((prev) => ({
      ...prev,
      firmantes: [
        ...prev.firmantes,
        {
          encabezado,
          puesto: null,
          nombre: '',
          cargo: '',
          usar_firma_digital: false,
        },
      ],
    }))
  }

  function actualizarFirmante(idx: number, cambios: Partial<OficioFirmante>) {
    setForm((prev) => {
      const copia = [...prev.firmantes]
      copia[idx] = { ...copia[idx], ...cambios }
      return { ...prev, firmantes: copia }
    })
  }

  function moverFirmante(idx: number, delta: -1 | 1) {
    setForm((prev) => {
      const destino = idx + delta
      if (destino < 0 || destino >= prev.firmantes.length) return prev
      const copia = [...prev.firmantes]
      ;[copia[idx], copia[destino]] = [copia[destino], copia[idx]]
      return { ...prev, firmantes: copia }
    })
  }

  function quitarFirmante(idx: number) {
    setForm((prev) => ({
      ...prev,
      firmantes: prev.firmantes.filter((_, i) => i !== idx),
    }))
  }

  function payload(estado?: 'borrador' | 'emitido') {
    const firmantesValidos = form.firmantes
      .filter((f) => f.puesto !== null || f.nombre.trim() || f.cargo.trim())
      .map((f, i) => ({
        orden: i + 1,
        encabezado: f.encabezado.trim(),
        puesto: f.puesto,
        nombre: f.nombre.trim(),
        cargo: f.cargo.trim(),
        usar_firma_digital: Boolean(f.puesto && f.usar_firma_digital),
      }))
    const base: Record<string, unknown> = {
      serie: Number(form.serie),
      tipo: form.tipo,
      fecha: form.fecha,
      lugar: form.lugar.trim(),
      folio_externo: form.folio_externo.trim(),
      destinatario: form.destinatario.trim(),
      cargo_destinatario: form.cargo_destinatario.trim(),
      dependencia: form.dependencia.trim(),
      asunto: form.asunto.trim(),
      cuerpo: form.cuerpo,
      con_copia: form.con_copia.trim(),
      incluir_lema: form.incluir_lema,
      con_validacion: form.con_validacion,
      turnado_a: form.turnado_a ? Number(form.turnado_a) : null,
      fecha_limite: form.fecha_limite || null,
      firmantes: firmantesValidos,
    }
    if (estado) base.estado = estado
    return base
  }

  async function guardar(accion: 'borrador' | 'emitir' | 'cambios') {
    setError('')
    setAviso('')
    if (!form.serie) {
      setError('Selecciona una serie.')
      return
    }
    if (!form.destinatario.trim() || !form.asunto.trim()) {
      setError('Completa al menos el destinatario y el asunto.')
      return
    }
    if (
      accion === 'emitir' &&
      form.con_validacion &&
      !window.confirm(
        'Al emitir con código QR, el texto y las firmas quedarán sellados y no se podrán editar después. ¿Emitir oficio?',
      )
    ) {
      return
    }
    setGuardando(true)
    try {
      let resultado: Oficio
      if (accion === 'borrador') {
        if (oficioInicial) {
          resultado = await api.patch<Oficio>(
            `/oficios/oficios/${oficioInicial.id}/`,
            payload('borrador'),
          )
        } else {
          resultado = await api.post<Oficio>('/oficios/oficios/', payload('borrador'))
        }
        onGuardado(resultado, 'Borrador guardado sin consumir folio.')
      } else if (accion === 'emitir') {
        if (oficioInicial) {
          await api.patch<Oficio>(`/oficios/oficios/${oficioInicial.id}/`, payload('borrador'))
          resultado = await api.post<Oficio>(`/oficios/oficios/${oficioInicial.id}/emitir/`, {})
        } else {
          resultado = await api.post<Oficio>('/oficios/oficios/', payload('emitido'))
        }
        onGuardado(resultado, `Oficio ${resultado.folio} emitido.`)
      } else {
        resultado = await api.patch<Oficio>(`/oficios/oficios/${oficioInicial!.id}/`, payload())
        onGuardado(resultado, `Oficio ${resultado.folio} actualizado.`)
      }
    } catch (err) {
      setError(primerMensaje(err))
    } finally {
      setGuardando(false)
    }
  }

  async function vistaPreviaPdf() {
    setError('')
    try {
      await abrirArchivo('/oficios/oficios/vista-previa/', {
        serie: form.serie ? Number(form.serie) : null,
        folio: oficioInicial?.folio || '',
        fecha: form.fecha,
        lugar: form.lugar.trim(),
        destinatario: form.destinatario.trim(),
        cargo_destinatario: form.cargo_destinatario.trim(),
        dependencia: form.dependencia.trim(),
        asunto: form.asunto.trim(),
        cuerpo: form.cuerpo,
        con_copia: form.con_copia.trim(),
        incluir_lema: form.incluir_lema,
        con_validacion: form.con_validacion,
        firmantes: form.firmantes.map((f) => ({
          encabezado: f.encabezado.trim(),
          puesto: f.puesto,
          nombre: f.nombre.trim(),
          cargo: f.cargo.trim(),
          usar_firma_digital: f.usar_firma_digital,
        })),
      })
    } catch (err) {
      setError(mensajeDePdf(err))
    }
  }

  async function descargarDocx() {
    if (!oficioInicial) return
    setError('')
    try {
      const nombre = (oficioInicial.folio || `borrador-${oficioInicial.id}`).replaceAll('/', '-')
      guardarArchivo(
        await api.blob(`/oficios/oficios/${oficioInicial.id}/docx/`),
        `oficio-${nombre}.docx`,
      )
    } catch (err) {
      setError(primerMensaje(err))
    }
  }

  return (
    <Panel
      titulo={
        oficioInicial
          ? `Redactor: ${oficioInicial.folio || `Borrador #${oficioInicial.id}`}`
          : 'Nuevo oficio libre'
      }
      completo
      onCerrar={onCerrar}
    >
      <div className="redactor-barra-superior">
        <label className="redactor-machote">
          <span>Cargar machote:</span>
          <select defaultValue="" onChange={(e) => cargarMachote(e.target.value)}>
            <option value="">Elegir plantilla…</option>
            {plantillas
              .filter((p) => p.activa)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nombre}
                </option>
              ))}
          </select>
        </label>
        <button
          type="button"
          className="btn secundario pequeno"
          onClick={() => setVerGuardarMachote((v) => !v)}
        >
          Guardar como machote
        </button>
        <div className="redactor-tabs-movil" role="tablist">
          <button
            type="button"
            className={pestana === 'redactar' ? 'chip activo' : 'chip'}
            onClick={() => setPestana('redactar')}
          >
            Redactar
          </button>
          <button
            type="button"
            className={pestana === 'vista' ? 'chip activo' : 'chip'}
            onClick={() => setPestana('vista')}
          >
            Vista previa
          </button>
        </div>
      </div>

      {verGuardarMachote && (
        <div className="bloque redactor-subcaja">
          <div className="edicion-campos">
            <Campo etiqueta="Nombre del machote">
              <input
                value={nombreMachote}
                onChange={(e) => setNombreMachote(e.target.value)}
                placeholder="Ej. Solicitud de auditorio"
              />
            </Campo>
            <Campo etiqueta="Descripción breve (opcional)">
              <input
                value={descMachote}
                onChange={(e) => setDescMachote(e.target.value)}
                placeholder="Cuándo se usa este machote"
              />
            </Campo>
          </div>
          <div className="acciones">
            <button type="button" className="btn pequeno" onClick={() => void guardarComoMachote()}>
              Confirmar machote
            </button>
            <button
              type="button"
              className="btn secundario pequeno"
              onClick={() => setVerGuardarMachote(false)}
            >
              Cancelar
            </button>
          </div>
        </div>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {aviso && (
        <p className="aviso" role="status">
          {aviso}
        </p>
      )}

      <div className={`redactor-oficio ver-${pestana}`}>
        <div className="redactor-columna">
          <section className="bloque">
            <h4>Datos del oficio</h4>
            <div className="redactor-grid-2">
              <Campo etiqueta="Serie">
                <select
                  value={form.serie}
                  disabled={esEdicionEmitido}
                  onChange={(e) => setForm({ ...form, serie: e.target.value })}
                  required
                >
                  {opciones.series.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.prefijo} — {s.nombre}
                    </option>
                  ))}
                </select>
              </Campo>
              <Campo etiqueta="Tipo">
                <select
                  value={form.tipo}
                  onChange={(e) => setForm({ ...form, tipo: e.target.value as TipoOficio })}
                >
                  <option value="emitido">Emitido</option>
                  <option value="recibido">Recibido</option>
                </select>
              </Campo>
              <Campo etiqueta="Fecha">
                <input
                  type="date"
                  value={form.fecha}
                  onChange={(e) => setForm({ ...form, fecha: e.target.value })}
                  required
                />
              </Campo>
              <Campo etiqueta="Lugar">
                <input
                  value={form.lugar}
                  onChange={(e) => setForm({ ...form, lugar: e.target.value })}
                  placeholder={opciones.config_hoja.ciudad}
                />
              </Campo>
            </div>
            {form.tipo === 'recibido' && (
              <Campo etiqueta="Folio externo (opcional)">
                <input
                  value={form.folio_externo}
                  onChange={(e) => setForm({ ...form, folio_externo: e.target.value })}
                />
              </Campo>
            )}
            <Campo etiqueta="Asunto">
              <input
                value={form.asunto}
                onChange={(e) => setForm({ ...form, asunto: e.target.value })}
                placeholder="Ej. Comisión para ceremonia de graduación"
                required
              />
            </Campo>
            <Campo etiqueta={form.tipo === 'emitido' ? 'Destinatario' : 'Remitente'}>
              <input
                list="oficios-destinatarios-lista"
                value={form.destinatario}
                onChange={(e) => {
                  const valor = e.target.value
                  const match = opciones.destinatarios_recientes.find(
                    (d) => d.destinatario === valor,
                  )
                  setForm((prev) => ({
                    ...prev,
                    destinatario: valor,
                    cargo_destinatario: match
                      ? match.cargo_destinatario || prev.cargo_destinatario
                      : prev.cargo_destinatario,
                    dependencia: match ? match.dependencia || prev.dependencia : prev.dependencia,
                  }))
                }}
                required
              />
            </Campo>
            <datalist id="oficios-destinatarios-lista">
              {opciones.destinatarios_recientes.map((d, idx) => (
                <option key={idx} value={d.destinatario}>
                  {[d.cargo_destinatario, d.dependencia].filter(Boolean).join(' · ')}
                </option>
              ))}
            </datalist>
            <div className="redactor-grid-2">
              <Campo etiqueta="Cargo (opcional)">
                <input
                  value={form.cargo_destinatario}
                  onChange={(e) => setForm({ ...form, cargo_destinatario: e.target.value })}
                />
              </Campo>
              <Campo etiqueta="Dependencia o área (opcional)">
                <input
                  value={form.dependencia}
                  onChange={(e) => setForm({ ...form, dependencia: e.target.value })}
                />
              </Campo>
            </div>
          </section>

          <section className="bloque">
            <h4>Texto del oficio</h4>
            <div className="barra-word" role="toolbar" aria-label="Formato de texto">
              <button
                type="button"
                className="btn secundario pequeno"
                title="Negrita (Ctrl+B)"
                onClick={() => aplicarFormato('**', '**', 'negrita')}
              >
                <strong>N</strong>
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Cursiva (Ctrl+I)"
                onClick={() => aplicarFormato('*', '*', 'cursiva')}
              >
                <em>K</em>
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Subrayado (Ctrl+U)"
                onClick={() => aplicarFormato('__', '__', 'subrayado')}
              >
                <u>S</u>
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Justificar párrafo"
                onClick={() => aplicarBloque('justificado')}
              >
                Justif.
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Alinear a la izquierda"
                onClick={() => aplicarBloque('izquierda')}
              >
                Izq.
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Centrar párrafo"
                onClick={() => aplicarBloque('centro')}
              >
                Centro
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Alinear a la derecha"
                onClick={() => aplicarBloque('derecha')}
              >
                Der.
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Sangría en primera línea"
                onClick={() => aplicarBloque('sangria')}
              >
                Sangría
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Subtítulo de sección"
                onClick={() => aplicarBloque('subtitulo')}
              >
                Subtítulo
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Lista con viñetas"
                onClick={() => aplicarBloque('vineta')}
              >
                • Lista
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Lista numerada"
                onClick={() => aplicarBloque('numerada')}
              >
                1. Lista
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Insertar tabla"
                onClick={() => setVerTabla((v) => !v)}
              >
                Tabla
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Insertar línea divisoria"
                onClick={() => insertarEnCursor('---')}
              >
                Línea
              </button>
              <button
                type="button"
                className="btn secundario pequeno"
                title="Insertar salto de página"
                onClick={() => insertarEnCursor('[salto]')}
              >
                Salto pág.
              </button>
              <select
                aria-label="Frases rápidas"
                defaultValue=""
                onChange={(e) => {
                  const val = e.target.value
                  if (val) insertarEnCursor(val)
                  e.target.value = ''
                }}
              >
                <option value="">Frases rápidas…</option>
                {FRASES_RAPIDAS.map(([etiq, texto]) => (
                  <option key={etiq} value={texto}>
                    {etiq}
                  </option>
                ))}
              </select>
            </div>

            {verTabla && (
              <div className="redactor-subcaja tabla-picker">
                <label>
                  Columnas{' '}
                  <input
                    type="number"
                    min={2}
                    max={6}
                    value={tablaCols}
                    onChange={(e) => setTablaCols(Number(e.target.value))}
                  />
                </label>
                <label>
                  Filas{' '}
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={tablaFilas}
                    onChange={(e) => setTablaFilas(Number(e.target.value))}
                  />
                </label>
                <button
                  type="button"
                  className="btn pequeno"
                  onClick={() => {
                    insertarEnCursor(generarTablaMarkdown(tablaCols, tablaFilas))
                    setVerTabla(false)
                  }}
                >
                  Insertar tabla
                </button>
              </div>
            )}

            <textarea
              ref={areaRef}
              aria-label="Texto del oficio"
              className="area-texto"
              rows={13}
              spellCheck
              value={form.cuerpo}
              onKeyDown={atajoTeclado}
              onChange={(e) => setForm({ ...form, cuerpo: e.target.value })}
              placeholder="Redacta aquí el contenido del oficio…"
            />
            <details className="guia">
              <summary>Ayuda rápida de formato</summary>
              <ul>
                <li>
                  <code>**negrita**</code>, <code>*cursiva*</code>, <code>__subrayado__</code>
                </li>
                <li>
                  <code>[sangria]</code>, <code>[centro]</code>, <code>[derecha]</code> o{' '}
                  <code>[izquierda]</code> al inicio de un párrafo.
                </li>
                <li>
                  <code>## Título</code> para subtítulos, <code>- </code> para viñetas y{' '}
                  <code>1. </code> para listas numeradas.
                </li>
                <li>
                  <code>| Col 1 | Col 2 |</code> para tablas, <code>---</code> para línea y{' '}
                  <code>[salto]</code> para página nueva.
                </li>
              </ul>
            </details>
          </section>

          <section className="bloque">
            <div className="encabezado-seccion">
              <h4>Firmantes ({form.firmantes.length})</h4>
              <div className="acciones">
                <button
                  type="button"
                  className="btn secundario pequeno"
                  onClick={() => agregarFirmante('')}
                >
                  + Agregar firmante
                </button>
                <button
                  type="button"
                  className="btn secundario pequeno"
                  onClick={() => agregarFirmante('Vo. Bo.')}
                >
                  + Vo. Bo.
                </button>
                <button
                  type="button"
                  className="btn secundario pequeno"
                  onClick={() => agregarFirmante('Por la Comisión')}
                >
                  + Integrante de comisión
                </button>
              </div>
            </div>

            {form.firmantes.length === 0 ? (
              <p className="ayuda">Sin firmantes: saldrá una línea en blanco para firmar a mano.</p>
            ) : (
              form.firmantes.map((f, idx) => {
                const tieneFirma = f.puesto !== null && puestosConFirma.has(f.puesto)
                return (
                  <div key={idx} className="firmante-tarjeta">
                    <div className="firmante-cabecera">
                      <strong>Firmante {idx + 1}</strong>
                      <div className="acciones">
                        <button
                          type="button"
                          className="btn secundario pequeno"
                          aria-label={`Subir firmante ${idx + 1}`}
                          disabled={idx === 0}
                          onClick={() => moverFirmante(idx, -1)}
                        >
                          ↑
                        </button>
                        <button
                          type="button"
                          className="btn secundario pequeno"
                          aria-label={`Bajar firmante ${idx + 1}`}
                          disabled={idx === form.firmantes.length - 1}
                          onClick={() => moverFirmante(idx, 1)}
                        >
                          ↓
                        </button>
                        <button
                          type="button"
                          className="btn secundario pequeno"
                          onClick={() => quitarFirmante(idx)}
                        >
                          Quitar
                        </button>
                      </div>
                    </div>
                    <div className="redactor-grid-2">
                      <Campo etiqueta="Puesto registrado">
                        <select
                          value={f.puesto ?? ''}
                          onChange={(e) => {
                            const val = e.target.value
                            if (!val) {
                              actualizarFirmante(idx, { puesto: null, usar_firma_digital: false })
                              return
                            }
                            const p = opciones.puestos.find((x) => String(x.id) === val)
                            actualizarFirmante(idx, {
                              puesto: p ? p.id : null,
                              nombre: p ? p.nombre : f.nombre,
                              cargo: p ? p.cargo : f.cargo,
                              usar_firma_digital: false,
                            })
                          }}
                        >
                          <option value="">Firmante libre / comisión</option>
                          {opciones.puestos.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.cargo}
                              {p.nombre ? ` — ${p.nombre}` : ''}
                            </option>
                          ))}
                        </select>
                      </Campo>
                      <Campo etiqueta="Encabezado (opcional)">
                        <input
                          value={f.encabezado}
                          onChange={(e) => actualizarFirmante(idx, { encabezado: e.target.value })}
                          placeholder="Vo. Bo., Autorizó, Por la Comisión…"
                        />
                      </Campo>
                      <Campo etiqueta="Nombre">
                        <input
                          value={f.nombre}
                          onChange={(e) => actualizarFirmante(idx, { nombre: e.target.value })}
                          placeholder="Nombre completo"
                        />
                      </Campo>
                      <Campo etiqueta="Cargo">
                        <input
                          value={f.cargo}
                          onChange={(e) => actualizarFirmante(idx, { cargo: e.target.value })}
                          placeholder="Puesto o rol en la comisión"
                        />
                      </Campo>
                    </div>
                    <label className="casilla-linea">
                      <input
                        type="checkbox"
                        disabled={!tieneFirma}
                        checked={tieneFirma && f.usar_firma_digital}
                        onChange={(e) =>
                          actualizarFirmante(idx, { usar_firma_digital: e.target.checked })
                        }
                      />
                      <span>
                        Usar firma digital (PNG)
                        {!tieneFirma && f.puesto !== null
                          ? ' — este puesto aún no tiene firma'
                          : ''}
                      </span>
                    </label>
                  </div>
                )
              })
            )}
            <label className="casilla-linea">
              <input
                type="checkbox"
                checked={form.incluir_lema}
                onChange={(e) => setForm({ ...form, incluir_lema: e.target.checked })}
              />
              <span>Incluir lema institucional («{opciones.config_hoja.lema}»)</span>
            </label>
          </section>

          <section className="bloque">
            <h4>Copias, QR y seguimiento</h4>
            <Campo etiqueta="c.c.p. (una por línea, opcional)">
              <textarea
                rows={2}
                value={form.con_copia}
                onChange={(e) => setForm({ ...form, con_copia: e.target.value })}
              />
            </Campo>
            <label className="casilla-linea">
              <input
                type="checkbox"
                disabled={esEdicionEmitido}
                checked={form.con_validacion}
                onChange={(e) => setForm({ ...form, con_validacion: e.target.checked })}
              />
              <span>
                Incluir código QR de verificación en /verificar (sella el texto al emitir)
              </span>
            </label>
            <div className="redactor-grid-2">
              <Campo etiqueta="Turnado a (opcional)">
                <select
                  value={form.turnado_a}
                  onChange={(e) => setForm({ ...form, turnado_a: e.target.value })}
                >
                  <option value="">Sin turnar</option>
                  {opciones.personas.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.nombre}
                    </option>
                  ))}
                </select>
              </Campo>
              <Campo etiqueta="Fecha límite de respuesta (opcional)">
                <input
                  type="date"
                  value={form.fecha_limite}
                  onChange={(e) => setForm({ ...form, fecha_limite: e.target.value })}
                />
              </Campo>
            </div>
          </section>

          <div className="acciones redactor-acciones">
            {!esEdicionEmitido ? (
              <>
                <button
                  type="button"
                  className="btn secundario"
                  disabled={guardando}
                  onClick={() => void guardar('borrador')}
                >
                  Guardar borrador
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={guardando}
                  onClick={() => void guardar('emitir')}
                >
                  Emitir oficio
                </button>
              </>
            ) : (
              <button
                type="button"
                className="btn"
                disabled={guardando}
                onClick={() => void guardar('cambios')}
              >
                Guardar cambios
              </button>
            )}
            <button type="button" className="btn secundario" onClick={() => void vistaPreviaPdf()}>
              Vista previa PDF
            </button>
            {oficioInicial && (
              <button type="button" className="btn secundario" onClick={() => void descargarDocx()}>
                Descargar Word (.docx)
              </button>
            )}
            <button type="button" className="btn secundario" onClick={onCerrar}>
              Cerrar
            </button>
          </div>
        </div>

        <div className="redactor-vista">
          <HojaOficio
            datos={{
              folio: oficioInicial?.folio || null,
              fecha: form.fecha,
              lugar: form.lugar,
              destinatario: form.destinatario,
              cargo_destinatario: form.cargo_destinatario,
              dependencia: form.dependencia,
              asunto: form.asunto,
              cuerpo: form.cuerpo,
              con_copia: form.con_copia,
              incluir_lema: form.incluir_lema,
              con_validacion: form.con_validacion,
              codigo_visible: oficioInicial?.codigo_visible,
              estado: oficioInicial?.estado ?? 'borrador',
              motivo_cancelacion: oficioInicial?.motivo_cancelacion,
              firmantes: form.firmantes,
            }}
            config={opciones.config_hoja}
            puestosConFirma={puestosConFirma}
          />
        </div>
      </div>
    </Panel>
  )
}
