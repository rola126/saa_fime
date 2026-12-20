import { describe, expect, it } from 'vitest'
import { direccionCompleta, limpiarUsuario, usuarioValido } from '../utils/correo'

describe('limpiarUsuario', () => {
  it('quita espacios', () => {
    expect(limpiarUsuario('  juan perez ')).toBe('juanperez')
  })

  it('si pegan la dirección completa de nuestro dominio, deja solo la parte de antes del @', () => {
    expect(limpiarUsuario('juan.perez@uadec.edu.mx')).toBe('juan.perez')
    expect(limpiarUsuario('Juan.Perez@UADEC.EDU.MX')).toBe('Juan.Perez')
  })

  it('no toca otras direcciones (se rechazan después, no se cambian en silencio)', () => {
    for (const ajena of ['a@gmail.com', 'a@mail.uadec.edu.mx', 'a@uadec.edu.mx.evil.com']) {
      expect(limpiarUsuario(ajena), ajena).toBe(ajena)
    }
  })

  it('usa el dominio que indique el servidor', () => {
    expect(limpiarUsuario('a@fime.test', 'fime.test')).toBe('a')
    expect(limpiarUsuario('a@uadec.edu.mx', 'fime.test')).toBe('a@uadec.edu.mx')
  })
})

describe('usuarioValido', () => {
  it('acepta nombres de usuario normales', () => {
    for (const bien of ['juan', 'juan.perez', 'a1234567', 'ana_maria-lopez', 'jp+fime']) {
      expect(usuarioValido(bien), bien).toBe(true)
    }
  })

  it('rechaza lo vacío, el @ y los caracteres raros', () => {
    for (const mal of [
      '',
      'a@b',
      'a@uadec.edu.mx',
      'a b',
      'a/b',
      '.juan',
      'juan.',
      'a..b',
      'ñandú',
    ]) {
      expect(usuarioValido(mal), mal).toBe(false)
    }
  })
})

describe('direccionCompleta', () => {
  it('une usuario y dominio en minúsculas', () => {
    expect(direccionCompleta('Juan.Perez')).toBe('juan.perez@uadec.edu.mx')
    expect(direccionCompleta('X', 'FIME.test')).toBe('x@fime.test')
  })
})
