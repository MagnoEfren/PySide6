# FiledPy — Gestión integral de servicios técnicos

Aplicación de escritorio en **Python + PySide6** para empresas de instalaciones, mantenimiento industrial,
electricidad, automatización, climatización y asistencia técnica. Centraliza clientes, instalaciones, equipos,
técnicos, órdenes de servicio, agenda de visitas, cotizaciones e informes técnicos en PDF.

## Requisitos

- Windows 10/11 (también funciona en macOS y Linux)
- Python 3.9 o superior
- PySide6 6.10.3 (única dependencia)

## Instalación en Windows

### CMD

```bat
cd ruta\a\FiledPy
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

### PowerShell

```powershell
cd ruta\a\FiledPy
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

> Si PowerShell bloquea la activación, ejecute una vez:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Primer uso

1. La base de datos se crea vacía en `%USERPROFILE%\.filedpy\filedpy.db`. No incluye datos ficticios:
   solo la configuración inicial (tipos de servicio, estados, dos ítems de catálogo y el usuario
   administrador **Magno**, sin contraseña).
2. Vaya a **Configuración → Datos de la empresa** para registrar el nombre, RUC, contacto y logotipo
   (se usan en los PDF).
3. Registre clientes, sus instalaciones y equipos; luego técnicos.
4. Cree órdenes de servicio, asigne técnicos, programe visitas, registre materiales, actividades y fotos.
5. Genere el informe técnico con firmas y conformidad, y expórtelo a PDF.

## Módulos

| Módulo | Qué hace |
|---|---|
| Panel | Indicadores (pendientes, en ejecución, completados, visitas, técnicos, cotizaciones), gráfico mensual, próximos servicios, actividad reciente y alertas. |
| Clientes | Clientes con RUC/DNI validado, múltiples instalaciones, equipos (marca, modelo, serie) e historial de servicios. |
| Técnicos | Especialidades, competencias y estado calculado (disponible, asignado, inactivo), historial y asignación. |
| Órdenes | Tipo, prioridad, fechas, varios técnicos, materiales, actividades, evidencias, flujo de estados validado e historial de cambios. |
| Agenda | Calendario por día, semana y mes; visitas realizadas, reprogramadas o no atendidas; control de cruces de horario. |
| Cotizaciones | Ítems desde el catálogo, descuentos, impuesto, totales automáticos, estados, vencimiento automático, PDF y conversión en orden. |
| Informes | Diagnóstico, trabajo ejecutado, resultados, materiales, fotos antes/después, firmas dibujadas, conformidad y PDF. |
| Configuración | Empresa y logotipo, moneda e impuestos, catálogo, tipos y estados, usuarios y permisos, numeración y copias de seguridad. |

Otras funciones: búsqueda global (barra superior), alertas (campana), cambio de usuario con contraseña,
copia de seguridad automática diaria y restauración, interfaz que se reescala según el tamaño de la ventana.

### Roles

- **Administrador**: todo, incluida la configuración, los usuarios y las copias de seguridad.
- **Supervisor**: puede eliminar registros y aprobar o rechazar cotizaciones.
- **Técnico**: opera órdenes, visitas e informes, sin eliminar ni modificar la configuración.

Mientras exista un solo usuario activo y sin contraseña, la aplicación entra directamente con él.
Si algún usuario tiene contraseña o hay más de un usuario activo, pide iniciar sesión al abrir.

Para cambiar el nombre o poner contraseña al usuario Magno: **Configuración → Usuarios y permisos →
Gestionar usuarios → Editar**. Ahí también se agregan usuarios, se cambia el rol, se desactiva un usuario
o se quita la contraseña. Las contraseñas (4 a 64 caracteres) se guardan cifradas con PBKDF2; no se
pueden recuperar, solo reemplazar desde un administrador.

## Estructura del proyecto

```
FiledPy/
├── main.py                 # Ventana principal, barra superior, navegación y escala
├── theme.py                # Paleta, tamaños, fuentes, escala global y hoja de estilos
├── requirements.txt
├── assets/fonts/           # Poppins (licencia OFL)
├── database/db.py          # SQLite: esquema, semillas de configuración y conexión
├── models/
│   ├── entities.py         # Catálogos de valores y dataclasses (sin Qt)
│   └── app_state.py        # Estado global con señales: sincroniza todas las vistas
├── services/               # Lógica de negocio en Python puro (validación e integridad)
│   ├── client_service.py   technician_service.py   order_service.py
│   ├── visit_service.py    quote_service.py        catalog_service.py
│   ├── report_service.py   settings_service.py     backup_service.py
│   ├── search_service.py   dashboard_service.py    pdf_service.py
│   └── base.py             # Errores, validaciones, numeración y formatos
├── components/             # Widgets reutilizables pintados con QPainter
│   ├── icons.py  controls.py  cards.py  charts.py
│   ├── record_list.py  detail_panel.py  dialogs.py
├── views/                  # Una vista por módulo + formularios y diálogos de gestión
└── tests/                  # Pruebas automáticas (usan una carpeta temporal)
```

La interfaz solo habla con `AppState` y con los servicios; los servicios no dependen de Qt
(salvo la generación de PDF). Cada cambio se guarda al momento en SQLite.

## Datos y archivos

Todo se guarda en `%USERPROFILE%\.filedpy\`:

- `filedpy.db`: base de datos
- `attachments\`: fotos y documentos de cada orden
- `signatures\`: firmas de los informes
- `branding\`: logotipo de la empresa
- `pdf\`: PDF generados
- `backups\`: copias de seguridad (la ubicación se puede cambiar en Configuración)

Para usar otra carpeta (por ejemplo, una unidad de red), defina la variable de entorno
`FILEDPY_HOME` antes de abrir la aplicación.

## Conectar otra fuente de datos

`services/base.py` define `DATA_SOURCE = "sqlite"` y la función `db()`. Para conectar un servidor
(PostgreSQL, una API, etc.), reemplace la implementación de `database/db.py` manteniendo los métodos
`query`, `query_one`, `scalar`, `execute` y `transaction`; las vistas no necesitan cambios.

## Pruebas

```bat
python tests\test_services.py
python tests\test_ui.py
python tests\test_dialogs.py
python tests\smoke.py
```

Crean datos de prueba en una carpeta temporal; no tocan su base de datos real.
