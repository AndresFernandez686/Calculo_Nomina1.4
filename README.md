# Calculadora de Sueldos v1.4

Sistema web en Flask para gestionar asistencia, calcular sueldos, administrar nómina y generar liquidaciones laborales para Paraguay.

## Resumen del Sistema

- Carga de asistencia por Excel o por hasta 2 PDFs en una sola operación.
- Cálculo de horas normales, horas especiales (20:00-22:00, +30%) y feriados (x2).
- Gestión de descuentos (inventario, caja, retiro) y cálculo de sueldo final.
- Historial por empleado, por mes, con vista detallada, agrupación por año y exportación.

## Módulo de Historial Salarial (nuevo en v1.4)

- Tabla `historial_salarios` que registra **cada cambio de valor por hora** con fecha, motivo y usuario.
- **Los registros históricos nunca se sobreescriben**: al registrar un aumento, el registro anterior se cierra automáticamente (`fecha_fin = nueva_fecha - 1 día`).
- Cada nómina almacena una copia del `valor_hora_utilizado` al momento del cálculo (inmutable).
- Vista de línea de tiempo con todos los cambios salariales del empleado.
- Motivos de cambio: Ingreso, Ascenso, Aumento por salario mínimo, Ajuste, Otro.
- Accesible desde la página de nómina del empleado (“Historial salarial”).
- **Objetivo:** garantizar trazabilidad completa y que cualquier liquidación sea reproducible exactamente con los datos históricos.

## Módulo de Liquidaciones

- Vista de liquidaciones por empleado con interfaz renovada.
- Pestañas: Nueva liquidación, Historial, Exportar PDF.
- Historial persistente con desglose completo por concepto auditable.
- Salario pendiente con toggle “¿Ya se pagó el último sueldo mensual?” (mes completo vs. días proporcionales).
- Aguinaldo proporcional con desglose mes a mes (auditable, art. 243 CT).
- Vacaciones con detalle de antigüedad, valor día y monto total.
- Promedio salarial últimos meses (art. 92 CT) con tabla mensual.
- Preaviso e indemnización según escala legal art. 87 CT (4 tramos hasta 90 días).
- Base legal implementada según Código Laboral Paraguayo (Ley 213/93).

## Persistencia y Migración

- Migración automática al arrancar para columnas nuevas en tablas existentes.
- Tablas principales: `employees`, `employee_payroll`, `calculation_runs`, `historial_salarios`, `liquidaciones`, `promedios_laborales`.
- Ver `docs/BASE_DE_DATOS_RESUMEN.md` y `docs/HISTORIAL_SALARIAL.md` para detalle completo.

## Interfaz y UX

- Diseño unificado en tarjetas, tabs y bloques de métricas.
- Modo oscuro global con switch estilo iOS en el encabezado.
- Responsive para cualquier tamaño de dispositivo.
- Historial de liquidaciones con búsqueda, badges de tipo/estado y detalles expandibles.
- Loading overlay con mínimo de 10 s en acciones críticas.

## Ejecución Rápida

```bash
pip install -r requirements.txt
python app.py
```

## Stack Tecnológico

- Backend: Flask + SQLAlchemy
- Datos: Pandas + OpenPyXL
- PDF: pdfplumber
- Frontend: HTML + CSS + JavaScript

Estado: En evolución activa

## Integración con Ninvento

La nómina puede usar la misma base PostgreSQL de Ninvento mediante el esquema
`nomina`. El puerto local del servicio es `5004`; Ninvento conserva sus tablas
operativas fuera de ese esquema. El script
`../Microapps/Ninvento/scripts/migrar_nomina_a_postgresql.py` crea una copia de
seguridad de `instance/sueldos.db`, copia las ocho tablas, compara recuentos y el
total salarial, y configura `DATABASE_URL` solo después de verificar la copia.
Ejecutarlo primero con `--dry-run` y luego sin esa opción. Instalar previamente
las dependencias de `requirements.txt`.

La consulta `GET /api/v1/nomina/diferencias?periodo_id=...` de Ninvento devuelve
faltantes y sobrantes de tienda por separado, en guaraníes. Requiere un token
Bearer con empresa y alcance de tienda configurados en Ninvento. La respuesta
indica `aplicable_a_nomina: false`: todavía no agrega descuentos al cálculo.
El campo de descuento existente que llega desde el Excel sigue siendo independiente.

La pestaña **Calculadora y liquidaciones** de Ninvento usa formularios React
para la carga Excel/PDF, correcciones, resultados, historial salarial y
liquidaciones. El microservicio conserva las reglas de cálculo y expone JSON
para esa interfaz; sus páginas Flask permanecen para uso independiente.
Ambos servicios requieren el mismo valor de
`PAYROLL_PROXY_SECRET` (al menos 32 caracteres). Ninvento envía las solicitudes
al `PAYROLL_SERVICE_URL`, que localmente apunta a `http://127.0.0.1:5004`.
Con la clave configurada, esta aplicación rechaza peticiones directas y solo
acepta el proxy administrativo firmado. Su proceso debe escuchar en la interfaz
local o en una red privada accesible solo por Ninvento. Reiniciar ambos servicios
al cambiar la configuración.

Los empleados de tienda se vinculan por ID en la pestaña **Empleados**. La
calculadora solo lista y procesa los empleados que pertenecen al alcance de la
sesión administrativa. El historial previo se conserva y debe vincularse
explícitamente; no se infiere por coincidencia de nombre.

### Docker Compose

La imagen usa Gunicorn en el puerto `5004` y mantiene `instance/pending` en el
volumen `nomina-data`. La base de datos de nómina sigue en el esquema `nomina`
del PostgreSQL compartido; la imagen no incluye los archivos locales de
`instance`, copias de seguridad ni secretos.

1. Copiar `.env.docker.example` como `.env.docker` y completar `DATABASE_URL`,
   `SECRET_KEY` y `PAYROLL_PROXY_SECRET`. El secreto del proxy debe ser idéntico
   al de Ninvento. Si PostgreSQL corre en el equipo anfitrión, usar
   `host.docker.internal` en la URL; incluir `search_path=nomina,public` como
   muestra el ejemplo.
2. En el entorno Docker de Ninvento, configurar
   `PAYROLL_SERVICE_URL=http://host.docker.internal:5004` y el mismo
   `PAYROLL_PROXY_SECRET`. Ninvento debe tener aplicada la migración
   `20261123_20` antes de iniciar la calculadora.
3. Ejecutar `docker compose up -d --build` desde esta carpeta. Verificar con
   `docker compose ps` y `docker compose logs nomina`. Reiniciar el contenedor
   de Ninvento para que tome las variables nuevas.

Una solicitud directa al puerto `5004` devuelve `403`: el acceso normal es a
través de la pestaña Nómina del panel de Ninvento. Si ya hay una calculadora
local escuchando en `5004`, detenerla antes de levantar Compose.
