# Docker Dashboard Image

This runs `mtproto-proxy` and the upstream dashboard in one container.

The dashboard is patched with `MTPROTO_DASHBOARD_CONTAINER=1` so it:

- reads proxy logs from `/var/log/mtproto-proxy/proxy.log`
- asks the container supervisor to restart the proxy instead of calling `systemctl`
- uses the mounted `/opt/mtproto-proxy/config.toml`

Host-level `mtbuddy` integrations are intentionally not run in this mode. That means no host-managed `nfqws`, TCPMSS rules, policy-routing tunnels, masking recovery timers, or systemd services.

## Quick Start

```bash
cd hack/docker-dashboard
cp config.toml.example config.toml
openssl rand -hex 16
nano config.toml
docker compose up -d --build
```

Dashboard:

```text
http://127.0.0.1:61208
```

Proxy endpoint:

```text
89.167.25.200:9443
```

Metrics:

```bash
curl -s http://127.0.0.1:9400/metrics | head
```

## Links

The dashboard can generate links for configured users. You can also generate them manually from the config:

```bash
docker compose exec mtproto-dockerdash python3 - <<'PY'
import binascii, tomllib
from pathlib import Path
cfg = tomllib.loads(Path('/opt/mtproto-proxy/config.toml').read_text())
server = cfg['server'].get('public_ip', '89.167.25.200')
port = cfg['server'].get('port', 9443)
domain = cfg['censorship'].get('tls_domain', 'google.com')
domain_hex = binascii.hexlify(domain.encode()).decode()
for user, secret in cfg.get('access', {}).get('users', {}).items():
    print(user, f'tg://proxy?server={server}&port={port}&secret=ee{secret}{domain_hex}')
PY
```

## Notes for Censored Networks

Port `9443` avoids conflicts with the existing cx43 Nginx Proxy Manager on `443`. If a region or ISP blocks non-443 TLS-looking traffic, use a dedicated IP/VPS where this container can publish `443:9443`.

For Russia-facing networks, `tls_domain = "wb.ru"` is a reasonable starting camouflage domain. If users get stuck on "Updating...", test direct IP vs DNS, avoid AAAA records until IPv6 is verified, and consider moving the public mapping to `443/tcp`.

