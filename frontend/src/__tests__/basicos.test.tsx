import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ApiError } from '../api/client'
import PagoBadge from '../components/PagoBadge'

describe('ApiError', () => {
  it('extrae el primer mensaje por campo', () => {
    const e = new ApiError(400, { recibo: ['Obligatorio'], detail: 'x' })
    expect(e.campos()).toEqual({ recibo: 'Obligatorio' })
  })
})

describe('PagoBadge', () => {
  it('muestra la etiqueta legible del estado', () => {
    render(<PagoBadge estado="pendiente" />)
    expect(screen.getByText('No pagado')).toBeInTheDocument()
  })
})
