#!/usr/bin/env bash
set -Eeuo pipefail

# Uso:
#   sudo DOMAIN=www.zentrafit.com WHATSAPP_NUMBER=573054794176 ./deploy/setup-vps.sh
# El script no recibe contraseñas ni secretos por argumentos; genera la SECRET_KEY
# localmente y deja el archivo de entorno fuera del repositorio.

if [[ "${EUID}" -ne 0 ]]; then
  echo "Ejecuta este script con sudo o como root." >&2
  exit 1
fi

DOMAIN="${DOMAIN:?Define DOMAIN, por ejemplo DOMAIN=www.zentrafit.com}"
WHATSAPP_NUMBER="${WHATSAPP_NUMBER:?Define WHATSAPP_NUMBER en formato internacional}"
ROOT_DOMAIN="${DOMAIN#www.}"
WWW_DOMAIN="www.${ROOT_DOMAIN}"
APP_DIR="${APP_DIR:-/opt/zentrafit}"
DEPLOY_USER="${DEPLOY_USER:-zentrafit}"
ENV_DIR="/etc/zentrafit"
ENV_FILE="${ENV_DIR}/zentrafit.env"

if [[ "${DOMAIN}" == *"/"* || "${DOMAIN}" == *" "* ]]; then
  echo "DOMAIN debe ser un dominio sin protocolo, barra ni espacios." >&2
  exit 1
fi

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y git curl nginx nodejs python3 python3-venv python3-dev build-essential default-libmysqlclient-dev pkg-config

# Vite 7 requiere Node moderno. Si la imagen Ubuntu trae una versión antigua,
# se instala Node 22 desde NodeSource antes de ejecutar pnpm.
if ! command -v node >/dev/null 2>&1 || ! node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)'; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  DEBIAN_FRONTEND=noninteractive apt-get install -y nodejs
fi

if ! id -u "${DEPLOY_USER}" >/dev/null 2>&1; then
  useradd --system --create-home --shell /bin/bash "${DEPLOY_USER}"
fi

mkdir -p "${APP_DIR}" "${ENV_DIR}"
chown -R "${DEPLOY_USER}:www-data" "${APP_DIR}"
chown "root:${DEPLOY_USER}" "${ENV_DIR}"
chmod 750 "${ENV_DIR}"
git config --global --add safe.directory "${APP_DIR}"

if [[ ! -d "${APP_DIR}/.git" ]]; then
  git clone https://github.com/sauma02/zentrafit.git "${APP_DIR}"
fi

cd "${APP_DIR}"
git fetch origin
git checkout main
git pull --ff-only origin main
chown -R "${DEPLOY_USER}:www-data" "${APP_DIR}"

run_as_app() {
  # Shell no-login: algunas imágenes VPS tienen un perfil que invoca sudo,
  # lo que rompe ejecuciones no interactivas aunque el proceso sea root.
  runuser -u "${DEPLOY_USER}" -- env HOME="/home/${DEPLOY_USER}" bash -c "$*"
}

run_as_app "python3 -m venv '${APP_DIR}/.venv'"
run_as_app "'${APP_DIR}/.venv/bin/pip' install --upgrade pip && '${APP_DIR}/.venv/bin/pip' install -r '${APP_DIR}/requirements.txt'"

if ! command -v pnpm >/dev/null 2>&1; then
  npm install --global pnpm@10.4.1
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  SECRET_KEY="$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(64))
PY
)"
  cat > "${ENV_FILE}" <<EOF
DJANGO_DEBUG=false
ZENTRAFIT_SECRET_KEY=${SECRET_KEY}
DJANGO_ALLOWED_HOSTS=${ROOT_DOMAIN},www.${ROOT_DOMAIN}
DJANGO_CSRF_TRUSTED_ORIGINS=https://${ROOT_DOMAIN},https://www.${ROOT_DOMAIN}
DJANGO_CORS_ALLOWED_ORIGINS=https://${ROOT_DOMAIN},https://www.${ROOT_DOMAIN}
DJANGO_EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
DJANGO_DEFAULT_FROM_EMAIL=no-reply@${DOMAIN}
DJANGO_SECURE_HSTS_SECONDS=31536000
EOF
  chmod 640 "${ENV_FILE}"
  chown "root:${DEPLOY_USER}" "${ENV_FILE}"
  echo "Se creó ${ENV_FILE}. Configura aquí el backend de correo antes de usar facturas."
fi
chmod 640 "${ENV_FILE}"
chown "root:${DEPLOY_USER}" "${ENV_FILE}"

# El frontend solo recibe valores públicos y por eso se escribe dentro del proyecto.
cat > "${APP_DIR}/frontend/.env.production" <<EOF
VITE_DJANGO_BASE_URL=https://${DOMAIN}
VITE_PREVIEW_MODE=false
VITE_WHATSAPP_NUMBER=${WHATSAPP_NUMBER}
EOF
chown "${DEPLOY_USER}:www-data" "${APP_DIR}/frontend/.env.production"
chmod 640 "${APP_DIR}/frontend/.env.production"

run_as_app "cd '${APP_DIR}/frontend' && pnpm install --frozen-lockfile && pnpm build"
run_as_app "cd '${APP_DIR}' && set -a && source '${ENV_FILE}' && set +a && '${APP_DIR}/.venv/bin/python' manage.py migrate && '${APP_DIR}/.venv/bin/python' manage.py collectstatic --noinput && '${APP_DIR}/.venv/bin/python' manage.py check --deploy"

sed -e "s|__DOMAIN__|${DOMAIN}|g" -e "s|__ROOT_DOMAIN__|${ROOT_DOMAIN}|g" -e "s|__WWW_DOMAIN__|${WWW_DOMAIN}|g" -e "s|__APP_DIR__|${APP_DIR}|g" "${APP_DIR}/deploy/nginx-zentrafit.conf" > /etc/nginx/sites-available/zentrafit
sed -e "s|__DEPLOY_USER__|${DEPLOY_USER}|g" -e "s|__APP_DIR__|${APP_DIR}|g" "${APP_DIR}/deploy/zentrafit-gunicorn.service" > /etc/systemd/system/zentrafit-gunicorn.service
sed -e "s|__DEPLOY_USER__|${DEPLOY_USER}|g" -e "s|__APP_DIR__|${APP_DIR}|g" "${APP_DIR}/deploy/zentrafit-frontend.service" > /etc/systemd/system/zentrafit-frontend.service

ln -sfn /etc/nginx/sites-available/zentrafit /etc/nginx/sites-enabled/zentrafit
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl daemon-reload
systemctl enable --now zentrafit-gunicorn.service
systemctl enable --now zentrafit-frontend.service
systemctl restart nginx

cat <<EOF

ZentraFit quedó instalado en ${APP_DIR}.

Siguiente paso recomendado:
  sudo certbot --nginx -d ${DOMAIN} -d www.${DOMAIN}

Comprobaciones:
  systemctl status zentrafit-gunicorn zentrafit-frontend nginx
  curl -I https://${DOMAIN}/api/catalog/
  curl -I https://${DOMAIN}/
EOF
