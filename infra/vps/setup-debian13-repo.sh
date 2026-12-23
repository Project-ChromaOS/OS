#!/usr/bin/env bash
set -euo pipefail

DOMAIN="repo.code002.xyz"
EMAIL=""
DEPLOY_USER="chromaos-repo"
DEPLOY_PUBKEY=""
DEPLOY_PUBKEY_FILE=""
REPO_ROOT="/srv/chromaos-repo"
TRAFFIC_MODE="total"
IFACE="auto"
ENABLE_TLS=0
SWAP_MB=1024

usage() {
  cat <<'EOF'
Usage: sudo bash setup-debian13-repo.sh [options]

Options:
  --domain <host>           VirtualHost domain (default: repo.code002.xyz)
  --email <email>           Email for Certbot Let's Encrypt notifications
  --deploy-user <user>      Non-root SSH/rsync deploy user (default: chromaos-repo)
  --deploy-key "<pubkey>"   SSH public key string for deploy user
  --deploy-key-file <path>  File containing SSH public key for deploy user
  --traffic-mode <mode>     vnstat quota accounting: total (rx+tx) or tx (default: total)
  --iface <nic>             Network interface for vnstat (default: auto)
  --swap-mb <mb>            Swapfile size in MiB if no swap is active (default: 1024, 0 to skip)
  --enable-tls              Run certbot --nginx for HTTPS immediately (DNS must already point here)
  -h, --help                Show help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --domain) DOMAIN="$2"; shift 2 ;;
    --email) EMAIL="$2"; shift 2 ;;
    --deploy-user) DEPLOY_USER="$2"; shift 2 ;;
    --deploy-key) DEPLOY_PUBKEY="$2"; shift 2 ;;
    --deploy-key-file) DEPLOY_PUBKEY_FILE="$2"; shift 2 ;;
    --traffic-mode) TRAFFIC_MODE="$2"; shift 2 ;;
    --iface) IFACE="$2"; shift 2 ;;
    --swap-mb) SWAP_MB="$2"; shift 2 ;;
    --enable-tls) ENABLE_TLS=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root (sudo)." >&2
  exit 1
fi

case "$TRAFFIC_MODE" in
  total|tx) ;;
  *) echo "Invalid --traffic-mode: $TRAFFIC_MODE (expected total or tx)" >&2; exit 2 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -r /etc/os-release ]; then
  . /etc/os-release
  echo "Detected OS: ${PRETTY_NAME:-unknown}"
fi

# 1. Add swap safety for 1c1g VPS if none exists
if [ "$SWAP_MB" -gt 0 ] && [ -z "$(swapon --show --noheadings)" ] && [ ! -f /swapfile ]; then
  echo "Creating ${SWAP_MB} MiB /swapfile..."
  if command -v fallocate >/dev/null 2>&1; then
    fallocate -l "${SWAP_MB}M" /swapfile || dd if=/dev/zero of=/swapfile bs=1M count="$SWAP_MB" status=progress
  else
    dd if=/dev/zero of=/swapfile bs=1M count="$SWAP_MB" status=progress
  fi
  chmod 0600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# 2. Install base runtime packages (static hosting only; zero build deps)
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  nginx rsync vnstat ufw fail2ban python3-systemd certbot python3-certbot-nginx \
  ca-certificates curl iproute2 python3

# 3. Apply BBR & 1c1g sysctl tuning
install -Dpm 0644 "$SCRIPT_DIR/sysctl/99-chromaos-repo.conf" /etc/sysctl.d/99-chromaos-repo.conf
sysctl --system >/dev/null 2>&1 || true

# 4. Provision non-root deploy user + static repository directory layout
if ! id -u "$DEPLOY_USER" >/dev/null 2>&1; then
  useradd -m -s /bin/bash -U "$DEPLOY_USER"
  passwd -l "$DEPLOY_USER" >/dev/null 2>&1 || true
fi

if [ -n "$DEPLOY_PUBKEY_FILE" ]; then
  if [ ! -r "$DEPLOY_PUBKEY_FILE" ]; then
    echo "Deploy key file not readable: $DEPLOY_PUBKEY_FILE" >&2
    exit 1
  fi
  DEPLOY_PUBKEY="$(cat "$DEPLOY_PUBKEY_FILE")"
fi

if [ -n "$DEPLOY_PUBKEY" ]; then
  SSH_DIR="/home/$DEPLOY_USER/.ssh"
  install -d -m 0700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$SSH_DIR"
  AUTH_KEYS="$SSH_DIR/authorized_keys"
  touch "$AUTH_KEYS"
  while IFS= read -r key_line || [ -n "$key_line" ]; do
    key_line="${key_line%$'\r'}"
    [ -z "$key_line" ] && continue
    grep -qxF "$key_line" "$AUTH_KEYS" || echo "$key_line" >> "$AUTH_KEYS"
  done <<< "$DEPLOY_PUBKEY"
  chown "$DEPLOY_USER:$DEPLOY_USER" "$AUTH_KEYS"
  chmod 0600 "$AUTH_KEYS"
fi

install -d -m 0755 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$REPO_ROOT" "$REPO_ROOT/public" "$REPO_ROOT/public/rpm"

if [ ! -f "$REPO_ROOT/public/robots.txt" ]; then
  cat > "$REPO_ROOT/public/robots.txt" <<'EOF'
User-agent: *
Disallow: /
EOF
  chown "$DEPLOY_USER:$DEPLOY_USER" "$REPO_ROOT/public/robots.txt"
fi

if [ ! -f "$REPO_ROOT/public/index.html" ]; then
  cat > "$REPO_ROOT/public/index.html" <<EOF
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>ChromaOS RPM Repository</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; max-width: 680px; margin: 4rem auto; padding: 0 1.25rem; color: #18181b; line-height: 1.6; }
    code { background: #f4f4f5; padding: 0.15rem 0.35rem; border-radius: 4px; }
  </style>
</head>
<body>
  <h1>Project ChromaOS Package Repository</h1>
  <p>Fedora 45 ARM64 hardware, kernel, firmware, and Mesa incremental packages for ChromaOS.</p>
  <ul>
    <li>Browse packages: <a href="/rpm/"><code>/rpm/</code></a></li>
    <li>GPG public key: <a href="/RPM-GPG-KEY-chromaos"><code>/RPM-GPG-KEY-chromaos</code></a></li>
    <li>Project website: <a href="https://code002.xyz"><code>https://code002.xyz</code></a></li>
  </ul>
</body>
</html>
EOF
  chown "$DEPLOY_USER:$DEPLOY_USER" "$REPO_ROOT/public/index.html"
fi

# 5. Install Nginx vhost + connection/rate limits
install -Dpm 0644 "$SCRIPT_DIR/nginx/chromaos-limits.conf" /etc/nginx/conf.d/chromaos-limits.conf
install -Dpm 0644 "$SCRIPT_DIR/nginx/chromaos-throttle-normal.conf" /etc/nginx/snippets/chromaos-throttle.conf

sed "s/__DOMAIN__/${DOMAIN}/g" "$SCRIPT_DIR/nginx/chromaos-repo.conf.template" > /etc/nginx/sites-available/chromaos-repo.conf
ln -sf /etc/nginx/sites-available/chromaos-repo.conf /etc/nginx/sites-enabled/chromaos-repo.conf
rm -f /etc/nginx/sites-enabled/default

nginx -t
systemctl enable --now nginx
systemctl reload nginx

# 6. Configure vnstat + monthly 1 TB quota guard
if [ "$IFACE" = "auto" ]; then
  DETECTED_IFACE="$(ip route show default | awk '/default/ {for (i=1; i<=NF; i++) if ($i=="dev") {print $(i+1); exit}}')"
  if [ -n "$DETECTED_IFACE" ]; then
    IFACE="$DETECTED_IFACE"
  fi
fi

install -Dpm 0644 "$SCRIPT_DIR/traffic-guard/chromaos-traffic-guard.default" /etc/default/chromaos-traffic-guard
sed -i -e "s/^IFACE=.*/IFACE=\"${IFACE}\"/" -e "s/^TRAFFIC_MODE=.*/TRAFFIC_MODE=\"${TRAFFIC_MODE}\"/" /etc/default/chromaos-traffic-guard

systemctl enable --now vnstat
if [ "$IFACE" != "auto" ]; then
  vnstat --add -i "$IFACE" >/dev/null 2>&1 || true
fi

install -Dpm 0755 "$SCRIPT_DIR/traffic-guard/chromaos-traffic-guard" /usr/local/sbin/chromaos-traffic-guard
install -Dpm 0644 "$SCRIPT_DIR/traffic-guard/chromaos-traffic-guard.service" /etc/systemd/system/chromaos-traffic-guard.service
install -Dpm 0644 "$SCRIPT_DIR/traffic-guard/chromaos-traffic-guard.timer" /etc/systemd/system/chromaos-traffic-guard.timer
systemctl daemon-reload
systemctl enable --now chromaos-traffic-guard.timer
/usr/local/sbin/chromaos-traffic-guard --status || true

# 6b. Optional upstream Denial Fedora RPM mirror sync (daily)
install -Dpm 0755 "$SCRIPT_DIR/sync-denial/chromaos-sync-denial" /usr/local/sbin/chromaos-sync-denial
install -Dpm 0644 "$SCRIPT_DIR/sync-denial/chromaos-sync-denial.service" /etc/systemd/system/chromaos-sync-denial.service
install -Dpm 0644 "$SCRIPT_DIR/sync-denial/chromaos-sync-denial.timer" /etc/systemd/system/chromaos-sync-denial.timer
systemctl daemon-reload
systemctl enable --now chromaos-sync-denial.timer

# 7. Harden SSH & firewall
cat > /etc/fail2ban/jail.d/sshd-chromaos.conf <<'EOF'
[sshd]
enabled = true
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
EOF
systemctl enable --now fail2ban

ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

# 8. Optional Let's Encrypt HTTPS issuance (requires DNS A/AAAA -> this VPS first)
if [ "$ENABLE_TLS" -eq 1 ]; then
  TLS_ARGS=(--nginx --non-interactive --agree-tos --redirect -d "$DOMAIN")
  if [ -n "$EMAIL" ]; then
    TLS_ARGS+=(--email "$EMAIL")
  else
    TLS_ARGS+=(--register-unsafely-without-email)
  fi
  certbot "${TLS_ARGS[@]}"
  if ! grep -qE '^\s*http2\s+on;' /etc/nginx/sites-available/chromaos-repo.conf; then
    sed -i '/server_name /a\    http2 on;' /etc/nginx/sites-available/chromaos-repo.conf
  fi
  nginx -t
  systemctl reload nginx
fi

cat <<EOF

ChromaOS Debian 13 repository host ready!
  Domain:       http://${DOMAIN}/rpm/ (TLS: ${ENABLE_TLS})
  Web root:     ${REPO_ROOT}/public
  Deploy user:  ${DEPLOY_USER}
  Tracked NIC:  ${IFACE} (mode=${TRAFFIC_MODE})
  Quota check:  chromaos-traffic-guard --status

Next if TLS was not enabled yet:
  1. Point Cloudflare DNS '${DOMAIN}' -> this VPS IP (DNS Only / gray cloud!)
  2. Run: certbot --nginx -d ${DOMAIN} --redirect
EOF
