"""Runtime configuration shared by all engine scripts (stdlib only).

Values come from the environment, falling back to the key=value file named by
IDE_CONF (default /etc/ide/ide.conf).  Nothing host-specific is hardcoded."""
import os


def _load(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                v = v.strip().strip('"').strip("'")
                os.environ.setdefault(k.strip(), v)
    except OSError:
        pass


_load(os.environ.get('IDE_CONF', '/etc/ide/ide.conf'))

HOME = os.environ.get('IDE_HOME', '/opt/intelligent-dns-engine')
AGH = os.environ.get('AGH_DIR', '/opt/AdGuardHome')
DNS_ADDR = os.environ.get('IDE_DNS_ADDR', '127.0.0.1')
TLS_HOST = os.environ.get('IDE_TLS_HOST', '')
NEXTDNS_ID = os.environ.get('IDE_NEXTDNS_ID', '')
RELAY_KNOWN_IPS = set(x for x in os.environ.get('IDE_RELAY_KNOWN_IPS', '').replace(',', ' ').split() if x)
# Clients whose queries are never treated as household traffic (the host itself, benchmarks).
SELF_IPS = {'127.0.0.1', '::1', DNS_ADDR} | set(
    x for x in os.environ.get('IDE_SELF_IPS', '').replace(',', ' ').split() if x)
UA = 'intelligent-dns-engine/1.0 (self-hosted DNS filter research)'


def enabled_sources(sources):
    """Sources the pipeline may download and use.  `enabled: false` means NOT downloaded and NOT used - including exceptions-only sources
    (convert == 'exceptions'), whose @@ rules would otherwise silently remove blocks.  A missing flag means enabled."""
    return {k: v for k, v in sources.items() if v.get('enabled', True) is not False}
