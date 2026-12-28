import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { urlApi } from '../api/client'
import { ETIQUETA_ESTADO } from '../api/types'
import type { EstadoAlumno } from '../api/types'
import { useDatos } from '../api/useDatos'
import { useAuth } from '../auth/AuthContext'
import PagoBadge from '../components/PagoBadge'
import { usa } from '../modulos'
import { comoCampo, conHora, soloDia } from '../utils/fecha'
import { pesos } from '../utils/pesos'

export interface ExpedienteDatos {
  alumno: {
    matricula: string
    nombre: string
    carrera: string
    plan: string
    semestre: number | null
    estado: EstadoAlumno
    situacion: string
    correo: string
  }
  pagos?: {
    total_debe: string
    revisado: boolean
    pendientes: {
      id: number
      concepto: string
      de: string
      saldo: string
      limite: string | null
      situacion: string
    }[]
    total_pagado: string
    conciliado: string
    ultimos_pagos: {
      ficha: number
      referencia: string
      concepto: string
      fecha: string
      monto: string
      conciliado: boolean
      recibo: string
    }[]
    fichas_activas: {
      id: number
      referencia: string
      concepto: string
      monto: string
      situacion: string
      vence: string
    }[]
  }
  documentos?: {
    folio: string | null
    codigo: string
    tipo: string
    fecha: string
    estado_pago: 'pagado' | 'pendiente' | 'beca' | 'gratis'
    cancelado: boolean
  }[]
  solicitudes?: {
    id: number
    tipo: string
    creada: string
    situacion: string
    rechazo: string
  }[]
  prestamos?: {
    id: number
    material: string
    taller: string
    cantidad: number
    fecha_prestamo: string
    fecha_limite: string
    estado: string
  }[]
  atencion?: {
    id: number
    folio: string
    tipo: string
    categoria: string
    asunto: string
    estado: string
    creado: string
  }[]
  extracurriculares?: {
    progreso: {
      horas_validas_totales: number
      horas_perdidas_totales: number
      niveles_liberados: number
      total_niveles: number
      liberadas: { id: number; folio: string; clave: string; periodo: string }[]
    }
    inscripciones: {
      id: number
      actividad_id: number
      actividad_nombre: string
      area_nombre: string
      periodo: string
      estado: string
      horas_acreditadas: number
    }[]
  }
  badges?: {
    id: number
    folio: string
    codigo: string
    codigo_formateado: string
    insignia_nombre: string
    insignia_tipo_texto: string
    estado: string
    emitida_en: string
    vence_en: string | null
  }[]
  cursos?: {
    id: number
    folio: string
    curso_titulo: string
    curso_tipo_texto: string
    estado: string
    estado_texto: string
    porcentaje: number
    calificacion_final: number | null
    codigo_constancia: string | null
    badge_codigo: string | null
  }[]
}

const SITUACION_SOL: Record<string, string> = {
  pedida: 'Por atender',
  por_pagar: 'Hecha, falta el pago',
  lista: 'Lista para descargar',
  rechazada: 'Rechazada',
}

const ESTADO_PRESTAMO: Record<string, string> = {
  prestado: 'En préstamo',
  devuelto: 'Devuelto',
  danado: 'Dañado',
  extraviado: 'Extraviado',
  resuelto: 'Resuelto',
}

const ESTADO_ATENCION: Record<string, string> = {
  abierta: 'Abierta',
  en_atencion: 'En atención',
  respondida: 'Respondida',
  cerrada: 'Cerrada',
}

type Pestana =
  | 'resumen'
  | 'pagos'
  | 'documentos'
  | 'solicitudes'
  | 'laboratorios'
  | 'atencion'
  | 'extracurriculares'
  | 'badges'
  | 'cursos'

/** Vista 360° de un alumno: reúne solo la información de los módulos permitidos. */
export default function Expediente() {
  const { matricula = '' } = useParams()
  const { perfil } = useAuth()
  const [pestana, setPestana] = useState<Pestana>('resumen')
  const { datos, error } = useDatos<ExpedienteDatos>(
    matricula ? `/expediente/${encodeURIComponent(matricula)}/` : null,
    'No se pudo cargar el expediente del alumno.',
  )

  if (error) return <p className="error">{error}</p>
  if (!datos) return <p className="centrado">Cargando expediente…</p>

  const { alumno } = datos
  const pestanas: { id: Pestana; etiqueta: string }[] = [
    { id: 'resumen', etiqueta: 'Resumen' },
    ...(datos.pagos ? [{ id: 'pagos' as const, etiqueta: 'Adeudos y pagos' }] : []),
    ...(datos.documentos
      ? [{ id: 'documentos' as const, etiqueta: `Documentos (${datos.documentos.length})` }]
      : []),
    ...(datos.solicitudes
      ? [{ id: 'solicitudes' as const, etiqueta: `Solicitudes (${datos.solicitudes.length})` }]
      : []),
    ...(datos.prestamos
      ? [{ id: 'laboratorios' as const, etiqueta: `Laboratorios (${datos.prestamos.length})` }]
      : []),
    ...(datos.atencion
      ? [{ id: 'atencion' as const, etiqueta: `Atención (${datos.atencion.length})` }]
      : []),
    ...(datos.extracurriculares
      ? [
          {
            id: 'extracurriculares' as const,
            etiqueta: `Extracurriculares (${datos.extracurriculares.progreso.niveles_liberados}/6)`,
          },
        ]
      : []),
    ...(datos.badges
      ? [{ id: 'badges' as const, etiqueta: `Insignias (${datos.badges.length})` }]
      : []),
    ...(datos.cursos
      ? [{ id: 'cursos' as const, etiqueta: `Cursos (${datos.cursos.length})` }]
      : []),
  ]
  const emite = usa(perfil, 'tramites') && perfil?.permisos?.emite !== false
  const usaPagos = usa(perfil, 'pagos')

  return (
    <>
      <div className="encabezado-seccion">
        <h1>{alumno.nombre}</h1>
        <div className="acciones">
          {emite && (
            <Link className="btn" to={`/emitir?matricula=${encodeURIComponent(alumno.matricula)}`}>
              Nuevo documento
            </Link>
          )}
          {usaPagos && (
            <Link
              className="btn secundario"
              to={`/adeudos/${encodeURIComponent(alumno.matricula)}`}
            >
              Ver cuenta en Adeudos
            </Link>
          )}
          {usaPagos && (
            <Link
              className="btn secundario"
              to={`/pagos/nueva?matricula=${encodeURIComponent(alumno.matricula)}`}
            >
              Nueva ficha
            </Link>
          )}
          {usaPagos && (
            <a
              className="btn secundario"
              href={urlApi(`/pagos/cuentas/${encodeURIComponent(alumno.matricula)}/pdf/`)}
              target="_blank"
              rel="noreferrer"
            >
              Estado de cuenta PDF
            </a>
          )}
        </div>
      </div>

      <p className="ayuda">
        Matrícula <strong>{alumno.matricula}</strong> ·{' '}
        {[
          alumno.carrera,
          alumno.plan && `Plan ${alumno.plan}`,
          alumno.semestre && `${alumno.semestre}.º semestre`,
          ETIQUETA_ESTADO[alumno.estado] ?? alumno.estado,
          alumno.correo,
        ]
          .filter(Boolean)
          .join(' · ')}
      </p>

      <div className="pestanas" role="tablist" aria-label="Secciones del expediente">
        {pestanas.map((p) => (
          <button
            key={p.id}
            role="tab"
            type="button"
            aria-selected={pestana === p.id}
            className={pestana === p.id ? 'chip activo' : 'chip'}
            onClick={() => setPestana(p.id)}
          >
            {p.etiqueta}
          </button>
        ))}
      </div>

      {pestana === 'resumen' && (
        <div role="tabpanel" aria-label="Resumen">
          <div className="cifras">
            {datos.pagos && (
              <>
                <div className="cifra">
                  <strong>{pesos(datos.pagos.total_debe)}</strong>
                  <span>
                    {Number(datos.pagos.total_debe) > 0
                      ? 'debe actualmente'
                      : datos.pagos.revisado
                        ? 'al corriente'
                        : 'sin adeudos (falta revisar anterior)'}
                  </span>
                </div>
                <div className="cifra">
                  <strong>{pesos(datos.pagos.total_pagado)}</strong>
                  <span>total pagado (conciliado: {pesos(datos.pagos.conciliado)})</span>
                </div>
              </>
            )}
            {datos.documentos && (
              <div className="cifra">
                <strong>{datos.documentos.length}</strong>
                <span>documentos recientes</span>
              </div>
            )}
            {datos.solicitudes && (
              <div className="cifra">
                <strong>{datos.solicitudes.filter((s) => s.situacion === 'pedida').length}</strong>
                <span>solicitudes por atender</span>
              </div>
            )}
            {datos.prestamos && (
              <div className="cifra">
                <strong>
                  {
                    datos.prestamos.filter((p) =>
                      ['prestado', 'danado', 'extraviado'].includes(p.estado),
                    ).length
                  }
                </strong>
                <span>materiales pendientes en laboratorio</span>
              </div>
            )}
            {datos.atencion && (
              <div className="cifra">
                <strong>{datos.atencion.filter((c) => c.estado !== 'cerrada').length}</strong>
                <span>casos de atención abiertos</span>
              </div>
            )}
            {datos.extracurriculares && (
              <div className="cifra">
                <strong>
                  {datos.extracurriculares.progreso.niveles_liberados}/
                  {datos.extracurriculares.progreso.total_niveles}
                </strong>
                <span>
                  AE liberadas ({datos.extracurriculares.progreso.horas_validas_totales} h válidas)
                </span>
              </div>
            )}
            {datos.badges && (
              <div className="cifra">
                <strong>{datos.badges.filter((b) => b.estado === 'vigente').length}</strong>
                <span>insignias vigentes</span>
              </div>
            )}
            {datos.cursos && (
              <div className="cifra">
                <strong>{datos.cursos.filter((c) => c.estado === 'completada').length}</strong>
                <span>cursos completados</span>
              </div>
            )}
          </div>
        </div>
      )}

      {pestana === 'pagos' && datos.pagos && (
        <div role="tabpanel" aria-label="Adeudos y pagos">
          <h2>Adeudos por cobrar</h2>
          {datos.pagos.pendientes.length === 0 ? (
            <p className="vacio">Sin adeudos pendientes.</p>
          ) : (
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Concepto</th>
                  <th>Ciclo / detalle</th>
                  <th>Saldo</th>
                  <th>Límite</th>
                </tr>
              </thead>
              <tbody>
                {datos.pagos.pendientes.map((a) => (
                  <tr key={a.id}>
                    <td data-label="Concepto">{a.concepto}</td>
                    <td data-label="Detalle">{a.de || '—'}</td>
                    <td data-label="Saldo">{pesos(a.saldo)}</td>
                    <td data-label="Límite">{a.limite ? soloDia(a.limite) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {datos.pagos.fichas_activas.length > 0 && (
            <>
              <h2>Fichas activas</h2>
              <ul className="derivaciones">
                {datos.pagos.fichas_activas.map((f) => (
                  <li key={f.id}>
                    <Link to={`/pagos/${f.id}`}>Ficha {f.referencia}</Link>
                    <span>{pesos(f.monto)}</span>
                    <span className="entero">{f.concepto}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <h2>Últimos pagos validados</h2>
          {datos.pagos.ultimos_pagos.length === 0 ? (
            <p className="vacio">Todavía no hay pagos registrados con ficha.</p>
          ) : (
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Concepto</th>
                  <th>Monto</th>
                  <th>Estado</th>
                  <th>Recibo</th>
                </tr>
              </thead>
              <tbody>
                {datos.pagos.ultimos_pagos.map((p) => (
                  <tr key={`${p.ficha}-${p.referencia}`}>
                    <td data-label="Fecha">{soloDia(p.fecha)}</td>
                    <td data-label="Concepto">
                      <Link to={`/pagos/${p.ficha}`}>{p.concepto}</Link>
                    </td>
                    <td data-label="Monto">{pesos(p.monto)}</td>
                    <td data-label="Estado">{p.conciliado ? 'Conciliado' : 'Validado'}</td>
                    <td data-label="Recibo">{p.recibo || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {pestana === 'documentos' && datos.documentos && (
        <div role="tabpanel" aria-label="Documentos">
          {datos.documentos.length === 0 ? (
            <p className="vacio">Sin documentos emitidos.</p>
          ) : (
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Folio</th>
                  <th>Tipo</th>
                  <th>Fecha</th>
                  <th>Pago</th>
                </tr>
              </thead>
              <tbody>
                {datos.documentos.map((d) => (
                  <tr key={d.codigo}>
                    <td data-label="Folio">
                      <Link to={`/documento/${d.folio ?? d.codigo}`}>{d.folio ?? d.codigo}</Link>
                    </td>
                    <td data-label="Tipo">
                      {d.tipo}{' '}
                      {d.cancelado && <span className="etiqueta cancelado">Cancelado</span>}
                    </td>
                    <td data-label="Fecha">{conHora(d.fecha)}</td>
                    <td data-label="Pago">
                      <PagoBadge estado={d.estado_pago} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {pestana === 'solicitudes' && datos.solicitudes && (
        <div role="tabpanel" aria-label="Solicitudes">
          {datos.solicitudes.length === 0 ? (
            <p className="vacio">Sin solicitudes en línea.</p>
          ) : (
            <ul className="derivaciones">
              {datos.solicitudes.map((s) => (
                <li key={s.id}>
                  <Link to={`/solicitudes/${s.id}`}>{s.tipo}</Link>
                  <span>{conHora(s.creada)}</span>
                  <span className="entero">
                    {SITUACION_SOL[s.situacion] ?? s.situacion}
                    {s.rechazo && `. ${s.rechazo}`}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {pestana === 'laboratorios' && datos.prestamos && (
        <div role="tabpanel" aria-label="Laboratorios">
          {datos.prestamos.length === 0 ? (
            <p className="vacio">Sin préstamos de laboratorio registrados.</p>
          ) : (
            <table className="tabla-responsiva">
              <thead>
                <tr>
                  <th>Material</th>
                  <th>Taller</th>
                  <th>Cantidad</th>
                  <th>Límite</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                {datos.prestamos.map((p) => (
                  <tr key={p.id}>
                    <td data-label="Material">{p.material}</td>
                    <td data-label="Taller">{p.taller}</td>
                    <td data-label="Cantidad">{p.cantidad}</td>
                    <td data-label="Límite">{soloDia(p.fecha_limite)}</td>
                    <td data-label="Estado">
                      {p.estado === 'prestado' && p.fecha_limite < comoCampo()
                        ? 'Vencido'
                        : (ESTADO_PRESTAMO[p.estado] ?? p.estado)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {pestana === 'atencion' && datos.atencion && (
        <div role="tabpanel" aria-label="Atención">
          {datos.atencion.length === 0 ? (
            <p className="vacio">Sin casos de atención registrados.</p>
          ) : (
            <ul className="derivaciones">
              {datos.atencion.map((c) => (
                <li key={c.id}>
                  <Link to={`/atencion?caso=${c.id}`}>
                    {c.folio} · {c.asunto}
                  </Link>
                  <span>{conHora(c.creado)}</span>
                  <span className="entero">{ESTADO_ATENCION[c.estado] ?? c.estado}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {pestana === 'extracurriculares' && datos.extracurriculares && (
        <div role="tabpanel" aria-label="Extracurriculares">
          <p className="ayuda">
            Horas válidas:{' '}
            <strong>{datos.extracurriculares.progreso.horas_validas_totales} h</strong>
            {datos.extracurriculares.progreso.horas_perdidas_totales > 0
              ? ` · No contadas por tope: ${datos.extracurriculares.progreso.horas_perdidas_totales} h`
              : ''}
            {' · '}Liberadas: {datos.extracurriculares.progreso.niveles_liberados}/
            {datos.extracurriculares.progreso.total_niveles}
          </p>
          {datos.extracurriculares.progreso.liberadas.length > 0 && (
            <>
              <h2>Liberaciones AE</h2>
              <ul className="derivaciones">
                {datos.extracurriculares.progreso.liberadas.map((lib) => (
                  <li key={lib.id}>
                    <strong>
                      {lib.clave} ({lib.folio})
                    </strong>
                    <span>Periodo {lib.periodo}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <h2>Inscripciones</h2>
          {datos.extracurriculares.inscripciones.length === 0 ? (
            <p className="vacio">Sin inscripciones extracurriculares.</p>
          ) : (
            <ul className="derivaciones">
              {datos.extracurriculares.inscripciones.map((i) => (
                <li key={i.id}>
                  <Link to={`/extracurriculares?actividad=${i.actividad_id}`}>
                    {i.actividad_nombre}
                  </Link>
                  <span>
                    {i.area_nombre} · {i.periodo} · {i.horas_acreditadas} h
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {pestana === 'badges' && datos.badges && (
        <div role="tabpanel" aria-label="Insignias">
          {datos.badges.length === 0 ? (
            <p className="vacio">Sin insignias digitales emitidas.</p>
          ) : (
            <ul className="derivaciones">
              {datos.badges.map((b) => (
                <li key={b.id}>
                  <Link to={`/badges?credencial=${b.id}`}>
                    {b.folio} · {b.insignia_nombre}
                  </Link>
                  <span>
                    {b.insignia_tipo_texto} · {soloDia(b.emitida_en)} · {b.estado}
                  </span>
                  <span className="entero">
                    <Link to={`/insignia/${b.codigo}`}>Verificar</Link>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {pestana === 'cursos' && datos.cursos && (
        <div role="tabpanel" aria-label="Cursos">
          {datos.cursos.length === 0 ? (
            <p className="vacio">Sin inscripciones a cursos o diplomados.</p>
          ) : (
            <ul className="derivaciones">
              {datos.cursos.map((c) => (
                <li key={c.id}>
                  <Link to={`/inscripciones-cursos?inscripcion=${c.id}`}>
                    {c.folio} · {c.curso_titulo}
                  </Link>
                  <span>
                    {c.curso_tipo_texto} · {c.estado_texto} · {c.porcentaje}%
                    {c.calificacion_final !== null ? ` · ${c.calificacion_final} / 100` : ''}
                  </span>
                  <span className="entero">
                    {c.codigo_constancia ? (
                      <Link to={`/constancia-curso/${c.codigo_constancia}`}>Verificar</Link>
                    ) : (
                      '—'
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </>
  )
}
