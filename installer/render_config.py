#!/usr/bin/env python3
"""Render AdGuardHome.yaml (schema 35) for a fresh installation.  Stdlib + PyYAML.
No host-specific value is hardcoded: everything comes from arguments.  Never prints the password."""
import argparse
import os
import sys

import yaml


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--agh-dir', required=True)
    ap.add_argument('--listen-ip', default='127.0.0.1')
    ap.add_argument('--allow-client', action='append', default=[])
    ap.add_argument('--admin-user', default='admin')
    ap.add_argument('--password-hash', required=True)
    ap.add_argument('--admin-bind', default='127.0.0.1:3000')
    ap.add_argument('--cache-size', type=int, default=33554432)
    ap.add_argument('--tls-host', default='')
    ap.add_argument('--tls-cert', default='')
    ap.add_argument('--tls-key', default='')
    ap.add_argument('--nextdns-id', default='')
    ap.add_argument('--doh', action='store_true', help='serve DoH on the listen address (the web UI shares that HTTPS listener)')
    ap.add_argument('--upstream', action='append', default=[])
    a = ap.parse_args()

    exposed = a.listen_ip not in ('127.0.0.1', '::1')
    if a.doh and not (a.tls_host and a.tls_cert and a.tls_key):
        sys.exit('--doh needs --tls-host, --tls-cert and --tls-key')
    if exposed and not a.allow_client:
        sys.exit('refusing to listen on %s without --allow-client (no open resolver by default)' % a.listen_ip)

    upstreams = a.upstream or ['tls://dns.google', 'https://dns.google/dns-query']
    ups = ['# DEFAULT upstreams (Master Blocklist is the only filtering policy)'] + upstreams
    if a.nextdns_id:
        nd = ['tls://%s.dns.nextdns.io' % a.nextdns_id, 'https://dns.nextdns.io/%s' % a.nextdns_id]
        ups += ['# OPTIONAL NextDNS relay for selected hosts',
                '[/youtube.com/youtube-nocookie.com/youtubei.googleapis.com/youtube.googleapis.com/googlevideo.com/]' + ' '.join(nd)]
    tls = {'enabled': False, 'server_name': '', 'force_https': False, 'port_https': 443, 'port_dns_over_tls': 853,
           'port_dns_over_quic': 853, 'port_dnscrypt': 0, 'dnscrypt_config_file': '', 'allow_unencrypted_doh': False,
           'certificate_chain': '', 'private_key': '', 'certificate_path': '', 'private_key_path': '', 'strict_sni_check': False}
    if a.tls_host and a.tls_cert and a.tls_key:
        tls.update(enabled=True, server_name=a.tls_host, force_https=True, certificate_path=a.tls_cert, private_key_path=a.tls_key)

    cfg = {
        'http': {'pprof': {'port': 6060, 'enabled': False}, 'address': a.admin_bind, 'session_ttl': '30d',
                 'doh': {'routes': ['GET /dns-query', 'POST /dns-query', 'GET /dns-query/{ClientID}', 'POST /dns-query/{ClientID}'], 'insecure_enabled': False}},
        'users': [{'name': a.admin_user, 'password': a.password_hash}],
        'auth_attempts': 5, 'block_auth_min': 15, 'http_proxy': '', 'language': 'en', 'theme': 'auto',
        'dns': {
            'bind_hosts': [a.listen_ip], 'port': 53,
            'anonymize_client_ip': False,
            'ratelimit': 60 if not exposed else 30, 'ratelimit_subnet_len_ipv4': 32, 'ratelimit_subnet_len_ipv6': 56,
            'ratelimit_whitelist': [], 'refuse_any': True,
            'upstream_dns': ups, 'upstream_dns_file': '', 'bootstrap_dns': ['8.8.8.8', '1.1.1.1'],
            'fallback_dns': ['https://dns.quad9.net/dns-query', 'tls://one.one.one.one'],
            'upstream_mode': 'load_balance', 'fastest_timeout': '1s', 'upstream_timeout': '3s',
            'allowed_clients': a.allow_client, 'disallowed_clients': [],
            'blocked_hosts': ['version.bind', 'id.server', 'hostname.bind'],
            'trusted_proxies': ['127.0.0.0/8', '::1/128'],
            'cache_enabled': True, 'cache_size': a.cache_size, 'cache_ttl_min': 0, 'cache_ttl_max': 0,
            'cache_optimistic': True, 'cache_optimistic_answer_ttl': '30s', 'cache_optimistic_max_age': '12h',
            'edns_client_subnet': {'custom_ip': '', 'enabled': True, 'use_custom': False},
            'enable_dnssec': True, 'aaaa_disabled': False, 'handle_ddr': True, 'serve_plain_dns': True,
            'serve_http3': False, 'use_http3_upstreams': False, 'use_dns64': False, 'dns64_prefixes': [],
            'bogus_nxdomain': [], 'local_ptr_upstreams': [], 'use_private_ptr_resolvers': False,
            'private_networks': [], 'ipset': [], 'ipset_file': '', 'hostsfile_enabled': True,
            'max_goroutines': 300, 'pending_requests': {'enabled': True}, 'bootstrap_prefer_ipv6': False,
        },
        'tls': tls,
        'querylog': {'enabled': True, 'file_enabled': True, 'interval': '30d', 'size_memory': 1000, 'ignored': [], 'ignored_enabled': False, 'dir_path': ''},
        'statistics': {'enabled': True, 'interval': '30d', 'ignored': [], 'ignored_enabled': False, 'dir_path': ''},
        'filters': [{'enabled': True, 'url': os.path.join(a.agh_dir, 'userfilters/validated.txt'), 'name': 'Intelligent-DNS-Engine Master', 'id': 1900000001}],
        'whitelist_filters': [], 'user_rules': [],
        'dhcp': {'enabled': False, 'interface_name': '', 'local_domain_name': 'lan',
                 'dhcpv4': {'gateway_ip': '', 'subnet_mask': '', 'range_start': '', 'range_end': '', 'lease_duration': 86400, 'icmp_timeout_msec': 1000, 'options': []},
                 'dhcpv6': {'range_start': '', 'lease_duration': 86400, 'ra_slaac_only': False, 'ra_allow_slaac': False}},
        'filtering': {
            'blocking_ipv4': '', 'blocking_ipv6': '', 'blocking_mode': 'default', 'blocked_response_ttl': 10,
            'filters_update_interval': 1, 'filtering_enabled': True, 'rewrites_enabled': True, 'rewrites': [],
            'parental_enabled': False, 'safebrowsing_enabled': True, 'protection_enabled': True, 'protection_disabled_until': None,
            'parental_block_host': 'family-block.dns.adguard.com', 'safebrowsing_block_host': 'standard-block.dns.adguard.com',
            'safe_fs_patterns': [os.path.join(a.agh_dir, 'userfilters/*')], 'max_http_size': '256MB',
            'safebrowsing_cache_size': 1048576, 'safesearch_cache_size': 1048576, 'parental_cache_size': 1048576, 'cache_time': 30,
            'safe_search': {'enabled': False, 'bing': True, 'duckduckgo': True, 'ecosia': True, 'google': True, 'pixabay': True, 'yandex': True, 'youtube': True},
            'blocked_services': {'schedule': {'time_zone': 'Local'}, 'ids': []},
        },
        'clients': {'runtime_sources': {'whois': True, 'arp': True, 'rdns': True, 'dhcp': True, 'hosts': True}, 'persistent': []},
        'log': {'enabled': True, 'file': '', 'max_backups': 0, 'max_size': 100, 'max_age': 3, 'compress': False, 'local_time': False, 'verbose': False},
        'os': {'group': '', 'user': '', 'rlimit_nofile': 0},
        'schema_version': 35,
    }
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        yaml.safe_dump(cfg, f, sort_keys=False, default_flow_style=False, allow_unicode=True)


if __name__ == '__main__':
    main()
