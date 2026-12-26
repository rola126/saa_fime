import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import Layout from './components/Layout'
import Administracion from './pages/administracion/Administracion'
import Bitacora from './pages/administracion/Bitacora'
import Carreras from './pages/administracion/Carreras'
import Empleados from './pages/administracion/Empleados'
import Grupos from './pages/administracion/Grupos'
import Modulos from './pages/administracion/Modulos'
import Puestos from './pages/administracion/Puestos'
import Reportes from './pages/administracion/Reportes'
import TiposDocumento from './pages/administracion/TiposDocumento'
import Usuarios from './pages/administracion/Usuarios'
import Vacaciones from './pages/administracion/Vacaciones'
import Alumnos from './pages/administracion/Alumnos'
import Detalle from './pages/Detalle'
import Emitir from './pages/Emitir'
import Inicio from './pages/Inicio'
import Lista from './pages/Lista'
import Login from './pages/Login'
import Mantenimiento from './pages/Mantenimiento'
import Verificar from './pages/Verificar'

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/verificar" element={<Verificar />} />
          <Route path="/verificar/:codigo" element={<Verificar />} />
          <Route element={<Layout />}>
            <Route index element={<Inicio />} />
            <Route path="documentos" element={<Lista />} />
            <Route path="emitir" element={<Emitir />} />
            <Route path="documento/:folio" element={<Detalle />} />
            <Route path="reportes" element={<Reportes />} />
            <Route path="mantenimiento/:id?" element={<Mantenimiento />} />
            <Route path="administracion" element={<Administracion />}>
              <Route index element={<Navigate to="modulos" replace />} />
              <Route path="modulos" element={<Modulos />} />
              <Route path="grupos" element={<Grupos />} />
              <Route path="usuarios" element={<Usuarios />} />
              <Route path="vacaciones" element={<Vacaciones />} />
              <Route path="puestos" element={<Puestos />} />
              <Route path="empleados" element={<Empleados />} />
              <Route path="alumnos" element={<Alumnos />} />
              <Route path="carreras" element={<Carreras />} />
              <Route path="tipos" element={<TiposDocumento />} />
              <Route path="bitacora" element={<Bitacora />} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
