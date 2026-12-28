/**
 * Cliente HTTP de la API. Guarda el token de acceso en memoria y el de
 * renovación en sessionStorage (se borra al cerrar la pestaña).
 */
const BASE = import.meta.env.VITE_API_URL ?? '/api'
const REFRESH_KEY = 'refresh_token'

/** Evento de `window`: el servidor ya no acepta la sesión y hay que volver a entrar. */
export const SESION_CADUCADA = 'sesion-caducada'

let accessToken: string | null = null

export class ApiError extends Error {
  status: number
  detalle: Record<string, unknown>

  constructor(status: number, detalle: Record<string, unknown>) {
    // El 401 llega con textos en inglés y claves internas: se traduce aquí, para toda la app.
    if (status === 401) detalle = { detail: 'Tu sesión había terminado. Vuelve a intentarlo.' }
    super(typeof detalle.detail === 'string' ? detalle.detail : `Error ${status}`)
    this.status = status
    this.detalle = detalle
  }

  /**
   * Mensajes de validación por campo, p. ej. { recibo: "Obligatorio" }. Los errores
   * anidados llevan la ruta con punto: { "campos.semestre": "…", "alumno.carrera": "…" }.
   */
  campos(): Record<string, string> {
    const texto = (v: unknown): string => (Array.isArray(v) ? String(v[0]) : String(v))
    const salida: Record<string, string> = {}
    for (const [clave, valor] of Object.entries(this.detalle)) {
      if (clave === 'detail') continue
      if (valor && typeof valor === 'object' && !Array.isArray(valor)) {
        for (const [sub, v] of Object.entries(valor)) salida[`${clave}.${sub}`] = texto(v)
      } else {
        salida[clave] = texto(valor)
      }
    }
    // Sin mensaje por campo (401, 403, 429, 500…) va uno general: nunca se falla en silencio.
    if (Object.keys(salida).length === 0) salida.general = this.message
    return salida
  }
}

export function guardarSesion(access: string, refresh?: string): void {
  accessToken = access
  if (refresh) sessionStorage.setItem(REFRESH_KEY, refresh)
}

export function borrarSesion(): void {
  accessToken = null
  sessionStorage.removeItem(REFRESH_KEY)
}

export function haySesionGuardada(): boolean {
  return accessToken !== null || sessionStorage.getItem(REFRESH_KEY) !== null
}

function caducar(): void {
  borrarSesion()
  window.dispatchEvent(new Event(SESION_CADUCADA))
}

async function renovar(): Promise<boolean> {
  const refresh = sessionStorage.getItem(REFRESH_KEY)
  if (!refresh) return false
  const r = await fetch(`${BASE}/auth/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
  })
  if (!r.ok) {
    // Solo el 401 dice que la sesión ya no vale: con un 500 se conserva para reintentar.
    if (r.status === 401) caducar()
    return false
  }
  const datos = (await r.json()) as { access: string; refresh?: string }
  guardarSesion(datos.access, datos.refresh)
  return true
}

async function peticion(ruta: string, init: RequestInit, reintentar = true): Promise<Response> {
  if (!accessToken && sessionStorage.getItem(REFRESH_KEY)) await renovar()
  const headers = new Headers(init.headers)
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`)
  // Con un formulario (archivos) el navegador pone su propio Content-Type, con el límite.
  if (init.body && !headers.has('Content-Type') && !(init.body instanceof FormData))
    headers.set('Content-Type', 'application/json')
  const r = await fetch(`${BASE}${ruta}`, { ...init, headers })
  if (r.status === 401 && reintentar && (await renovar())) return peticion(ruta, init, false)
  // Recién renovada y aun así rechazada: le cambiaron la contraseña.
  if (r.status === 401 && !reintentar) caducar()
  return r
}

async function leer<T>(r: Response): Promise<T> {
  if (!r.ok) {
    const detalle = (await r.json().catch(() => ({}))) as Record<string, unknown>
    throw new ApiError(r.status, detalle)
  }
  // 204: se hizo, y no hay nada que devolver.
  return (r.status === 204 ? undefined : await r.json()) as T
}

/** URL absoluta de un recurso público de la API (p. ej. una imagen en un <img>). */
export const urlApi = (ruta: string) => `${BASE}${ruta}`

export const api = {
  get: <T>(ruta: string) => peticion(ruta, {}).then((r) => leer<T>(r)),
  post: <T>(ruta: string, cuerpo: unknown) =>
    peticion(ruta, { method: 'POST', body: JSON.stringify(cuerpo) }).then((r) => leer<T>(r)),
  /** Sube archivos (multipart) en lugar de JSON. */
  postForm: <T>(ruta: string, formulario: FormData) =>
    peticion(ruta, { method: 'POST', body: formulario }).then((r) => leer<T>(r)),
  patch: <T>(ruta: string, cuerpo: unknown) =>
    peticion(ruta, { method: 'PATCH', body: JSON.stringify(cuerpo) }).then((r) => leer<T>(r)),
  delete: async (ruta: string): Promise<void> => {
    const r = await peticion(ruta, { method: 'DELETE' })
    if (!r.ok)
      throw new ApiError(r.status, (await r.json().catch(() => ({}))) as Record<string, unknown>)
  },
  /** Descarga un archivo binario (PDF) respetando la autenticación; con `cuerpo`, por POST. */
  async blob(ruta: string, cuerpo?: unknown): Promise<Blob> {
    const r = await peticion(
      ruta,
      cuerpo === undefined ? {} : { method: 'POST', body: JSON.stringify(cuerpo) },
    )
    if (!r.ok)
      throw new ApiError(r.status, (await r.json().catch(() => ({}))) as Record<string, unknown>)
    return r.blob()
  },
  /**
   * Petición sin la sesión del personal; con `cuerpo`, por POST. La página de los alumnos va
   * con su propia cookie, y al mandar algo Django pide repetir la otra (CSRF).
   */
  async publico<T>(ruta: string, cuerpo?: unknown): Promise<T> {
    const init =
      cuerpo === undefined
        ? undefined
        : {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              'X-CSRFToken': document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? '',
            },
            body: JSON.stringify(cuerpo),
          }
    return leer<T>(await fetch(`${BASE}${ruta}`, init))
  },
  /** Envía un FormData (archivo) sin la sesión del personal. */
  async publicoForm<T>(ruta: string, formulario: FormData): Promise<T> {
    const csrf = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? ''
    return leer<T>(
      await fetch(`${BASE}${ruta}`, {
        method: 'POST',
        headers: csrf ? { 'X-CSRFToken': csrf } : undefined,
        body: formulario,
      }),
    )
  },
  /** Elimina un recurso propio en el aula pública/alumnos enviando token CSRF. */
  async publicoDelete(ruta: string): Promise<void> {
    const csrf = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? ''
    const r = await fetch(`${BASE}${ruta}`, {
      method: 'DELETE',
      headers: csrf ? { 'X-CSRFToken': csrf } : undefined,
    })
    if (!r.ok) {
      throw new ApiError(r.status, (await r.json().catch(() => ({}))) as Record<string, unknown>)
    }
  },
}
