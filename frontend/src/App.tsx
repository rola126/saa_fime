import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import Layout from './components/Layout'
import Detalle from './pages/Detalle'
import Emitir from './pages/Emitir'
import Lista from './pages/Lista'
import Login from './pages/Login'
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
            <Route index element={<Lista />} />
            <Route path="emitir" element={<Emitir />} />
            <Route path="documento/:folio" element={<Detalle />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
