import type { Derecho } from '../api/types'

/** Lo que cualquiera puede pedir sobre sus datos, como en `privacidad/models.py`. */
export const DERECHOS: [Derecho, string][] = [
  ['acceso', 'Saber qué datos tienen de mí'],
  ['rectificacion', 'Corregir un dato'],
  ['cancelacion', 'Borrar mis datos'],
  ['oposicion', 'Que dejen de usarlos para algo'],
]

/** Para empezar: lo que de verdad hace el sistema. La revisa la Unidad de Transparencia. */
export const AVISO_PROPUESTO = `La Facultad de Ingeniería Mecánica y Eléctrica Unidad Norte, de la Universidad Autónoma de Coahuila, es responsable de los datos personales que nos das.

Qué datos usamos: tu nombre, matrícula, carrera, semestre y correo; lo que escribes al pedir un documento; lo que pagas o debes, con la foto de tu ticket si la envías; y tu fotografía, solo en los documentos que la llevan.

Para qué los usamos: para hacer tus constancias y otros documentos, cobrar los servicios de la Facultad, revisar tus pagos y contestar lo que nos pides.

Con quién los compartimos: solo con otras áreas de la Universidad que los necesitan para lo mismo, o con una autoridad cuando la ley lo ordena. No los vendemos.

Qué puedes pedir: saber qué datos tenemos de ti, corregirlos, borrarlos u oponerte a que los usemos para algo. No tiene costo. Hazlo en tu página de alumno, en «Tus datos», o en la Facultad con una identificación.

Si cambia este aviso, lo verás aquí y al entrar a tu página.`
