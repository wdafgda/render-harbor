#!/usr/bin/env python3
"""Refresh OpenVPN upstream seeds from the public VPNGate rolling pool.

Runs at container start. For each country, picks recent pool entries
(verified probes first), checks the exit IP really geolocates to that
country and is not an obvious cloud/hosting ASN, downloads the public
OpenVPN config, and writes a mihomo proxy-provider file. Any country
that cannot be refreshed keeps its bundled seed file.
"""
import base64
import json
import os
import re
import socket
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

POOL_URL = ("https://raw.githubusercontent.com/GeorgeXie2333/"
            "vpngate-list-mirror/main/pool/servers.json")
CONFIG_BASE = ("https://raw.githubusercontent.com/GeorgeXie2333/"
               "vpngate-list-mirror/main/")
COUNTRIES = ["jp", "kr", "tw", "hk", "us", "gb", "au", "vn", "th"]
MAX_PER_COUNTRY = 12
MAX_CANDIDATES = 40
CLOUD_HINTS = (
    "cloud", "hosting", "data center", "datacenter", "amazon", "google",
    "microsoft", "azure", "ovh", "hetzner", "digitalocean", "vultr",
    "linode", "xtom", "oracle", "alibaba", "tencent", "vps", "server",
    "choopa", "m247", "datacamp", "leaseweb", "contabo",
    "university", "academic", "softether", "institute", "college",
)


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "harbor/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def geo_ok(ip, cc):
    """True if ipinfo places ip in cc and org is not obvious hosting."""
    try:
        info = json.loads(fetch("https://ipwho.is/%s" % ip, 5))
    except Exception:
        return False
    if ip.startswith("219.100.37."):
        return False
    if (info.get("country_code") or "").lower() != cc:
        return False
    conn = info.get("connection") or {}
    org = ((conn.get("org") or "") + " " + (conn.get("isp") or "")).lower()
    return not any(h in org for h in CLOUD_HINTS)


def tcp_open(host, port):
    s = socket.socket()
    s.settimeout(4)
    try:
        s.connect((host, int(port)))
        return True
    except Exception:
        return False
    finally:
        s.close()


def parse_ovpn(text):
    fields = {}
    for key in ("proto", "remote", "cipher", "auth"):
        m = re.search(r"^%s\s+(.+)$" % key, text, re.M)
        if m:
            fields[key] = m.group(1).strip()
    for tag in ("ca", "cert", "key"):
        m = re.search(r"<%s>\s*(.*?)\s*</%s>" % (tag, tag), text, re.S)
        if m:
            fields[tag] = m.group(1).strip()
    return fields


def yaml_quote(value):
    return json.dumps(value)


def build_proxy(cc, idx, server, fields):
    remote = fields["remote"].split()
    host, port = remote[0], int(remote[1])
    proto = fields.get("proto", "tcp").lower()
    if proto.startswith("tcp"):
        proto = "tcp"
    lines = [
        "  - name: %s-R%d-%s" % (cc.upper(), idx, server["ip"]),
        "    type: openvpn",
        "    server: %s" % host,
        "    port: %d" % port,
        "    proto: %s" % proto,
        "    cipher: %s" % fields.get("cipher", "AES-128-CBC"),
        "    auth: %s" % fields.get("auth", "SHA1"),
        "    username: vpn",
        "    password: vpn",
    ]
    for tag in ("ca", "cert", "key"):
        lines.append("    %s: %s" % (tag, yaml_quote(fields[tag])))
    return "\n".join(lines)


def rank(server):
    probe = (server.get("vpn_probe") or {}).get("status")
    return (
        2 if probe == "verified" else (0 if probe == "failed" else 1),
        1 if server.get("present_in_latest_source") else 0,
        server.get("last_seen_at") or "",
    )


FALLBACK_URL = ("https://raw.githubusercontent.com/Au1rxx/"
                "free-vpn-subscriptions/main/output/by-country/clash-%s.yaml")

def fallback_proxies(cc):
    """Datacenter fallback from a public hourly-verified proxy list.

    Only used when no residential upstream is reachable (TW/HK).
    Keeps ss/vless/trojan entries whose server geolocates to cc and
    whose TCP port answers from here.
    """
    try:
        text = fetch(FALLBACK_URL % cc.upper(), 20).decode("utf-8", "ignore")
    except Exception:
        return []
    blocks = re.split(r"\n\s*-\s+", text)
    out = []
    for block in blocks[1:]:
        fields = {}
        lines = []
        for line in block.splitlines():
            m = re.match(r"\s*([a-zA-Z-]+):\s*(.*)$", line)
            if not m:
                continue
            key, val = m.group(1), m.group(2).strip()
            fields[key] = val
            if key != "name":
                lines.append("    %s: %s" % (key, val))
        if fields.get("type") not in ("ss", "vless", "trojan", "vmess", "hysteria2"):
            continue
        server, port = fields.get("server"), fields.get("port")
        if not server or not port or not port.isdigit():
            continue
        try:
            ip = socket.gethostbyname(server)
            info = json.loads(fetch("https://ipwho.is/%s" % ip, 5))
        except Exception:
            continue
        if (info.get("country_code") or "").lower() != cc:
            continue
        if fields.get("type") != "hysteria2" and not tcp_open(server, port):
            continue
        out.append("  - name: %s-F%d-%s\n%s" % (
            cc.upper(), len(out) + 1, server, "\n".join(lines)))
        if len(out) >= 8:
            break
    return out


def main(out_dir):
    try:
        pool = json.loads(fetch(POOL_URL, 30))
    except Exception as exc:
        print("seed refresh: pool fetch failed: %s" % exc, file=sys.stderr)
        return 0
    servers = pool.get("servers") or []
    for cc in COUNTRIES:
        rows = [s for s in servers
                if (s.get("country_code") or "").lower() == cc]
        rows.sort(key=rank, reverse=True)
        def try_one(server):
            if not geo_ok(server["ip"], cc):
                return None
            try:
                cfg = json.loads(fetch(
                    CONFIG_BASE + server["config"]["path"], 10))
                text = base64.b64decode(
                    cfg["openvpn_config_base64"]).decode("utf-8", "ignore")
                fields = parse_ovpn(text)
                if not all(k in fields for k in
                           ("remote", "ca", "cert", "key")):
                    return None
                proto = fields.get("proto", "tcp").lower()
                remote = fields["remote"].split()
                if not proto.startswith("tcp"):
                    return None
                if not tcp_open(remote[0], remote[1]):
                    return None
                return (server, fields)
            except Exception:
                return None

        seen_ips = set()
        candidates = []
        for server in rows:
            if server["ip"] in seen_ips:
                continue
            seen_ips.add(server["ip"])
            candidates.append(server)
            if len(candidates) >= MAX_CANDIDATES:
                break
        with ThreadPoolExecutor(max_workers=18) as pool_exec:
            results = list(pool_exec.map(try_one, candidates))
        proxies = [build_proxy(cc, i + 1, server, fields)
                   for i, (server, fields) in enumerate(
                       [r for r in results if r][:MAX_PER_COUNTRY])]
        if not proxies:
            proxies = fallback_proxies(cc)
            if proxies:
                print("seed refresh: %s -> %d fallback upstreams"
                      % (cc, len(proxies)))
        if proxies:
            path = os.path.join(out_dir, cc + ".yaml")
            with open(path, "w") as fh:
                fh.write("proxies:\n" + "\n".join(proxies) + "\n")
            print("seed refresh: %s -> %d upstreams" % (cc, len(proxies)))
        else:
            print("seed refresh: %s kept bundled seeds" % cc)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/lists"))
