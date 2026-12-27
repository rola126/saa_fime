import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  FacturaDeCompra,
  OrdenDeCompra,
  PagoAProveedor,
  Producto,
  Requisicion,
} from '../api/types'
import Avisos from '../components/administracion/Avisos'
import Conceptos from '../pages/administracion/Conceptos'
import Compras from '../pages/Compras'
import Proveedores from '../pages/Proveedores'
import Requisiciones from '../pages/Requisiciones'

vi.mock('../api/foto', async (original) => ({
  ...(await original<typeof import('../api/foto')>()),
  // jsdom no abre imágenes: aquí basta saber cuál se mandó.
  reducirFoto: (archivo: File) =>
    archivo.name === 'rota.jpg' ? Promise.reject(new Error()) : Promise.resolve(archivo.name),
}))

let autoriza: boolean
let maneja = true
let yo = 'sec'
vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    perfil: {
      username: yo,
      es_admin: false,
      modulos: ['compras'],
      permisos: { autoriza_compras: autoriza, maneja_compras: maneja },
    },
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
      requerido: null,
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
  cambiada_por: null,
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
  facturas: [],
  cuenta: 'sin_factura',
  pagos_sin_factura: [],
  por_facturar: '730.80',
  valor_recibido: '0.00',
  facturado: '0.00',
  pagado: '0.00',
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
const FACTURA: FacturaDeCompra = {
  id: 5,
  folio: 'F-88',
  folio_fiscal: '5F0C2E1A-0000-4000-8000-00000000ABCD',
  metodo: 'PUE',
  fecha: '2026-12-26',
  total: '730.80',
  saldo: '730.80',
  guardada_por: 'sec',
  guardada: ORDEN.creada,
  enlace_sat: 'https://verificacfdi.facturaelectronica.sat.gob.mx/default.aspx?id=5F0C2E1A',
  verificada: ORDEN.creada,
  verificada_por: 'sec',
  motivo_anulacion: '',
  anulado_por: null,
  anulado: null,
  pagos: [],
}
const PAGO: PagoAProveedor = {
  id: 8,
  fecha: '2026-12-26',
  monto: '730.80',
  medio: 'transferencia',
  clave: 'RASTREO-1',
  motivo: '',
  pagado_por: 'sec',
  registrado: ORDEN.creada,
  en_banco: null,
  complemento: null,
  espera_complemento: false,
  motivo_anulacion: '',
  anulado_por: null,
  anulado: null,
}
const POR_PAGAR: OrdenDeCompra = {
  ...PEDIDA,
  situacion: 'recibida',
  recibida: '2026-12-26',
  valor_recibido: '730.80',
  cuenta: 'por_pagar',
  facturado: '730.80',
  por_facturar: '0.00',
  facturas: [FACTURA],
}
const PEDIDO = { id: 3, folio: 'SC-0003', motivo: 'Arreglar la banqueta', pidio: 'ana' }
/** El cemento ya tiene orden; los guantes, no. */
const REQUISICION: Requisicion = {
  id: 3,
  folio: 'SC-0003',
  motivo: 'Arreglar la banqueta',
  situacion: 'por_atender',
  creada: ORDEN.creada,
  creada_por: 'ana',
  renglones: [
    {
      id: 51,
      nombre: 'Cemento',
      unidad: 'bulto',
      cantidad: '3.00',
      situacion: 'pedida',
      comprado: {
        id: 31,
        orden: 7,
        folio: 'OC-0007',
        proveedor: 'Aceros del Norte',
        nombre: 'Cemento gris',
        unidad: 'bulto',
        cantidad: '3.00',
        recibido: '0.00',
      },
      motivo: '',
      descarto: null,
      descartado: null,
    },
    {
      id: 52,
      nombre: 'Guantes',
      unidad: 'par',
      cantidad: '4.00',
      situacion: 'por_atender',
      comprado: null,
      motivo: '',
      descarto: null,
      descartado: null,
    },
  ],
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
  en_cuenta: false,
  cada_ciclo: false,
  en_parcialidades: false,
  se_entrega: false,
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
      const cuerpo =
        init.body instanceof FormData
          ? Object.fromEntries(init.body)
          : JSON.parse(init.body as string)
      enviadas.push({ ruta: url, cuerpo })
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
    if (url.startsWith('/requisiciones/')) cuerpo = REQUISICION
    if (url.startsWith('/requisiciones/?')) cuerpo = { count: 1, results: [REQUISICION] }
    if (url.endsWith('/facturar/')) cuerpo = POR_PAGAR
    if (url.startsWith('/ordenes/?')) cuerpo = { count: 1, results: [orden] }
    return Promise.resolve(new Response(JSON.stringify(cuerpo)))
  })
  render(
    <MemoryRouter initialEntries={[ruta]}>
      <Avisos>
        <Routes>
          <Route path="/compras/:id?" element={<Compras />} />
          <Route path="/requisiciones/:id?" element={<Requisiciones />} />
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

afterEach(() => {
  vi.restoreAllMocks()
  maneja = true
  yo = 'sec'
})

describe('Solicitudes de compra', () => {
  it('un área pide lo que necesita y para qué', async () => {
    maneja = autoriza = false
    yo = 'ana'
    const enviadas = abrir('/requisiciones/nueva')
    await waitFor(() => expect(document.querySelector('#productos')?.children).toHaveLength(1))
    escribir('Para qué se necesita', 'Arreglar la banqueta')
    escribir('Qué se necesita', 'cemento')
    expect(screen.getByLabelText('Unidad')).toHaveValue('bulto')
    escribir('Cantidad', '3')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    // No compra: solo ve en qué va lo suyo.
    expect(await screen.findByText('Ya la tiene el proveedor')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Hacer la orden' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'OC-0007' })).not.toBeInTheDocument()
    expect(enviadas).toEqual([
      {
        ruta: '/requisiciones/',
        cuerpo: {
          motivo: 'Arreglar la banqueta',
          renglones: [{ nombre: 'cemento', cantidad: '3', unidad: 'bulto' }],
        },
      },
    ])
  })

  it('quien lo pidió confirma lo que llegó, sin cerrar la orden', async () => {
    maneja = autoriza = false
    yo = 'ana'
    const enviadas = abrir('/requisiciones/3')
    fireEvent.click(await screen.findByRole('button', { name: 'Confirmar lo que llegó' }))
    escribir('Cemento gris', '2')
    escribir('Qué día llegó', '2026-12-26')
    expect(screen.queryByLabelText(/ya no va a llegar/)).not.toBeInTheDocument()
    // La evidencia de que un servicio se hizo; la que no se puede leer no se manda.
    const elegir = (...nombres: string[]) =>
      fireEvent.change(screen.getByLabelText('Fotos (opcional)'), {
        target: { files: nombres.map((n) => new File(['x'], n, { type: 'image/jpeg' })) },
      })
    elegir('antes.jpg', 'rota.jpg')
    await screen.findByText(/No se pudo leer la imagen/)
    elegir('durante.jpg', 'despues.jpg') // se suman a las que ya están
    fireEvent.click(await screen.findByRole('button', { name: 'Quitar la foto 2' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar' }))
    await screen.findByText('Se anotó lo que llegó de OC-0007.')
    expect(enviadas).toMatchObject([
      {
        ruta: '/requisiciones/3/recibir/',
        cuerpo: {
          orden: 7,
          cerrar: false,
          fotos: ['antes.jpg', 'despues.jpg'],
          renglones: [{ id: 31, cantidad: '2' }],
        },
      },
    ])
  })

  it('quien compra hace la orden con lo que falta, y solo pone proveedor y costo', async () => {
    autoriza = false
    const enviadas = abrir('/requisiciones/3')
    fireEvent.click(await screen.findByRole('button', { name: 'Hacer la orden' }))
    expect(await screen.findByLabelText('Producto o servicio')).toHaveValue('Guantes')
    escribir('Proveedor', 'Ferretera')
    escribir('Costo sin IVA', '45')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(enviadas).toHaveLength(1))
    expect(enviadas[0]).toMatchObject({
      ruta: '/ordenes/',
      cuerpo: {
        renglones: [
          { requerido: 52, nombre: 'Guantes', unidad: 'par', cantidad: '4', costo: '45' },
        ],
      },
    })
  })

  it('o dice por qué no se compra; lo que pidió otro, no lo recibe', async () => {
    autoriza = false
    const enviadas = abrir('/requisiciones/3')
    fireEvent.click(await screen.findByRole('button', { name: 'No se va a comprar' }))
    expect(screen.queryByRole('button', { name: /^Confirmar/ })).not.toBeInTheDocument()
    expect(screen.getByText(/todavía no tiene orden: Guantes/)).toBeInTheDocument()
    escribir('¿Por qué ya no se compra?', 'Hay en bodega')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByText('Se anotó que ya no se va a comprar.')
    expect(enviadas).toEqual([
      { ruta: '/requisiciones/3/descartar/', cuerpo: { motivo: 'Hay en bodega' } },
    ])
  })
})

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
              requerido: null,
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

  it('al cambiar de proveedor cambian su número y su costo, menos lo escrito a mano', async () => {
    autoriza = false
    abrir('/compras/nueva')
    await waitFor(() => expect(document.querySelector('#productos')?.children).toHaveLength(1))
    escribir('Producto o servicio', 'Cemento')
    expect(screen.getByLabelText('Costo sin IVA')).toHaveValue(null)
    escribir('Proveedor', 'Aceros del Norte')
    await waitFor(() => expect(screen.getByLabelText('Costo sin IVA')).toHaveValue(210))
    escribir('Costo sin IVA', '199')
    escribir('Proveedor', 'Otro')
    await waitFor(() => expect(screen.getByLabelText('N.º del proveedor')).toHaveValue(''))
    expect(screen.getByLabelText('Costo sin IVA')).toHaveValue(199)
  })

  it('dice qué está mal en un renglón, con palabras', async () => {
    abrir('/compras/nueva', ORDEN, { renglones: [{}, { nombre: ['No se puede imprimir: 🙂'] }] })
    escribir('Proveedor', 'x')
    fireEvent.submit(screen.getByRole('form', { name: 'Nueva orden de compra' }))
    expect(await screen.findByText('No se puede imprimir: 🙂')).toBeInTheDocument()
  })

  it('nadie autoriza lo que hizo o pidió', async () => {
    autoriza = true
    abrir('/compras/7')
    expect(await screen.findByText(/Tú la hiciste, la cambiaste o la pediste/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Autorizar' })).not.toBeInTheDocument()
  })

  it('lo que pidió otra persona no lo recibe quien compra', async () => {
    autoriza = false
    const suyo = { ...ORDEN.renglones[0], requerido: 51, pedido: PEDIDO }
    abrir('/compras/7', { ...PEDIDA, renglones: [suyo] })
    expect(
      await screen.findByText('Lo que se pidió lo confirma quien lo pidió: ana.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'SC-0003' })).toHaveAttribute(
      'href',
      '/requisiciones/3',
    )
    expect(screen.queryByRole('button', { name: 'Confirmar recepción' })).not.toBeInTheDocument()
  })

  it('pero sí cierra la orden si lo demás no va a llegar', async () => {
    autoriza = false
    const suyo = { ...ORDEN.renglones[0], requerido: 51, pedido: PEDIDO, recibido: '1.00' }
    const enviadas = abrir('/compras/7', { ...PEDIDA, situacion: 'parcial', renglones: [suyo] })
    fireEvent.click(await screen.findByRole('button', { name: 'No va a llegar lo demás' }))
    escribir('Qué día se supo', '2026-12-26')
    escribir('¿Por qué ya no va a llegar?', 'Ya no lo fabrican')
    fireEvent.click(screen.getByRole('button', { name: 'Confirmar' }))
    await screen.findByText('Se cerró OC-0007.')
    expect(enviadas[0].cuerpo).toMatchObject({ cerrar: true, renglones: [] })
  })

  it('quien autoriza lo hace sobre lo que vio', async () => {
    autoriza = true
    yo = 'jefa'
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
        fotos: [],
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
          fotos: [21, 22],
          recibidos: [{ nombre: 'Cemento', unidad: 'bulto', cantidad: '2.00' }],
        },
      ],
    })
    expect(await screen.findByText('Llegó 2 de 3')).toBeInTheDocument()
    expect(screen.getByText('Un bulto roto')).toBeInTheDocument()
    expect(await screen.findAllByRole('img', { name: /de la entrega/ })).toHaveLength(2)
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      '/api/compras/ordenes/7/fotos/22/',
      expect.anything(),
    )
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

describe('Factura y pago', () => {
  const papel = new File(['%PDF-1.4'], 'papel.pdf', { type: 'application/pdf' })
  const elegir = (campo: string, archivo = papel) =>
    fireEvent.change(screen.getByLabelText(campo), { target: { files: [archivo] } })

  it('quien autoriza sabe que con eso se pide y se paga', async () => {
    autoriza = true
    yo = 'jefa'
    abrir('/compras/7')
    expect(await screen.findByText(/pedir y pagar, hasta \$730\.80/)).toBeInTheDocument()
    expect(screen.queryByText('Factura y pago')).not.toBeInTheDocument()
  })

  it('la factura se guarda con su XML y su PDF, sin copiar nada', async () => {
    autoriza = false
    const enviadas = abrir('/compras/7', {
      ...POR_PAGAR,
      facturas: [],
      facturado: '0.00',
      cuenta: 'sin_factura',
    })
    expect(await screen.findByText('Falta su factura')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Guardar la factura' }))
    const xml = new File(['<cfdi/>'], 'f.xml', { type: 'text/xml' })
    elegir('El XML', xml)
    elegir('El PDF')
    fireEvent.submit(screen.getByRole('form', { name: 'Guardar la factura del proveedor' }))
    await screen.findByText('Quedó guardada la factura F-88, de $730.80. Falta su pago.')
    expect(enviadas).toEqual([{ ruta: '/ordenes/7/facturar/', cuerpo: { archivo: papel, xml } }])
  })

  it('se registra su pago, y si no ha llegado pide el motivo', async () => {
    autoriza = false
    const enviadas = abrir('/compras/7', {
      ...POR_PAGAR,
      situacion: 'pedida',
      recibida: null,
      valor_recibido: '0.00',
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Registrar pago' }))
    escribir('Cuánto se pagó', '300')
    // De la cuenta solo salen pagos: nunca efectivo.
    expect(screen.queryByRole('option', { name: 'Efectivo' })).not.toBeInTheDocument()
    escribir('Cómo se pagó', 'cheque')
    escribir('Número de cheque', '101')
    escribir('¿Por qué se paga antes de que llegue?', 'Pide anticipo')
    elegir('El comprobante')
    const forma = screen.getByRole('form', { name: 'Registrar el pago de la factura F-88' })
    fireEvent.submit(forma)
    await screen.findByText('Quedó registrado el pago de la factura F-88.')
    expect(enviadas).toMatchObject([
      {
        ruta: '/ordenes/7/pagar/',
        cuerpo: {
          factura: '5',
          monto: '300',
          medio: 'cheque',
          clave: '101',
          motivo: 'Pide anticipo',
        },
      },
    ])
  })

  it('pagada prende la lámpara; un pago se anula con su motivo', async () => {
    autoriza = false
    const pagada: OrdenDeCompra = {
      ...POR_PAGAR,
      cuenta: 'pagada',
      pagado: '730.80',
      facturas: [{ ...FACTURA, saldo: '0.00', pagos: [PAGO] }],
    }
    const enviadas = abrir('/compras/7', pagada)
    const lampara = (await screen.findByText('Recibida y pagada')).closest('li')
    expect(lampara).toHaveClass('cerrado')
    expect(screen.queryByRole('button', { name: 'Registrar pago' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Anular el pago' }))
    escribir('¿Por qué se anula?', 'Lo regresó el banco')
    fireEvent.click(screen.getByRole('button', { name: 'Anular' }))
    await screen.findByText('Se anuló el pago.')
    expect(enviadas).toEqual([
      { ruta: '/ordenes/7/anular_pago/', cuerpo: { id: 8, motivo: 'Lo regresó el banco' } },
    ])
  })

  it('un pago que ya se vio en el banco no se anula ahí', async () => {
    autoriza = false
    const pagos = [{ ...PAGO, en_banco: '2026-12-27' }]
    abrir('/compras/7', { ...POR_PAGAR, facturas: [{ ...FACTURA, saldo: '0.00', pagos }] })
    await screen.findByText('Conciliado: salió del banco el 27 dic 2026.')
    expect(screen.queryByRole('button', { name: 'Anular el pago' })).not.toBeInTheDocument()
  })

  it('se puede pagar antes de que llegue la factura', async () => {
    autoriza = false
    const sinFactura: OrdenDeCompra = { ...POR_PAGAR, cuenta: 'sin_factura', facturas: [] }
    const enviadas = abrir('/compras/7', { ...sinFactura, facturado: '0', por_facturar: '730.80' })
    fireEvent.click(await screen.findByRole('button', { name: 'Pagar antes de la factura' }))
    expect(screen.getByLabelText('Cuánto se pagó')).toHaveValue(730.8)
    fireEvent.change(screen.getByLabelText('Clave de rastreo'), { target: { value: 'R-1' } })
    elegir('El comprobante')
    fireEvent.submit(screen.getByRole('form', { name: 'Registrar un pago antes de la factura' }))
    await screen.findByText('Quedó registrado el pago. Falta su factura.')
    expect(enviadas).toMatchObject([
      { ruta: '/ordenes/7/pagar/', cuerpo: { monto: '730.80', clave: 'R-1' } },
    ])
    expect(enviadas[0].cuerpo).not.toHaveProperty('factura')
    cleanup()
    vi.restoreAllMocks()
    abrir('/compras/7', { ...sinFactura, pagado: '730.80', pagos_sin_factura: [PAGO] })
    await screen.findByText('Ya se pagó y falta su factura')
    expect(screen.getByRole('group', { name: 'Pago de $730.80' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pagar antes de la factura' })).toBeNull()
  })

  it('cada factura lleva su comprobante de vigencia', async () => {
    autoriza = false
    const orden = (verificada: string | null): OrdenDeCompra => ({
      ...POR_PAGAR,
      cuenta: 'pagada',
      facturas: [{ ...FACTURA, saldo: '0.00', pagos: [PAGO], verificada }],
    })
    const enviadas = abrir('/compras/7', orden(null))
    await screen.findByText('Falta su comprobante de vigencia.')
    expect(screen.getByText('Recibida y pagada').closest('li')).not.toHaveClass('cerrado')
    fireEvent.click(screen.getByRole('button', { name: 'Verificar en el SAT' }))
    expect(screen.getByRole('link', { name: 'Abrir la página del SAT' })).toHaveAttribute(
      'href',
      FACTURA.enlace_sat,
    )
    elegir('El comprobante de vigencia')
    fireEvent.submit(screen.getByRole('form', { name: 'Verificar la factura F-88 en el SAT' }))
    await screen.findByText('Quedó guardada la vigencia de la factura F-88.')
    expect(enviadas).toEqual([
      { ruta: '/ordenes/7/verificar/', cuerpo: { factura: '5', archivo: papel } },
    ])
    cleanup()
    vi.restoreAllMocks()
    abrir('/compras/7', orden(ORDEN.creada))
    expect(await screen.findByRole('button', { name: 'Ver la vigencia' })).toBeInTheDocument()
    expect(screen.queryByText('Falta su comprobante de vigencia.')).not.toBeInTheDocument()
    expect(screen.getByText('Recibida y pagada').closest('li')).toHaveClass('cerrado')
  })

  it('la que no es de contado espera el complemento de cada pago', async () => {
    autoriza = false
    const orden = (pago: Partial<PagoAProveedor>): OrdenDeCompra => ({
      ...POR_PAGAR,
      cuenta: 'pagada',
      facturas: [{ ...FACTURA, metodo: 'PPD', saldo: '0.00', pagos: [{ ...PAGO, ...pago }] }],
    })
    const enviadas = abrir('/compras/7', orden({ espera_complemento: true }))
    await screen.findByText('Se paga después o en parcialidades (PPD)')
    expect(screen.getByText('Recibida y pagada').closest('li')).not.toHaveClass('cerrado')
    fireEvent.click(screen.getByRole('button', { name: 'Guardar el complemento' }))
    const xml = new File(['<cfdi/>'], 'c.xml', { type: 'text/xml' })
    elegir('El XML', xml)
    elegir('El PDF')
    fireEvent.submit(screen.getByRole('form', { name: 'Guardar el complemento de pago' }))
    await screen.findByText('Quedó guardado el complemento de pago.')
    expect(enviadas).toEqual([
      { ruta: '/ordenes/7/complementar/', cuerpo: { archivo: papel, xml } },
    ])
    cleanup()
    vi.restoreAllMocks()
    abrir('/compras/7', orden({ complemento: 3 }))
    expect(await screen.findByRole('button', { name: 'Ver el complemento' })).toBeInTheDocument()
    expect(screen.queryByText('Falta su complemento de pago.')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Anular la factura' })).not.toBeInTheDocument()
    expect(screen.getByText('Recibida y pagada').closest('li')).toHaveClass('cerrado')
  })

  it('una de contado no pide complemento', async () => {
    autoriza = false
    abrir('/compras/7', { ...POR_PAGAR, facturas: [{ ...FACTURA, pagos: [PAGO] }] })
    await screen.findByText('De contado (PUE)')
    expect(screen.queryByRole('button', { name: 'Guardar el complemento' })).toBeNull()
  })

  it('quien autoriza ve los papeles, pero no paga ni anula', async () => {
    autoriza = true
    maneja = false
    yo = 'jefa'
    abrir('/compras/7', POR_PAGAR)
    expect(await screen.findByRole('button', { name: 'Ver la factura' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Bajar el XML' })).toBeInTheDocument()
    for (const name of ['Registrar pago', 'Anular la factura'])
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  })
})
