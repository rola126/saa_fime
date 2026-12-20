import { describe, expect, it } from 'vitest'
import { numeroWhatsapp, urlWhatsapp } from '../utils/whatsapp'

describe('numeroWhatsapp', () => {
  it('con 10 dígitos supone México (52)', () => {
    expect(numeroWhatsapp('8661234567')).toBe('528661234567')
    expect(numeroWhatsapp('866 123 4567')).toBe('528661234567')
    expect(numeroWhatsapp('(866) 123-4567')).toBe('528661234567')
  })

  it('respeta la lada del país si ya viene', () => {
    expect(numeroWhatsapp('+52 866 123 4567')).toBe('528661234567')
    expect(numeroWhatsapp('0052 866 123 4567')).toBe('528661234567')
    expect(numeroWhatsapp('+1 555 123 4567')).toBe('15551234567')
  })

  it('el formato antiguo de celular (521…) se normaliza a 52…', () => {
    expect(numeroWhatsapp('+52 1 866 123 4567')).toBe('528661234567')
  })

  it('rechaza lo que no parece un teléfono', () => {
    for (const malo of ['', 'abc', '123', '866123456', '1'.repeat(16)]) {
      expect(numeroWhatsapp(malo), malo).toBeNull()
    }
  })
})

describe('urlWhatsapp', () => {
  it('arma el enlace con el mensaje codificado', () => {
    expect(urlWhatsapp('866 123 4567', 'Hola & adiós: 100%')).toBe(
      'https://wa.me/528661234567?text=Hola%20%26%20adi%C3%B3s%3A%20100%25',
    )
  })

  it('sin número válido no hay enlace', () => {
    expect(urlWhatsapp('12', 'Hola')).toBeNull()
  })
})
