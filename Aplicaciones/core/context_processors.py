from django.db.utils import OperationalError, ProgrammingError

from Aplicaciones.core.models import ConfiguracionEmpresa


def configuracion_empresa(request):
    """Inyecta la configuración activa de la empresa en todos los templates."""
    try:
        empresa = ConfiguracionEmpresa.obtener_activa()
    except (OperationalError, ProgrammingError):
        empresa = ConfiguracionEmpresa(
            nombre_comercial='Mini-CRM Comercial',
            color_primario='#1E3A5F',
            color_acento='#D97706',
            telefono_whatsapp='593999999999',
            ciudad='Ambato',
        )
    return {'empresa': empresa}
