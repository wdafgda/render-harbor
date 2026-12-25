#!/bin/sh
set -e
: "${UUID:?set UUID env var}"
: "${FEED_TOKEN:?set FEED_TOKEN env var}"
PORT="${PORT:-10000}"
# Public hostname for subscription links. Set PUBLIC_HOST on platforms that
# do not inject one (e.g. Hoskes: PUBLIC_HOST=render-harbor.cloud.hoskes.com).
# Render injects RENDER_EXTERNAL_HOSTNAME automatically.
HOST="${PUBLIC_HOST:-${RENDER_EXTERNAL_HOSTNAME:-${RAILWAY_PUBLIC_DOMAIN:-${KOYEB_PUBLIC_DOMAIN:-}}}}"
if [ -z "$HOST" ] && [ -n "${FLY_APP_NAME:-}" ]; then HOST="$FLY_APP_NAME.fly.dev"; fi
# normalize: strip scheme, path, port, trailing dot/slash
HOST=$(printf '%s' "$HOST" | sed -e 's#^[a-zA-Z][a-zA-Z0-9+.-]*://##' -e 's#/.*$##' -e 's#:[0-9]*$##' -e 's#\.$##')
if [ -z "$HOST" ]; then
  echo "WARNING: no PUBLIC_HOST / platform hostname set; subscription links will use localhost and will NOT work. Set PUBLIC_HOST to this service's public domain." >&2
  HOST="localhost"
fi
echo "subscription host: $HOST"
mkdir -p /tmp/lists /tmp/feed
for f in /etc/app/seeds/*.yaml; do cp "$f" "/tmp/lists/$(basename "$f")"; done
# Refresh upstreams from the public VPNGate rolling pool; bundled seeds
# remain as fallback if the refresh fails or a country has no candidates.
timeout 240 python3 /etc/app/refresh_seeds.py /tmp/lists || echo "seed refresh failed, using bundled seeds" >&2
sed "s/__UUID__/$UUID/g" /etc/app/core.yaml.tmpl > /tmp/core.yaml
# generate subscription feed for this host
: > /tmp/feed/list.txt
for cc in jp kr tw hk us gb au vn th; do
  CC=$(echo "$cc" | tr a-z A-Z)
  echo "vless://$UUID@$HOST:443?encryption=none&security=tls&sni=$HOST&fp=chrome&type=ws&host=$HOST&path=%2Fch%2F$cc#$CC-Home-render" >> /tmp/feed/list.txt
done
base64 /tmp/feed/list.txt | tr -d '\n' > /tmp/feed/list.b64
cat > /tmp/edge.conf <<EOF
{
	auto_https off
	admin off
}
:$PORT {
	handle /feed-$FEED_TOKEN {
		root * /tmp/feed
		rewrite * /list.b64
		header Content-Type "text/plain; charset=utf-8"
		file_server
	}
	handle /ch/jp {
		reverse_proxy 127.0.0.1:18100
	}
	handle /ch/kr {
		reverse_proxy 127.0.0.1:18101
	}
	handle /ch/tw {
		reverse_proxy 127.0.0.1:18102
	}
	handle /ch/hk {
		reverse_proxy 127.0.0.1:18103
	}
	handle /ch/us {
		reverse_proxy 127.0.0.1:18104
	}
	handle /ch/gb {
		reverse_proxy 127.0.0.1:18105
	}
	handle /ch/au {
		reverse_proxy 127.0.0.1:18106
	}
	handle /ch/vn {
		reverse_proxy 127.0.0.1:18107
	}
	handle /ch/th {
		reverse_proxy 127.0.0.1:18108
	}
	handle {
		header Content-Type "text/html; charset=utf-8"
		respond "<!doctype html><html><head><meta charset=utf-8><title>Harbor</title></head><body><h1>Harbor</h1><p>Service is running.</p></body></html>" 200
	}
}
EOF
GOMEMLIMIT=100MiB /usr/local/bin/core -d /tmp -f /tmp/core.yaml &
exec env GOMEMLIMIT=32MiB /usr/local/bin/edge run --config /tmp/edge.conf --adapter caddyfile
