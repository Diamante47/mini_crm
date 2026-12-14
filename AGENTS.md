# AGENTS.md - Proyecto Mini-CRM + Landing Comercial

## Stack obligatorio
- Backend: Python 3.12+, Django 5.x+.
- Base de datos: PostgreSQL en producción (configurado vía variables de entorno `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`), con fallback automático a SQLite si no existen variables de PostgreSQL para arranque local inmediato.
- Frontend: Django Templates, HTML5 semántico, CSS3 moderno (Bootstrap 5 por CDN y CSS limpio modular, diseño 100% responsive para móvil), JavaScript Vanilla. Cero React/Vue/Node.
- Idioma de toda la interfaz, modelos (`verbose_name`), mensajes y datos semilla: Español (Ecuador, moneda USD `$`).

## Reglas de arquitectura
1. Estructura limpia en dos apps dentro de `Aplicaciones/`: `Aplicaciones.core` (configuración de marca, landing pública y formulario de captación) y `Aplicaciones.crm` (etapas, prospectos, historial de seguimiento y cotizaciones).
2. Toda personalización visual y de negocio vive en base de datos (`ConfiguracionEmpresa` y `Etapa`), nunca hardcodeada en templates.
3. Seguridad: vistas de `/crm/` protegidas con `@login_required`, formularios con CSRF, protección contra acceso cruzado entre vendedores (el admin ve todo; un vendedor solo ve los prospectos asignados a él o sin asignar).
4. Cotizaciones imprimibles: vista HTML limpia con estilos `@media print` y botón "Imprimir / Guardar PDF" (sin librerías externas con binarios de sistema como GTK/wkhtmltopdf).
5. Código limpio, migraciones ordenadas, sin dependencias innecesarias. Verificar siempre con `python manage.py check` y `python manage.py test`.
