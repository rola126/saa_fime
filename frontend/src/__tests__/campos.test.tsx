import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { CampoTipo } from '../api/types'
import { valoresIniciales } from '../api/campos'
import CampoDinamico from '../components/CampoDinamico'

const semestre: CampoTipo = {
  clave: 'semestre',
  etiqueta: 'Semestre que cursa',
  tipo: 'semestre',
  opciones: [],
  requerido: true,
  valor_inicial: '',
}

describe('CampoDinamico', () => {
  it('semestre: ofrece 1..N de la carrera elegida', () => {
    render(<CampoDinamico campo={semestre} valor="" duracion={9} onChange={() => {}} />)
    expect(screen.getByRole('option', { name: '1 de 9' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: '9 de 9' })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: '10 de 9' })).toBeNull()
  })

  it('semestre: está deshabilitado hasta elegir carrera y plan', () => {
    render(<CampoDinamico campo={semestre} valor="" duracion={undefined} onChange={() => {}} />)
    expect(screen.getByRole('combobox')).toBeDisabled()
  })

  it('elección: avisa el valor elegido', () => {
    const onChange = vi.fn()
    const campo: CampoTipo = {
      clave: 'situacion',
      etiqueta: 'Situación',
      tipo: 'eleccion',
      opciones: ['regular', 'irregular'],
      requerido: true,
      valor_inicial: '',
    }
    render(<CampoDinamico campo={campo} valor="" duracion={undefined} onChange={onChange} />)
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'irregular' } })
    expect(onChange).toHaveBeenCalledWith('irregular')
  })

  it('campo opcional se marca como tal', () => {
    const campo: CampoTipo = { ...semestre, tipo: 'texto', requerido: false }
    render(<CampoDinamico campo={campo} valor="" duracion={undefined} onChange={() => {}} />)
    expect(screen.getByText('(opcional)')).toBeInTheDocument()
  })
})

describe('valoresIniciales', () => {
  it('prellena solo los campos que traen un texto inicial', () => {
    const dirigida: CampoTipo = {
      ...semestre,
      clave: 'dirigida_a',
      tipo: 'texto',
      requerido: false,
      valor_inicial: 'A quien corresponda',
    }
    expect(valoresIniciales([dirigida, semestre])).toEqual({ dirigida_a: 'A quien corresponda' })
    expect(valoresIniciales([])).toEqual({})
  })

  it('el campo prellenado se puede borrar para omitirlo', () => {
    const onChange = vi.fn()
    const campo: CampoTipo = {
      ...semestre,
      clave: 'dirigida_a',
      etiqueta: 'Dirigida a',
      tipo: 'texto',
      requerido: false,
      valor_inicial: 'A quien corresponda',
    }
    render(
      <CampoDinamico
        campo={campo}
        valor="A quien corresponda"
        duracion={undefined}
        onChange={onChange}
      />,
    )
    fireEvent.change(screen.getByDisplayValue('A quien corresponda'), { target: { value: '' } })
    expect(onChange).toHaveBeenCalledWith('')
  })

  it('mes y año: junta los dos controles como AAAA-MM', () => {
    const onChange = vi.fn()
    const campo: CampoTipo = {
      ...semestre,
      clave: 'egreso',
      etiqueta: 'Mes y año de egreso',
      tipo: 'mes_anio',
    }
    render(<CampoDinamico campo={campo} valor="" duracion={undefined} onChange={onChange} />)
    fireEvent.change(screen.getByLabelText('Mes y año de egreso: mes'), { target: { value: '06' } })
    expect(onChange).toHaveBeenLastCalledWith('-06') // aún falta el año
    fireEvent.change(screen.getByLabelText('Mes y año de egreso: año'), {
      target: { value: '2026' },
    })
    expect(onChange).toHaveBeenLastCalledWith('2026-')
  })

  it('mes y año: muestra el valor guardado y completa la pareja', () => {
    const onChange = vi.fn()
    const campo: CampoTipo = { ...semestre, clave: 'egreso', etiqueta: 'Egreso', tipo: 'mes_anio' }
    render(<CampoDinamico campo={campo} valor="2026-06" duracion={undefined} onChange={onChange} />)
    expect(screen.getByLabelText('Egreso: mes')).toHaveValue('06')
    expect(screen.getByLabelText('Egreso: año')).toHaveValue(2026)
    fireEvent.change(screen.getByLabelText('Egreso: mes'), { target: { value: '12' } })
    expect(onChange).toHaveBeenLastCalledWith('2026-12')
  })

  it('ciclo: se elige cuál de los dos y su año', () => {
    const onChange = vi.fn()
    const campo: CampoTipo = { ...semestre, clave: 'ultima', etiqueta: 'Última', tipo: 'ciclo' }
    render(<CampoDinamico campo={campo} valor="2026-2" duracion={undefined} onChange={onChange} />)
    expect(screen.getByLabelText('Última: ciclo')).toHaveDisplayValue('Agosto – diciembre')
    expect(screen.getByLabelText('Última: año')).toHaveValue(2026)
    fireEvent.change(screen.getByLabelText('Última: ciclo'), { target: { value: '1' } })
    expect(onChange).toHaveBeenLastCalledWith('2026-1')
  })

  it('promedio: acepta de 0 a 100 con dos decimales y avisa el valor', () => {
    const onChange = vi.fn()
    const campo: CampoTipo = {
      ...semestre,
      clave: 'promedio',
      etiqueta: 'Promedio',
      tipo: 'promedio',
    }
    render(<CampoDinamico campo={campo} valor="" duracion={undefined} onChange={onChange} />)
    const control = screen.getByLabelText('Promedio')
    expect(control).toHaveAttribute('type', 'number')
    expect(control).toHaveAttribute('min', '0')
    expect(control).toHaveAttribute('max', '100')
    expect(control).toHaveAttribute('step', '0.01')
    expect(control).toBeRequired()
    fireEvent.change(control, { target: { value: '88.14' } })
    expect(onChange).toHaveBeenLastCalledWith('88.14')
  })

  it('mes y año: sin valor no manda nada y ambos controles son obligatorios', () => {
    const campo: CampoTipo = { ...semestre, clave: 'egreso', etiqueta: 'Egreso', tipo: 'mes_anio' }
    render(<CampoDinamico campo={campo} valor="" duracion={undefined} onChange={() => {}} />)
    expect(screen.getByLabelText('Egreso: mes')).toBeRequired()
    expect(screen.getByLabelText('Egreso: año')).toBeRequired()
    expect(screen.getByLabelText('Egreso: año')).toHaveValue(null)
  })
})
