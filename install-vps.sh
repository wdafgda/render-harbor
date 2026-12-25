#!/bin/sh
# Install harbor (residential-exit node) natively on a small VPS.
# Usage: PORT=<forwarded-port> DOMAIN=<optional-domain> sh install-vps.sh
set -e
PORT="${PORT:-10000}"
DOMAIN="${DOMAIN:-}"
ARCH=$(uname -m)
case "$ARCH" in
  aarch64|arm64) GOARCH=arm64 ;;
  x86_64|amd64) GOARCH=amd64 ;;
  *) echo "unsupported arch: $ARCH"; exit 1 ;;
esac
echo "arch=$GOARCH port=$PORT domain=${DOMAIN:-none}"

apt-get update -qq
apt-get install -y -qq python3 curl tar ca-certificates >/dev/null

# mihomo core
if [ ! -x /usr/local/bin/core ]; then
  curl -fsSL "https://github.com/MetaCubeX/mihomo/releases/download/v1.19.35/mihomo-linux-$GOARCH-v1.19.35.gz" \
    | gzip -d > /usr/local/bin/core
  chmod +x /usr/local/bin/core
fi
# caddy edge
if [ ! -x /usr/local/bin/edge ]; then
  curl -fsSL "https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_linux_$GOARCH.tar.gz" \
    | tar -xz -C /tmp caddy
  mv /tmp/caddy /usr/local/bin/edge
  chmod +x /usr/local/bin/edge
fi

# app code
mkdir -p /opt/harbor
curl -fsSL https://codeload.github.com/wdafgda/render-harbor/tar.gz/refs/heads/main \
  | tar -xz -C /opt/harbor --strip-components=1
ln -sfn /opt/harbor/app /etc/app

# env (keep existing secrets)
if [ ! -f /root/harbor.env ]; then
  cat > /root/harbor.env <<EOF
UUID=$(cat /proc/sys/kernel/random/uuid)
FEED_TOKEN=$(openssl rand -hex 16)
EOF
  chmod 600 /root/harbor.env
fi
. /root/harbor.env
HOST="${DOMAIN:-$(curl -fsSL https://api.ipify.org || hostname -I | awk '{print $1}')}"

cat > /usr/local/bin/harbor-restart <<EOF
#!/bin/sh
pkill -f 'core -d /tmp' 2>/dev/null; pkill -f 'edge run' 2>/dev/null; sleep 2
. /root/harbor.env
PORT=$PORT PUBLIC_HOST=$HOST UUID=\$UUID FEED_TOKEN=\$FEED_TOKEN \\
  nohup sh /etc/app/start.sh > /var/log/harbor.log 2>&1 &
echo started
EOF
chmod +x /usr/local/bin/harbor-restart
/usr/local/bin/harbor-restart

# daily upstream refresh via restart
(crontab -l 2>/dev/null | grep -v harbor-restart; echo "0 4 * * * /usr/local/bin/harbor-restart") | crontab - 2>/dev/null || true

sleep 5
echo "--- log ---"
tail -20 /var/log/harbor.log || true
echo "--- done ---"
echo "host=$HOST port=$PORT"
echo "subscription path: /feed-\$FEED_TOKEN (see /root/harbor.env)"
echo "nodes: vless ws, path /ch/jp /ch/kr /ch/tw /ch/hk /ch/us /ch/gb /ch/au /ch/vn /ch/th"
