import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { Credencial, Insignia, Perfil, ResumenBadges } from '../api/types'
import Badges from '../pages/Badges'
import CatalogoBadges from '../pages/CatalogoBadges'
import InsigniaPublica from '../pages/InsigniaPublica'

const GESTOR: Perfil = {
  username: 'gestor',
  es_admin: false,
  modulos: ['badges'],
  correo_configurado: false,
  correo_dominio: 'uadec.edu.mx',
  permisos: {
    emite: false,
    cancela: false,
    ve_reportes: false,
    mantenimiento: false,
    maneja_badges: true,
  },
}

const RESUMEN: ResumenBadges = {
  insignias_activas: 0,
  insignias_totales: 0,
  emitidas_vigentes: 0,
  emitidas_mes: 0,
  vencidas: 0,
  revocadas: 0,
  did: 'did:web:localhost',
  url_did: 'http://localhost/.well-known/did.json',
  url_emisor: 'http://localhost/api/badges/publico/emisor/',
  url_revocaciones: 'http://localhost/api/badges/publico/revocaciones/',
  llave_propia: false,
  public_key_jwk: { kty: 'OKP', crv: 'Ed25519', x: 'abc' },
}

const INSIGNIA_PY: Insignia = {
  id: 1,
  clave: 'programador-jr-en-python',
  nombre: 'Programador Jr. en Python',
  tipo: 'MicroCredential',
  tipo_texto: 'Microcredencial',
  descripcion: 'Domina fundamentos de Python.',
  criterios: 'Aprobar proyecto práctico.',
  etiquetas: 'Python, Backend',
  lista_etiquetas: ['Python', 'Backend'],
  vigencia_dias: null,
  color_acento: '#d9b44f',
  con_imagen: false,
  imagen_nombre: '',
  actividad_ae: null,
  actividad_ae_nombre: null,
  activa: true,
  total_emitidas: 0,
  vigentes: 0,
  creada: '2026-12-27T12:00:00Z',
  actualizada: '2026-12-27T12:00:00Z',
}

const CREDENCIAL: Credencial = {
  id: 10,
  folio: 'BG-0010',
  codigo: 'ABCD1234EFGH',
  codigo_formateado: 'ABCD-1234-EFGH',
  insignia: 1,
  insignia_nombre: 'Programador Jr. en Python',
  insignia_clave: 'programador-jr-en-python',
  insignia_tipo: 'MicroCredential',
  insignia_tipo_texto: 'Microcredencial',
  insignia_descripcion: 'Domina fundamentos de Python.',
  insignia_criterios: 'Aprobar proyecto práctico.',
  etiquetas: ['Python', 'Backend'],
  estado: 'vigente',
  tipo_receptor: 'alumno',
  alumno: 1,
  alumno_matricula: '25001122',
  empleado: null,
  empleado_expediente: null,
  receptor_nombre: 'ANA LÓPEZ PÉREZ',
  receptor_correo: 'ana@uadec.edu.mx',
  evidencia_url: 'https://github.com/ejemplo/py',
  evidencia_nota: 'Proyecto aprobado.',
  emitida_en: '2026-12-27T12:00:00Z',
  vence_en: null,
  revocada_en: null,
  motivo_revocacion: '',
  emitida_por_nombre: 'Gestor',
  revocada_por_nombre: '',
  url_verificacion: 'http://localhost/insignia/ABCD1234EFGH',
  url_linkedin: 'https://www.linkedin.com/profile/add?startTask=CERTIFICATION_NAME&name=Python',
}

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ perfil: GESTOR }),
}))

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('Módulo Badges (Open Badges 3.0)', () => {
  it('CatalogoBadges inicia limpio y permite crear Programador Jr. en Python', async () => {
    const getSpy = vi.spyOn(api, 'get').mockImplementation(async (ruta: string) => {
      if (ruta.startsWith('/badges/insignias/')) {
        return { count: 0, next: null, previous: null, results: [] }
      }
      if (ruta === '/badges/resumen/') return RESUMEN
      if (ruta === '/badges/opciones/') {
        return {
          tipos: [{ valor: 'MicroCredential', etiqueta: 'Microcredencial' }],
          actividades_ae: [],
        }
      }
      throw new Error(`Ruta inesperada: ${ruta}`)
    })
    const postSpy = vi.spyOn(api, 'post').mockResolvedValue(INSIGNIA_PY)

    render(
      <MemoryRouter>
        <CatalogoBadges />
      </MemoryRouter>,
    )

    expect(await screen.findByText(/El catálogo inicia limpio/i)).toBeVisible()
    expect(screen.getByText(/BADGES_LLAVE_PRIVADA/)).toBeVisible()

    fireEvent.click(screen.getByRole('button', { name: 'Crear primera insignia' }))
    fireEvent.change(screen.getByPlaceholderText(/Programador Jr\. en Python/i), {
      target: { value: 'Programador Jr. en Python' },
    })
    fireEvent.change(screen.getByPlaceholderText(/Qué acredita esta insignia/i), {
      target: { value: 'Domina fundamentos de Python.' },
    })
    fireEvent.change(screen.getByPlaceholderText(/Requisitos, proyecto/i), {
      target: { value: 'Aprobar proyecto práctico.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Crear insignia' }))

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/badges/insignias/',
        expect.objectContaining({ nombre: 'Programador Jr. en Python' }),
      )
    })
    expect(getSpy).toHaveBeenCalled()
  })

  it('Badges lista credenciales, permite emitir y revocar con motivo', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (ruta: string) => {
      if (ruta.startsWith('/badges/credenciales/10/')) return CREDENCIAL
      if (ruta.startsWith('/badges/credenciales/')) {
        return { count: 1, next: null, previous: null, results: [CREDENCIAL] }
      }
      if (ruta.startsWith('/badges/insignias/')) {
        return { count: 1, next: null, previous: null, results: [INSIGNIA_PY] }
      }
      if (ruta === '/badges/resumen/') {
        return { ...RESUMEN, insignias_activas: 1, emitidas_vigentes: 1, emitidas_mes: 1 }
      }
      throw new Error(`Ruta inesperada: ${ruta}`)
    })
    const postSpy = vi.spyOn(api, 'post').mockImplementation(async (ruta: string) => {
      if (ruta === '/badges/credenciales/') return CREDENCIAL
      if (ruta === '/badges/credenciales/10/revocar/') {
        return {
          ...CREDENCIAL,
          estado: 'revocada',
          revocada_en: '2026-12-27T14:00:00Z',
          motivo_revocacion: 'Error de captura',
          revocada_por_nombre: 'Gestor',
        }
      }
      throw new Error(`POST inesperado: ${ruta}`)
    })

    render(
      <MemoryRouter>
        <Badges />
      </MemoryRouter>,
    )

    expect(await screen.findByText('BG-0010')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Ver' }))

    const campoMotivo = await screen.findByPlaceholderText(/Error en registro de evaluación/i)
    fireEvent.change(campoMotivo, { target: { value: 'Error de captura' } })
    fireEvent.click(screen.getByRole('button', { name: 'Revocar insignia' }))

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith('/badges/credenciales/10/revocar/', {
        motivo: 'Error de captura',
      })
    })
  })

  it('InsigniaPublica verifica insignia válida con LinkedIn y sin doble /api/api/', async () => {
    vi.spyOn(api, 'publico').mockResolvedValue({
      valido: true,
      estado: 'vigente',
      verificacion_criptografica: {
        json_ld_valida: true,
        vc_jwt_valida: true,
        algoritmo: 'Ed25519 (EdDSA / eddsa-jcs-2022)',
        did: 'did:web:localhost',
      },
      credencial: {
        folio: 'BG-0010',
        codigo: 'ABCD1234EFGH',
        codigo_formateado: 'ABCD-1234-EFGH',
        insignia_nombre: 'Programador Jr. en Python',
        insignia_clave: 'programador-jr-en-python',
        insignia_tipo: 'MicroCredential',
        insignia_tipo_texto: 'Microcredencial',
        descripcion: 'Domina fundamentos de Python.',
        criterios: 'Aprobar proyecto práctico.',
        etiquetas: ['Python'],
        receptor_nombre: 'ANA LÓPEZ PÉREZ',
        emitida_en: '2026-12-27T12:00:00Z',
        vence_en: null,
        revocada_en: null,
        motivo_revocacion: '',
        evidencia_url: 'https://github.com/ejemplo/py',
        evidencia_nota: 'Proyecto aprobado.',
        emisor: 'FIME — UAdeC',
        url_verificacion: 'http://localhost/insignia/ABCD1234EFGH',
        url_linkedin: 'https://www.linkedin.com/profile/add?startTask=CERTIFICATION_NAME',
        url_imagen: '/api/badges/publico/credenciales/ABCD1234EFGH/imagen.png',
        url_pdf: '/api/badges/publico/credenciales/ABCD1234EFGH/pdf/',
        url_json: '/api/badges/publico/credenciales/ABCD1234EFGH/',
        url_jwt: '/api/badges/publico/credenciales/ABCD1234EFGH/jwt/',
      },
    })
    const formSpy = vi.spyOn(api, 'publicoForm').mockResolvedValue({
      valido: true,
      estado: 'vigente',
      origen: 'png',
      detalle: 'Firma Ed25519 auténtica de la FIME y credencial vigente.',
      insignia_nombre: 'Programador Jr. en Python',
      receptor_nombre: 'ANA LÓPEZ PÉREZ',
      codigo: 'ABCD1234EFGH',
    })

    render(
      <MemoryRouter initialEntries={['/insignia/ABCD1234EFGH']}>
        <Routes>
          <Route path="/insignia/:codigo" element={<InsigniaPublica />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText(/Insignia auténtica y vigente/i)).toBeVisible()
    expect(screen.getByRole('link', { name: 'Agregar a LinkedIn' })).toHaveAttribute(
      'href',
      'https://www.linkedin.com/profile/add?startTask=CERTIFICATION_NAME',
    )
    const pdfHref = screen.getByRole('link', { name: 'Certificado PDF' }).getAttribute('href') ?? ''
    expect(pdfHref).not.toContain('/api/api/')
    expect(pdfHref).toContain('/badges/publico/credenciales/ABCD1234EFGH/pdf/')

    const pngInput = screen.getByLabelText(/Archivo PNG horneado/i)
    const archivo = new File(['png-bytes'], 'badge.png', { type: 'image/png' })
    fireEvent.change(pngInput, { target: { files: [archivo] } })

    expect(await screen.findByText(/Credencial válida/i)).toBeVisible()
    expect(formSpy).toHaveBeenCalledWith('/badges/publico/verificar-archivo/', expect.any(FormData))
  })

  it('InsigniaPublica muestra motivo cuando la credencial fue revocada', async () => {
    vi.spyOn(api, 'publico').mockResolvedValue({
      valido: false,
      estado: 'revocada',
      verificacion_criptografica: {
        json_ld_valida: true,
        vc_jwt_valida: true,
        algoritmo: 'Ed25519 (EdDSA / eddsa-jcs-2022)',
        did: 'did:web:localhost',
      },
      credencial: {
        folio: 'BG-0010',
        codigo: 'ABCD1234EFGH',
        codigo_formateado: 'ABCD-1234-EFGH',
        insignia_nombre: 'Programador Jr. en Python',
        insignia_clave: 'programador-jr-en-python',
        insignia_tipo: 'MicroCredential',
        insignia_tipo_texto: 'Microcredencial',
        descripcion: 'Domina fundamentos de Python.',
        criterios: 'Aprobar proyecto práctico.',
        etiquetas: [],
        receptor_nombre: 'ANA LÓPEZ PÉREZ',
        emitida_en: '2026-12-27T12:00:00Z',
        vence_en: null,
        revocada_en: '2026-12-27T14:00:00Z',
        motivo_revocacion: 'Evaluación anulada',
        evidencia_url: '',
        evidencia_nota: '',
        emisor: 'FIME — UAdeC',
        url_verificacion: 'http://localhost/insignia/ABCD1234EFGH',
        url_linkedin: 'https://www.linkedin.com/profile/add',
        url_imagen: '/api/badges/publico/credenciales/ABCD1234EFGH/imagen.png',
        url_pdf: '/api/badges/publico/credenciales/ABCD1234EFGH/pdf/',
        url_json: '/api/badges/publico/credenciales/ABCD1234EFGH/',
        url_jwt: '/api/badges/publico/credenciales/ABCD1234EFGH/jwt/',
      },
    })

    render(
      <MemoryRouter initialEntries={['/insignia/ABCD1234EFGH']}>
        <Routes>
          <Route path="/insignia/:codigo" element={<InsigniaPublica />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByText(/Insignia revocada por la Facultad/i)).toBeVisible()
    expect(screen.getByText(/Evaluación anulada/i)).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Agregar a LinkedIn' })).not.toBeInTheDocument()
  })
})
