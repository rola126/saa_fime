import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { OrdenDeCompra, Producto } from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Conceptos from '../pages/administracion/Conceptos'
import Compras from '../pages/Compras'
import Proveedores from '../pages/Proveedores'

let autoriza: boolean
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    perfil: { es_admin: false, modulos: ['compras'], permisos: { autoriza_compras: autoriza } },
  }),
}))

const PROVEEDOR = { id: 4, nombre: 'Aceros del Norte', rfc: '', telefono: '', correo: '' }
const ORDEN: OrdenDeCompra = {
  id: 7,
  folio: 'OC-0007',
  proveedor: PROVEEDOR,
  renglones: [
    {
      id: 31,
      nombre: 'Cemento',
      numero: 'CEM-01',
      numero_proveedor: 'AC-9',
      unidad: 'bulto',
      cantidad: '3.00',
      costo: '210.00',
      importe: '630.00',
      recibido: '0.00',
    },
  ],
  iva: 16,
  subtotal: '630.00',
  monto_iva: '100.80',
  total: '730.80',
  notas: '',
  situacion: 'por_autorizar',
  cambiada: '2026-12-26T10:00:00.123456-06:00',
  creada: '2026-12-26T10:00:00-06:00',
  creada_por: 'sec',
  autorizada: null,
  autorizada_por: null,
  recibida: null,
  pedida: null,
  pedida_por: null,
  medio: '',
  pedido_proveedor: '',
  recepciones: [],
  cancelada: null,
  cancelada_por: null,
  motivo: '',
}
const AUTORIZADA: OrdenDeCompra = {
  ...ORDEN,
  situacion: 'autorizada',
  autorizada: ORDEN.creada,
  autorizada_por: 'jefa',
}
const PEDIDA: OrdenDeCompra = {
  ...AUTORIZADA,
  situacion: 'pedida',
  pedida: '2026-12-26',
  pedida_por: 'sec',
  medio: 'whatsapp',
  pedido_proveedor: 'P-4471',
}
const CEMENTO: Producto = {
  id: 1,
  nombre: 'Cemento',
  numero: 'CEM-01',
  unidad: 'bulto',
  clave: null,
  precio: null,
  es_inscripcion: false,
  en_linea: false,
  para: ['alumno'],
  activo: false,
  se_compra: true,
}
const CURSO = {
  ...CEMENTO,
  id: 2,
  nombre: 'Curso',
  numero: '',
  clave: 8,
  precio: '500.00',
  unidad: '',
}
const CATALOGO = [CEMENTO, { ...CURSO, activo: true, se_compra: false }]

function abrir(ruta: string, orden = ORDEN, rechazo?: object) {
  const enviadas: { ruta: string; cuerpo: unknown }[] = []
  vi.spyOn(globalThis, 'fetch').mockImplementation((entrada, init) => {
    const url = String(entrada).replace('/api/compras', '')
    if (init?.method) {
      enviadas.push({ ruta: url, cuerpo: JSON.parse(init.body as string) })
      if (rechazo) return Promise.resolve(new Response(JSON.stringify(rechazo), { status: 400 }))
    }
    let cuerpo: object = orden
    if (url === '/productos/') cuerpo = CATALOGO
    if (url === '/proveedores/4/productos/')
      cuerpo = [{ producto: 1, numero_proveedor: 'AC-9', costo: '210.00' }]
    if (url === '/productos/1/proveedores/')
      cuerpo = [
        {
          producto: 1,
          proveedor: 'Aceros del Norte',
          numero_proveedor: 'AC-9',
          costo: '210.00',
          fecha: ORDEN.creada,
        },
      ]
    if (url.startsWith('/proveedores/?')) cuerpo = { count: 1, results: [PROVEEDOR] }
    if (url.startsWith('/ordenes/?')) cuerpo = { count: 1, results: [orden] }
    return Promise.resolve(new Response(JSON.stringify(cuerpo)))
  })
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Avisos>
        <Routes>
          <Route path="/compras/:id?" element={<Compras />} />
          <Route path="/productos" element={<Conceptos completo />} />
          <Route path="/proveedores" element={<Proveedores />} />
        </Routes>
      </Avisos>
    </MemoryRouter>,
  )
  return enviadas
}

const escribir = (campo: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(campo), { target: { value } })

afterEach(() => vi.restoreAllMocks())

describe('Órdenes de compra', () => {
  it('se pide a un proveedor; lo que ya se le compró trae sus dos números y su costo', async () => {
    autoriza = false
    const enviadas = abrir('/compras/nueva')
    await waitFor(() => expect(document.querySelector('#productos')?.children).toHaveLength(1))
    escribir('Proveedor', 'Aceros del Norte')
    await waitFor(() =>
      expect(vi.mocked(fetch)).toHaveBeenCalledWith(
        '/api/compras/proveedores/4/productos/',
        expect.anything(),
      ),
    )
    await screen.findByText('CEM-01')
    escribir('Producto o servicio', 'CEMENTO')
    escribir('Cantidad', '3')
    expect(screen.getByLabelText('Unidad')).toHaveValue('bulto')
    // El nuestro es el del catálogo: aquí no se cambia.
    expect(screen.getByLabelText('N.º de parte nuestro')).toHaveAttribute('readonly')
    // Si resulta ser otra cosa, no se queda con los datos de la primera.
    escribir('Producto o servicio', 'CEMENTO blanco')
    expect(screen.getByLabelText('N.º del proveedor')).toHaveValue('')
    escribir('Producto o servicio', 'CEMENTO')
    expect(screen.getByText('Total con IVA: $730.80')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('Falta que la autorice alguien con ese permiso.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Autorizar' })).not.toBeInTheDocument()
    expect(enviadas).toEqual([
      {
        ruta: '/ordenes/',
        cuerpo: {
          proveedor: 'Aceros del Norte',
          renglones: [
            {
              nombre: 'CEMENTO',
              numero: 'CEM-01',
              numero_proveedor: 'AC-9',
              unidad: 'bulto',
              cantidad: '3',
              costo: '210.00',
            },
          ],
          iva: 16,
          notas: '',
        },
      },
    ])
  })

  it('dice qué está mal en un renglón, con palabras', async () => {
    abrir('/compras/nueva', ORDEN, { renglones: [{}, { nombre: ['No se puede imprimir: 🙂'] }] })
    escribir('Proveedor', 'x')
    fireEvent.submit(screen.getByRole('form', { name: 'Nueva orden de compra' }))
    expect(await screen.findByText('No se puede imprimir: 🙂')).toBeInTheDocument()
  })

  it('quien autoriza lo hace sobre lo que vio', async () => {
    autoriza = true
    const enviadas = abrir('/compras/7')
    fireEvent.click(await screen.findByRole('button', { name: 'Autorizar' }))
    await screen.findByText(/Quedó autorizada OC-0007/)
    expect(enviadas).toEqual([
      { ruta: '/ordenes/7/autorizar/', cuerpo: { cambiada: ORDEN.cambiada } },
    ])
  })

  it('autorizada: se imprime y se marca cómo se le pidió al proveedor', async () => {
    autoriza = false
    const enviadas = abrir('/compras/7', AUTORIZADA)
    fireEvent.click(await screen.findByRole('button', { name: 'Marcar como pedida' }))
    // Todavía no se puede recibir lo que no se ha pedido.
    expect(screen.queryByRole('button', { name: 'Confirmar recepción' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Hoja para el proveedor' })).toBeInTheDocument()
    escribir('Cómo se le pidió', 'correo')
    escribir('Qué día se pidió', '2026-12-26')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se anotó el pedido de OC-0007.')
    expect(enviadas).toEqual([
      {
        ruta: '/ordenes/7/pedir/',
        cuerpo: { fecha: '2026-12-26', medio: 'correo', pedido_proveedor: '' },
      },
    ])
  })

  it('pedida: se confirma cuánto llegó de cada cosa; solo quien autoriza la cancela', async () => {
    autoriza = false
    const enviadas = abrir('/compras/7', PEDIDA)
    const panel = within(await screen.findByRole('dialog', { name: 'OC-0007 Aceros del Norte' }))
    expect(panel.getByText('Por WhatsApp. Su número de pedido: P-4471')).toBeInTheDocument()
    expect(panel.queryByRole('button', { name: 'Cambiar' })).not.toBeInTheDocument()
    expect(panel.queryByRole('button', { name: 'Cancelar la orden' })).not.toBeInTheDocument()
    expect(panel.getByText('N.º nuestro: CEM-01')).toBeInTheDocument()
    expect(panel.getByText('N.º del proveedor: AC-9')).toBeInTheDocument()
    fireEvent.click(panel.getByRole('button', { name: 'Confirmar recepción' }))
    // Ya sale escrito lo que se espera; solo se corrige si llegó menos.
    expect(screen.getByLabelText('Cemento')).toHaveValue(3)
    expect(screen.queryByLabelText(/ya no va a llegar/)).not.toBeInTheDocument()
    escribir('Cemento', '2')
    expect(screen.getByLabelText('Lo que falta ya no va a llegar')).not.toBeChecked()
    escribir('Qué día llegó', '2026-12-26')
    escribir(/^Número de remisión/, 'R-88')
    fireEvent.click(panel.getByRole('button', { name: 'Confirmar' }))
    await waitFor(() => expect(enviadas).toHaveLength(1))
    expect(enviadas[0]).toEqual({
      ruta: '/ordenes/7/recibir/',
      cuerpo: {
        fecha: '2026-12-26',
        remision: 'R-88',
        notas: '',
        cerrar: false,
        renglones: [{ id: 31, cantidad: '2' }],
      },
    })
  })

  it('con una parte recibida se ve qué llegó y qué falta, y la última se puede quitar', async () => {
    autoriza = true
    const enviadas = abrir('/compras/7', {
      ...PEDIDA,
      situacion: 'parcial',
      renglones: [{ ...ORDEN.renglones[0], recibido: '2.00' }],
      recepciones: [
        {
          id: 1,
          fecha: '2026-12-26',
          remision: 'R-88',
          notas: 'Un bulto roto',
          recibio: 'sec',
          creada: ORDEN.creada,
          recibidos: [{ nombre: 'Cemento', unidad: 'bulto', cantidad: '2.00' }],
        },
      ],
    })
    expect(await screen.findByText('Llegó 2 de 3')).toBeInTheDocument()
    expect(screen.getByText('Un bulto roto')).toBeInTheDocument()
    expect(screen.getByText('Falta lo demás')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancelar la orden' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar recepción' }))
    expect(screen.getByLabelText('Cemento')).toHaveValue(1)
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    fireEvent.click(screen.getByRole('button', { name: 'Quitar la última recepción' }))
    await waitFor(() => expect(enviadas).toEqual([{ ruta: '/ordenes/7/deshacer/', cuerpo: {} }]))
  })
})

describe('Productos y servicios', () => {
  it('es una sola lista: lo que se vende y lo que se compra', async () => {
    const enviadas = abrir('/productos')
    expect(await screen.findByText('N.º CEM-01. Se compra, por bulto')).toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: 'Cobrar Cemento' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Se vende' }))
    expect(screen.queryByText('Cemento')).not.toBeInTheDocument()
    expect(screen.getByText('$500.00. Clave 8. Para alumnos')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Se compra' }))
    fireEvent.click(screen.getByRole('button', { name: 'Editar Cemento' }))
    expect(
      await screen.findByText('Su n.º: AC-9. $210.00 sin IVA, 26 dic 2026'),
    ).toBeInTheDocument()
    // El precio y la clave solo se piden si se va a vender.
    expect(screen.queryByLabelText('Precio')).not.toBeInTheDocument()
    fireEvent.click(screen.getByLabelText(/^Se vende/))
    escribir('Precio', '250')
    escribir('Clave (del 1 al 99)', '9')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(enviadas).toHaveLength(1))
    expect(enviadas[0]).toMatchObject({
      ruta: '/productos/1/',
      cuerpo: { activo: true, se_compra: true, precio: '250', clave: '9', unidad: 'bulto' },
    })
  })

  it('lo que solo se compra se guarda sin precio ni clave', async () => {
    const enviadas = abrir('/productos')
    fireEvent.click(await screen.findByRole('button', { name: 'Editar Cemento' }))
    escribir('Nombre', 'Cemento gris')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(enviadas).toHaveLength(1))
    expect(enviadas[0].cuerpo).toEqual({
      nombre: 'Cemento gris',
      numero: 'CEM-01',
      unidad: 'bulto',
      se_compra: true,
      activo: false,
    })
  })
})

describe('Proveedores', () => {
  it('se completan sus datos', async () => {
    const enviadas = abrir('/proveedores')
    expect(await screen.findByText('Faltan sus datos')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Editar Aceros del Norte' }))
    escribir('RFC (opcional)', 'ano010101ab1')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se guardó «Aceros del Norte».')
    expect(enviadas[0]).toMatchObject({
      ruta: '/proveedores/4/',
      cuerpo: { rfc: 'ANO010101AB1' },
    })
  })
})
