# Intelligent-DNS-Engine

Self-managed DNS filtering engine built on AdGuard Home, designed for low-resource servers (validated on 2 vCPU / 952 MiB RAM).

**This tree is the `v0.5.0` baseline**: the Phase 1-5 pipeline exported from a production host, with every host-specific value
(IP addresses, hostnames, interface, relay profile ID) moved into `/etc/ide/ide.conf` and read through `engine/idecfg.py` / `engine/ide-env.sh`.
Behaviour is unchanged from Phase 5. Later versions add the resource governor, shared scheduler lock, installer, backup/restore and more.

Status: private development repository. No license has been granted yet (see `LICENSE.md`).
