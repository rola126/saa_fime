import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { CampoTipo } from '../api/types'
import CampoDinamico from '../components/CampoDinamico'

const semestre: CampoTipo = {
  clave: 'semestre',
  etiqueta: 'Semestre que cursa',
  tipo: 'semestre',
  opciones: [],
  requerido: true,
}

describe('CampoDinamico', () => {
  it('semestre: ofrece 1..N de la carrera elegida', () => {
    render(
      <CampoDinamico
        campo={semestre}
        valor=""
        carrera={{ id: 1, nombre: 'IME', duracion_semestres: 9 }}
        onChange={() => {}}
      />,
    )
    expect(screen.getByRole('option', { name: '1 de 9' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: '9 de 9' })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: '10 de 9' })).toBeNull()
  })

  it('semestre: está deshabilitado hasta elegir carrera', () => {
    render(<CampoDinamico campo={semestre} valor="" carrera={undefined} onChange={() => {}} />)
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
    }
    render(<CampoDinamico campo={campo} valor="" carrera={undefined} onChange={onChange} />)
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'irregular' } })
    expect(onChange).toHaveBeenCalledWith('irregular')
  })

  it('campo opcional se marca como tal', () => {
    const campo: CampoTipo = { ...semestre, tipo: 'texto', requerido: false }
    render(<CampoDinamico campo={campo} valor="" carrera={undefined} onChange={() => {}} />)
    expect(screen.getByText('(opcional)')).toBeInTheDocument()
  })
})
