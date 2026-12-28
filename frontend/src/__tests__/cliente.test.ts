import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'

afterEach(() => vi.unstubAllGlobals())

it('una respuesta vacía del servidor no es un error', async () => {
  vi.stubGlobal('fetch', () => Promise.resolve(new Response(null, { status: 204 })))
  await expect(api.post('/algo/', {})).resolves.toBeUndefined()
  await expect(api.patch('/algo/', {})).resolves.toBeUndefined()
})
