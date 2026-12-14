# Guía de Despliegue en PythonAnywhere

Esta guía deja el proyecto **Mini-CRM + Landing Comercial** funcionando en PythonAnywhere con HTTPS, archivos estáticos/media y variables de entorno seguras.

---

## 1. Subir el proyecto y crear el entorno virtual

En la consola **Bash** de PythonAnywhere (reemplaza `tuusuario` por tu usuario real de PythonAnywhere):

```bash
cd ~
# Si usas Git:
git clone <URL_DE_TU_REPOSITORIO> mini_crm
cd ~/mini_crm

# Crear y activar entorno virtual con Python 3.12 (o la versión disponible en tu cuenta)
python3.12 -m venv .venv
source .venv/bin/activate

# Instalar dependencias
pip install --upgrade pip
pip install -r requirements.txt
```

> Si compraste/usas PostgreSQL externo o en PythonAnywhere, instala también el driver:
> `pip install "psycopg[binary]>=3.2.0"`

---

## 2. Configurar variables de entorno (`.env`)

Genera una `SECRET_KEY` segura y crea el archivo `.env` en `~/mini_crm/.env`:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Crea `~/mini_crm/.env` (reemplazando `tuusuario` y la clave generada):

```dotenv
SECRET_KEY=pega-aqui-tu-clave-secreta-de-50-caracteres
DEBUG=False
ALLOWED_HOSTS=tuusuario.pythonanywhere.com,.pythonanywhere.com
CSRF_TRUSTED_ORIGINS=https://tuusuario.pythonanywhere.com
SECURE_SSL_REDIRECT=True
SECURE_HSTS_SECONDS=3600
```

> Si no configuras variables `DB_*`, Django usará SQLite automáticamente (`db.sqlite3`) con `timeout=20`.

---

## 3. Migrar base de datos, estáticos y datos iniciales

Con el entorno virtual `.venv` activado en `~/mini_crm`:

```bash
python manage.py migrate
python manage.py collectstatic --noinput

# Opcional: cargar empresa y prospectos de demostración (crea admin / admin123 y vendedor1 / vendedor123)
python manage.py cargar_demo

# Opcional: crear tu usuario administrador propio
python manage.py createsuperuser

# Verificar configuración de producción
python manage.py check --deploy
```

> **Importante:** si ejecutaste `cargar_demo` para una demo real, cambia las contraseñas de `admin` y `vendedor1` desde `/admin/` o con `python manage.py changepassword admin`.

---

## 4. Configurar la Web App en PythonAnywhere

1. Ve a la pestaña **Web** → **Add a new web app** → **Manual configuration** → **Python 3.12**.
2. En **Virtualenv**, coloca la ruta:
   `/home/tuusuario/mini_crm/.venv`
3. En **Code** → **WSGI configuration file** (abre el archivo `/var/www/tuusuario_pythonanywhere_com_wsgi.py`) y reemplaza su contenido por:

```python
import os
import sys

project_home = '/home/tuusuario/mini_crm'
if project_home not in sys.path:
    sys.path.insert(0, project_home)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mini_crm.settings')

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

4. En la sección **Static files**, agrega estos dos mapeos:
   - **URL:** `/static/` → **Directory:** `/home/tuusuario/mini_crm/staticfiles`
   - **URL:** `/media/` → **Directory:** `/home/tuusuario/mini_crm/media`
5. En la sección **Security**, activa **Force HTTPS** (recomendado).
6. Haz clic en **Reload `tuusuario.pythonanywhere.com`**.

---

## 5. Actualizaciones posteriores

Cada vez que subas nuevos cambios al servidor:

```bash
cd ~/mini_crm
source .venv/bin/activate
git pull
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
```

Y luego pulsa **Reload** en la pestaña **Web**.
