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
})
