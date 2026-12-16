#!/bin/bash
# Sourced by every shell script of the engine. Loads /etc/ide/ide.conf (or $IDE_CONF) without overriding the environment.
_ide_conf="${IDE_CONF:-/etc/ide/ide.conf}"
if [[ -r $_ide_conf ]]; then
  while IFS='=' read -r _k _v; do
    [[ $_k =~ ^[A-Z][A-Z0-9_]*$ ]] || continue
    _v="${_v%\"}"; _v="${_v#\"}"; _v="${_v%\'}"; _v="${_v#\'}"
    [[ -n ${!_k+x} ]] || export "$_k=$_v"
  done < <(grep -vE '^\s*(#|$)' "$_ide_conf")
fi
export IDE_HOME="${IDE_HOME:-/opt/intelligent-dns-engine}"
export AGH_DIR="${AGH_DIR:-/opt/AdGuardHome}"
export IDE_DNS_ADDR="${IDE_DNS_ADDR:-127.0.0.1}"
export IDE_IFACE="${IDE_IFACE:-$(ip -o route get 1.1.1.1 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p')}"
export IDE_TLS_HOST="${IDE_TLS_HOST:-}"
export IDE_DOH="${IDE_DOH:-1}"
unset _ide_conf _k _v
