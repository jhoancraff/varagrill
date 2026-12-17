# Compilación del frontend de VaraGrill

Desde la raíz del proyecto, ejecutar `bash deploy/build-frontend.sh`. El script solo prepara `frontend/dist`. No copia archivos al servidor web ni reinicia servicios.

- Utilizar preferentemente Node 24 LTS desde 24.15. El script verifica las versiones al empezar. Las herramientas de pruebas tienen requisitos más altos que Vite 5.
- Ejecutar el script en el directorio de la nueva versión, antes de publicar. `npm ci` reemplaza `node_modules`, incluso si ya existe. No reutilizar carpetas de Windows en Linux.
- Si un proceso externo publica el sitio, encadenar la publicación con `&&` al script o comprobar que el código de salida sea cero. Conservar la versión activa si falla el proceso. Evitar filtrar la salida del build.
- Se instalan las dependencias de desarrollo y opcionales incluso con `NODE_ENV=production`. El bloqueo conserva Vite 5 para la aplicación con esbuild 0.21 y Vite 8 para Vitest con esbuild 0.28. El segundo es explícito para que npm 9 y 11 resuelvan el mismo árbol.
- Si falla la validación de dependencias, revisar en desarrollo el archivo de bloqueo y probar una instalación limpia. No modificarlo en producción.
- Ejecutar las pruebas con `cd frontend && npm test -- --maxWorkers=2` en un entorno de desarrollo.

El panel consulta `GET /api/admin/dashboard/` con el parámetro `periodo` (hoy, ayer, 7d, 30d o mes). La actualización requiere el frontend y el backend de la misma revisión. No requiere migraciones.
