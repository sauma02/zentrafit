# Despliegue en VPS de Hostinger

Este directorio contiene los archivos para ejecutar ZentraFit en un VPS Linux de Hostinger. La arquitectura usa Nginx como entrada HTTPS, Gunicorn para Django y un proceso Node/Express para servir el build de React/Vite. El frontend y la API se publican bajo el mismo dominio para reducir problemas de CORS y cookies.

## Requisitos

Se necesita un VPS con Ubuntu, un dominio apuntando a la IP del servidor y acceso SSH como `root` o un usuario con permisos sudo. No se necesitan secretos en GitHub.

El script usa temporalmente SQLite porque es la base actual del repositorio. Para una tienda con más tráfico se recomienda migrar posteriormente a MySQL o PostgreSQL administrado y mantener copias de seguridad.

## Instalación automática

Desde el VPS, ejecuta:

```bash
apt update && apt install -y git
rm -rf /tmp/zentrafit-install
mkdir -p /tmp/zentrafit-install
git clone https://github.com/sauma02/zentrafit.git /tmp/zentrafit-install
cd /tmp/zentrafit-install
DOMAIN=www.zentrafit.com WHATSAPP_NUMBER=573054794176 bash deploy/setup-vps.sh
```

El dominio público elegido es `www.zentrafit.com` y el WhatsApp empresarial configurado es `+573054794176`. El dominio se escribe sin `https://` y el teléfono se escribe con código de país, solo dígitos. El instalador también autoriza `zentrafit.com` como dominio alternativo.

El script:

1. Instala Git, Python, Node, npm, Nginx y herramientas de compilación.
2. Crea el usuario de sistema `zentrafit`.
3. Clona o actualiza `/opt/zentrafit` desde `main`.
4. Crea el entorno virtual Python e instala `requirements.txt`.
5. Genera una `SECRET_KEY` local en `/etc/zentrafit/zentrafit.env` si aún no existe.
6. Construye el frontend con `pnpm install --frozen-lockfile` y `pnpm build`.
7. Ejecuta migraciones, `collectstatic` y `check --deploy`.
8. Instala los servicios systemd de Gunicorn y frontend.
9. Configura Nginx para `/api/`, `/admin/`, `/static/`, `/media/` y el storefront.

## HTTPS

Después de apuntar el DNS de ambos nombres a la IP del VPS y comprobar que el puerto 80 responde, instala Certbot:

```bash
apt install -y certbot python3-certbot-nginx
certbot --nginx -d www.zentrafit.com -d zentrafit.com
```

El frontend se construye con `VITE_DJANGO_BASE_URL=https://www.zentrafit.com`. Si el dominio cambia, vuelve a ejecutar el script con el nuevo valor para reconstruirlo.

## Crear el administrador Django

```bash
cd /opt/zentrafit
runuser -u zentrafit -- .venv/bin/python manage.py createsuperuser
```

Rutas después de activar HTTPS:

```text
https://www.zentrafit.com/
https://www.zentrafit.com/admin-dashboard
https://www.zentrafit.com/admin/
https://www.zentrafit.com/api/catalog/
```

El dashboard React es `/admin-dashboard`. El administrador nativo de Django es `/admin/`.

## Variables y correo

Los secretos están en:

```text
/etc/zentrafit/zentrafit.env
```

Este archivo no se guarda en GitHub. El script deja inicialmente el backend de correo en consola. Para enviar facturas por correo, configura un backend SMTP real y reinicia Gunicorn:

```bash
systemctl daemon-reload
systemctl restart zentrafit-gunicorn
```

Las variables `VITE_*` no son secretas: se incrustan en el JavaScript público. Nunca pongas claves privadas en ellas.

## Migración posterior a MySQL

La instalación inicial mantiene SQLite para reducir la complejidad del primer despliegue. La configuración de Django ya admite MySQL mediante `mysqlclient`, pero la migración debe hacerse con una copia de seguridad y una ventana de mantenimiento.

### 1. Crear la base de datos y el usuario

En MySQL, crea una base con codificación `utf8mb4`, un usuario exclusivo para ZentraFit y permisos únicamente sobre esa base. No guardes la contraseña en GitHub.

### 2. Exportar los datos de Django

Antes de cambiar el motor, detén temporalmente Gunicorn y exporta los datos desde SQLite:

```bash
systemctl stop zentrafit-gunicorn
cd /opt/zentrafit
runuser -u zentrafit -- .venv/bin/python manage.py dumpdata \
  --natural-foreign --natural-primary \
  --exclude contenttypes --exclude auth.permission \
  --indent 2 > /tmp/zentrafit-data.json
```

Las imágenes no están dentro del JSON: conserva `/opt/zentrafit/media/` y respáldalo por separado.

### 3. Activar MySQL en el entorno privado

Edita `/etc/zentrafit/zentrafit.env` y añade:

```env
DJANGO_DB_ENGINE=mysql
DJANGO_DB_NAME=zentrafit
DJANGO_DB_USER=zentrafit
DJANGO_DB_PASSWORD=CONTRASEÑA_REAL
DJANGO_DB_HOST=127.0.0.1
DJANGO_DB_PORT=3306
```

Si MySQL está en otro servidor, usa su host privado y permite únicamente la IP del VPS en el firewall.

### 4. Crear tablas e importar datos

Con el servicio detenido, ejecuta:

```bash
cd /opt/zentrafit
set -a && source /etc/zentrafit/zentrafit.env && set +a
runuser -u zentrafit -- .venv/bin/python manage.py migrate
runuser -u zentrafit -- .venv/bin/python manage.py loaddata /tmp/zentrafit-data.json
runuser -u zentrafit -- .venv/bin/python manage.py collectstatic --noinput
```

Comprueba productos, categorías, pedidos, usuarios e imágenes antes de volver a abrir el sitio:

```bash
systemctl start zentrafit-gunicorn
systemctl restart zentrafit-frontend nginx
systemctl status zentrafit-gunicorn zentrafit-frontend nginx
```

Después valida `/api/catalog/`, el dashboard, la creación de pedidos y la carga de nuevas imágenes. No borres `db.sqlite3` hasta confirmar que la migración fue correcta.

## Actualizar una versión publicada

```bash
cd /opt/zentrafit
git pull --ff-only origin main
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
cd frontend
pnpm install --frozen-lockfile
pnpm build
systemctl restart zentrafit-gunicorn zentrafit-frontend
```

## Diagnóstico

```bash
systemctl status zentrafit-gunicorn zentrafit-frontend nginx
journalctl -u zentrafit-gunicorn -n 100 --no-pager
journalctl -u zentrafit-frontend -n 100 --no-pager
nginx -t
curl -I https://www.zentrafit.com/
curl -I https://www.zentrafit.com/api/catalog/
```

Si el storefront funciona pero el catálogo no carga, revisa primero `VITE_DJANGO_BASE_URL`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` y los logs de Gunicorn. Si las imágenes no aparecen, revisa los permisos de `/opt/zentrafit/media/` y la ubicación `MEDIA_ROOT`.

## Respaldos

Respaldar al menos:

```text
/opt/zentrafit/db.sqlite3
/opt/zentrafit/media/
/etc/zentrafit/zentrafit.env
```

No borres `media/` ni `db.sqlite3` durante una actualización. El repositorio excluye ambos para evitar que un `git pull` los sobrescriba.

## Referencias oficiales

- [Compatibilidad de lenguajes y frameworks en Hostinger](https://www.hostinger.com/support/which-programming-languages-and-frameworks-are-supported-at-hostinger/)
- [Guía de despliegue Django en VPS](https://www.hostinger.com/tutorials/django-tutorial/)
- [Despliegue de React/Vite](https://www.hostinger.com/tutorials/how-to-deploy-react-app/)
