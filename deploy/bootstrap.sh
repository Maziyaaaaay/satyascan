#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 22.04/24.04 VM (Oracle Cloud Always Free
# Ampere A1 recommended - see deploy/README.md). Run on the VM as the default
# `ubuntu` user:
#
#   curl -fsSL https://raw.githubusercontent.com/Maziyaaaaay/satyascan/main/deploy/bootstrap.sh | bash
#
# Safe to re-run. It installs Docker, opens ports 80/443 in the VM's own
# firewall, clones the repo to ~/satyascan, and creates .env from the
# template if missing. It does NOT start the app until .env has DOMAIN set.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/Maziyaaaaay/satyascan.git}"
APP_DIR="${APP_DIR:-$HOME/satyascan}"
# Branch to deploy - override to try an unmerged branch, e.g.
#   curl -fsSL .../<branch>/deploy/bootstrap.sh | BRANCH=<branch> bash
BRANCH="${BRANCH:-main}"

echo "==> Installing Docker"
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

echo "==> Opening ports 80/443 in the VM firewall"
# Oracle's Ubuntu images ship iptables rules that REJECT everything except
# SSH, separately from the cloud Security List - both must allow 80/443.
for port in 80 443; do
  RULE=(INPUT -m state --state NEW -p tcp --dport "$port" -j ACCEPT)
  sudo iptables -C "${RULE[@]}" 2>/dev/null || sudo iptables -I "${RULE[@]}"
done
sudo iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null || sudo iptables -I INPUT -p udp --dport 443 -j ACCEPT
if command -v netfilter-persistent >/dev/null 2>&1; then
  sudo netfilter-persistent save
fi

echo "==> Adding 2GB swap (headroom for image builds)"
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "==> Fetching SatyaScan"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch origin "$BRANCH"
  git -C "$APP_DIR" checkout "$BRANCH"
  git -C "$APP_DIR" pull --ff-only origin "$BRANCH"
else
  git clone --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi
cd "$APP_DIR"
mkdir -p data

if [ ! -f .env ]; then
  cp .env.example .env
  KEY=$(python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
  SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
  sed -i "s|^FIELD_ENCRYPTION_KEY=.*|FIELD_ENCRYPTION_KEY=$KEY|" .env
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$SECRET|" .env
  sed -i "s|^APP_ENV=.*|APP_ENV=production|" .env
  PUBLIC_IP=$(curl -fsS https://api.ipify.org || echo "")
  if [ -n "$PUBLIC_IP" ]; then
    sed -i "s|^DOMAIN=.*|DOMAIN=${PUBLIC_IP//./-}.sslip.io|" .env
  fi
  echo
  echo "Created .env with fresh FIELD_ENCRYPTION_KEY / SECRET_KEY."
  echo "IMPORTANT: if you are moving from Railway, replace FIELD_ENCRYPTION_KEY"
  echo "with the value from Railway so existing encrypted data stays readable."
fi

# Compose interpolates ${DOMAIN} from a .env next to the compose file.
ln -sfn ../.env docker/.env

echo
echo "Next: edit $APP_DIR/.env (API keys, DOMAIN), then run:"
echo "  cd $APP_DIR && sudo docker compose -f docker/docker-compose.prod.yml up -d --build"
