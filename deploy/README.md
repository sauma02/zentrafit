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
DOMAIN=zentrafit.com WHATSAPP_NUMBER=573001234567 bash deploy/setup-vps.sh
```

Sustituye `zentrafit.com` y `573001234567` por tus valores reales. El dominio se escribe sin `https://` y el teléfono se escribe con código de país, solo dígitos.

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

Después de apuntar el DNS del dominio a la IP del VPS y comprobar que el puerto 80 responde, instala Certbot:

```bash
apt install -y certbot python3-certbot-nginx
certbot --nginx -d zentrafit.com -d www.zentrafit.com
```

El frontend ya se construye con `VITE_DJANGO_BASE_URL=https://zentrafit.com`. Si el dominio cambia, vuelve a ejecutar el script con el nuevo valor para reconstruirlo.

## Crear el administrador Django

```bash
cd /opt/zentrafit
runuser -u zentrafit -- .venv/bin/python manage.py createsuperuser
```

Rutas después de activar HTTPS:

```text
https://zentrafit.com/
https://zentrafit.com/admin-dashboard
https://zentrafit.com/admin/
https://zentrafit.com/api/catalog/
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
curl -I https://zentrafit.com/
curl -I https://zentrafit.com/api/catalog/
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
