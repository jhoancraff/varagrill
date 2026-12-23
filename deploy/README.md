# Compilación del frontend de VaraGrill

Desde la raíz del proyecto, ejecutar `bash deploy/build-frontend.sh`. El script solo prepara `frontend/dist`. No copia archivos al servidor web ni reinicia servicios.

- Utilizar preferentemente Node 24 LTS desde 24.15. El script verifica las versiones al empezar. Las herramientas de pruebas tienen requisitos más altos que Vite 5.
- Ejecutar el script en el directorio de la nueva versión, antes de publicar. `npm ci` reemplaza `node_modules`, incluso si ya existe. No reutilizar carpetas de Windows en Linux.
- Si un proceso externo publica el sitio, encadenar la publicación con `&&` al script o comprobar que el código de salida sea cero. Conservar la versión activa si falla el proceso. Evitar filtrar la salida del build.
- Se instalan las dependencias de desarrollo y opcionales incluso con `NODE_ENV=production`. El bloqueo conserva Vite 5 para la aplicación con esbuild 0.21 y Vite 8 para Vitest con esbuild 0.28. El segundo es explícito para que npm 9 y 11 resuelvan el mismo árbol.
- Si falla la validación de dependencias, revisar en desarrollo el archivo de bloqueo y probar una instalación limpia. No modificarlo en producción.
- Ejecutar las pruebas con `cd frontend && npm test -- --maxWorkers=2` en un entorno de desarrollo.

El panel consulta `GET /api/admin/dashboard/` con el parámetro `periodo` (hoy, ayer, 7d, 30d o mes). La actualización requiere el frontend y el backend de la misma revisión. No requiere migraciones.

## Rechazos 403 al anular ingresos

El backend conserva la protección CSRF y reconoce como orígenes propios `https://varagrilladmin.com` y `https://www.varagrilladmin.com`. Si se publica con otro dominio, agregar su origen HTTPS exacto a `DJANGO_CSRF_TRUSTED_ORIGINS` en el entorno del servicio. No utilizar comodines.

Esto también cubre el despliegue con túnel: Nginx puede recibir HTTP del túnel aunque el navegador esté usando HTTPS. CORS y CSRF son configuraciones distintas; autorizar un origen en CORS no lo autoriza en CSRF.

Después de actualizar la configuración o el código, reiniciar el servicio Django y publicar el frontend compilado de la misma revisión. No se requieren migraciones por esta corrección. Recargar la página para obtener la cookie CSRF antes de volver a intentar la autorización.

Los rechazos CSRF de `/api/` devuelven JSON con `code: csrf_failed`. El mensaje «Se requieren credenciales válidas de un superusuario activo» corresponde a la autorización de usuario, no a CSRF; exige una cuenta activa con `is_superuser=True`.
