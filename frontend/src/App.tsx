import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import Layout from './components/Layout'
import Bitacora from './pages/administracion/Bitacora'
import Carreras from './pages/administracion/Carreras'
import Conceptos from './pages/administracion/Conceptos'
import CuentaDeBanco from './pages/administracion/CuentaDeBanco'
import Empleados from './pages/administracion/Empleados'
import Grupos from './pages/administracion/Grupos'
import Modulos from './pages/administracion/Modulos'
import Planeaciones from './pages/Planeaciones'
import Puestos from './pages/administracion/Puestos'
import Reportes from './pages/administracion/Reportes'
import TiposDocumento from './pages/administracion/TiposDocumento'
import Usuarios from './pages/administracion/Usuarios'
import Vacaciones from './pages/administracion/Vacaciones'
import Avisar from './pages/Avisar'
import Alumnos from './pages/administracion/Alumnos'
import Alumno from './pages/Alumno'
import Compras from './pages/Compras'
import Conciliacion from './pages/Conciliacion'
import Corte from './pages/Corte'
import DatosPersonales from './pages/DatosPersonales'
import Detalle from './pages/Detalle'
import Emitir from './pages/Emitir'
import Expediente from './pages/Expediente'
import Adeudos from './pages/Adeudos'
import HistorialPagos from './pages/HistorialPagos'
import Inicio from './pages/Inicio'
import Lista from './pages/Lista'
import Insumos from './pages/Insumos'
import Login from './pages/Login'
import ArmarHorario from './pages/ArmarHorario'
import Docente from './pages/Docente'
import Docentes from './pages/Docentes'
import EncuestaDeMaterias from './pages/EncuestaDeMaterias'
import Equivalentes from './pages/Equivalentes'
import EntradasYSalidas from './pages/EntradasYSalidas'
import Equipos from './pages/Equipos'
import GruposEscolares from './pages/GruposEscolares'
import Horario from './pages/Horario'
import Mantenimiento from './pages/Mantenimiento'
import Rutinas from './pages/Rutinas'
import Salones from './pages/Salones'
import Manual from './pages/Manual'
import Materias from './pages/Materias'
import MiHorario from './pages/MiHorario'
import MiPlaneacion from './pages/MiPlaneacion'
import MisEvidencias from './pages/MisEvidencias'
import MisPlaneaciones from './pages/MisPlaneaciones'
import Pagos from './pages/Pagos'
import Privacidad from './pages/Privacidad'
import Proveedores from './pages/Proveedores'
import Requisiciones from './pages/Requisiciones'
import Servicios from './pages/Servicios'
import Solicitudes from './pages/Solicitudes'
import Atencion from './pages/Atencion'
import AvisosOficiales from './pages/AvisosOficiales'
import Calendario from './pages/Calendario'
import Capacitacion from './pages/Capacitacion'
import Laboratorios from './pages/Laboratorios'
import LiberacionAE from './pages/LiberacionAE'
import MaterialesLaboratorio from './pages/MaterialesLaboratorio'
import ReportesAE from './pages/ReportesAE'
import Evidencias from './pages/Evidencias'
import Extracurriculares from './pages/Extracurriculares'
import Academias from './pages/Academias'
import Asistencia from './pages/Asistencia'
import Checador from './pages/Checador'
import Checadores from './pages/Checadores'
import Checar from './pages/Checar'
import MiAsistencia from './pages/MiAsistencia'
import Acuerdos from './pages/Acuerdos'
import Minutas from './pages/Minutas'
import Oficios from './pages/Oficios'
import EspaciosRecursos from './pages/EspaciosRecursos'
import Reservas from './pages/Reservas'
import ClasificacionContable from './pages/ClasificacionContable'
import Contabilidad from './pages/Contabilidad'
import GastosContables from './pages/GastosContables'
import Badges from './pages/Badges'
import CatalogoBadges from './pages/CatalogoBadges'
import InsigniaPublica from './pages/InsigniaPublica'
import ConstanciaCursoPublica from './pages/ConstanciaCursoPublica'
import CursosPublico from './pages/CursosPublico'
import GestionCursos from './pages/GestionCursos'
import InscripcionesCursos from './pages/InscripcionesCursos'
import Tablero from './pages/Tablero'
import Verificar from './pages/Verificar'

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/verificar" element={<Verificar />} />
          <Route path="/verificar/:codigo" element={<Verificar />} />
          <Route path="/insignia" element={<InsigniaPublica />} />
          <Route path="/insignia/:codigo" element={<InsigniaPublica />} />
          <Route path="/cursos" element={<CursosPublico />} />
          <Route path="/cursos/:clave" element={<CursosPublico />} />
          <Route path="/constancia-curso" element={<ConstanciaCursoPublica />} />
          <Route path="/constancia-curso/:codigo" element={<ConstanciaCursoPublica />} />
          <Route path="/avisar/:codigo?" element={<Avisar />} />
          <Route path="/checador" element={<Checador />} />
          <Route path="/checar" element={<Checar />} />
          <Route path="/alumnos" element={<Alumno />} />
          <Route path="/servicios" element={<Servicios />} />
          <Route path="/privacidad" element={<Privacidad />} />
          <Route element={<Layout />}>
            <Route index element={<Inicio />} />
            <Route path="manual" element={<Manual />} />
            <Route path="expediente/:matricula" element={<Expediente />} />
            <Route path="documentos" element={<Lista />} />
            <Route path="emitir" element={<Emitir />} />
            <Route path="documento/:folio" element={<Detalle />} />
            <Route path="reportes" element={<Reportes />} />
            <Route path="datos-personales/:id?" element={<DatosPersonales />} />
            <Route path="laboratorios" element={<Laboratorios />} />
            <Route path="laboratorios/material" element={<MaterialesLaboratorio />} />
            <Route path="calendario" element={<Calendario />} />
            <Route path="avisos" element={<AvisosOficiales />} />
            <Route path="capacitacion" element={<Capacitacion />} />
            <Route path="atencion" element={<Atencion />} />
            <Route path="tablero" element={<Tablero />} />
            <Route path="extracurriculares" element={<Extracurriculares />} />
            <Route path="liberacion-ae" element={<LiberacionAE />} />
            <Route path="reportes-ae" element={<ReportesAE />} />
            <Route path="oficios" element={<Oficios />} />
            <Route path="minutas" element={<Minutas />} />
            <Route path="acuerdos" element={<Acuerdos />} />
            <Route path="evidencias" element={<Evidencias />} />
            <Route path="evidencias/:id" element={<MisEvidencias />} />
            <Route path="mis-evidencias" element={<MisEvidencias />} />
            <Route path="reservas" element={<Reservas />} />
            <Route path="espacios-recursos" element={<EspaciosRecursos />} />
            <Route path="contabilidad" element={<Contabilidad />} />
            <Route path="gastos-contables" element={<GastosContables />} />
            <Route path="clasificacion-contable" element={<ClasificacionContable />} />
            <Route path="badges" element={<Badges />} />
            <Route path="catalogo-badges" element={<CatalogoBadges />} />
            <Route path="gestion-cursos" element={<GestionCursos />} />
            <Route path="inscripciones-cursos" element={<InscripcionesCursos />} />
            <Route path="mantenimiento/:id?" element={<Mantenimiento />} />
            <Route path="rutinas/:id?" element={<Rutinas />} />
            <Route path="equipos/:id?" element={<Equipos />} />
            <Route path="insumos/:id?" element={<Insumos />} />
            <Route path="grupos/:id?" element={<GruposEscolares />} />
            <Route path="horario" element={<Horario />} />
            <Route path="salones" element={<Salones />} />
            <Route path="docentes" element={<Docentes />} />
            <Route path="docentes/:id" element={<Docente />} />
            <Route path="armar" element={<ArmarHorario />} />
            <Route path="mi-horario" element={<MiHorario />} />
            <Route path="mi-asistencia" element={<MiAsistencia />} />
            <Route path="asistencia" element={<Asistencia />} />
            <Route path="checadores" element={<Checadores />} />
            <Route path="materias" element={<Materias />} />
            <Route path="planeaciones" element={<Planeaciones />} />
            <Route path="academias" element={<Academias />} />
            <Route path="mis-planeaciones" element={<MisPlaneaciones />} />
            <Route path="mis-planeaciones/:id" element={<MiPlaneacion />} />
            <Route path="equivalentes" element={<Equivalentes />} />
            <Route path="encuesta-de-materias" element={<EncuestaDeMaterias />} />
            <Route path="pagos/:id?" element={<Pagos />} />
            <Route path="adeudos/:matricula?" element={<Adeudos />} />
            <Route path="solicitudes/:id?" element={<Solicitudes />} />
            <Route path="requisiciones/:id?" element={<Requisiciones />} />
            <Route path="compras/:id?" element={<Compras />} />
            <Route path="productos" element={<Conceptos completo />} />
            <Route path="proveedores" element={<Proveedores />} />
            <Route path="conciliacion" element={<Conciliacion />} />
            <Route path="corte" element={<Corte />} />
            <Route path="entradas-y-salidas" element={<EntradasYSalidas />} />
            <Route path="pagos/alumno/:matricula" element={<HistorialPagos />} />
            <Route path="pagos/cliente/:tercero" element={<HistorialPagos />} />
            <Route path="administracion">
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
              <Route path="conceptos" element={<Conceptos />} />
              <Route path="cuenta-de-banco" element={<CuentaDeBanco />} />
              <Route path="bitacora" element={<Bitacora />} />
            </Route>
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
