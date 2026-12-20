import { describe, expect, it } from 'vitest'
import { esCorreoDelDominio } from '../utils/correo'

describe('esCorreoDelDominio', () => {
  it('acepta solo el dominio exacto, sin importar mayúsculas ni espacios', () => {
    expect(esCorreoDelDominio('a@uadec.edu.mx')).toBe(true)
    expect(esCorreoDelDominio('  Nombre.Apellido@UADEC.EDU.MX ')).toBe(true)
  })

  it('rechaza otros dominios, subdominios y engaños', () => {
    for (const malo of [
      '',
      'a@gmail.com',
      'a@mail.uadec.edu.mx',
      'a@uadec.edu.mx.evil.com',
      'a@xuadec.edu.mx',
      '@uadec.edu.mx',
      'uadec.edu.mx',
      'a@b@uadec.edu.mx',
      'uadec.edu.mx@gmail.com',
    ]) {
      expect(esCorreoDelDominio(malo), malo).toBe(false)
    }
  })

  it('acepta otro dominio si el servidor lo indica', () => {
    expect(esCorreoDelDominio('a@fime.test', 'fime.test')).toBe(true)
    expect(esCorreoDelDominio('a@uadec.edu.mx', 'fime.test')).toBe(false)
  })
})
