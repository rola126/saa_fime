import { useEffect, useState } from 'react'

/** El valor, ya que se dejó de escribir: para no consultar en cada letra. */
export function useEspera<T>(valor: T, ms = 300): T {
  const [quieto, setQuieto] = useState(valor)
  useEffect(() => {
    const reloj = setTimeout(() => setQuieto(valor), ms)
    return () => clearTimeout(reloj)
  }, [valor, ms])
  return quieto
}
