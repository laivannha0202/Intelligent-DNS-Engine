# Installer and documentation delta (rc.2 -> rc.3)
| Item | Change | Verified |
|---|---|---|
| `install.sh` | new `--upstream URL` (repeatable) / `IDE_UPSTREAMS`; everything else unchanged (`-i`, `--dry-run`, `--doh`, `--profile`, `--vietnam`, `--listen-ip`, `--allow-client`, TLS flags, NextDNS, repair) | installer tests; all integration installs use it |
| `upgrade.sh` | transactional; `--rollback`, `--allow-downgrade` | 20/20 |
| `migrate.sh` | transactional; `--rollback`; TLS/DoH detection | 23/23, dry-run on the real production yaml (read-only) |
| `restore.sh` | transactional; `--yes`, `--rollback`, `--only revisions` (was `master`) | 42/42 |
| `ide` CLI | `doctor` shows health class and per-task state, watchdog failure is a warning; `qlog` is a heavy task; `restore` passes `--yes` | doctor exercised in every test |
| Docs (EN+VI in each file) | BACKUP_RESTORE, MIGRATION_GUIDE, TROUBLESHOOTING, CONFIGURATION, SOURCE_MANAGEMENT, ARCHITECTURE, TESTING_GUIDE, LIMITATIONS, README quick-install sections 12-13 | links checked; commands read from code |
| Breaking changes | `restore.sh --only master` is now `--only revisions` (old rc.1/rc.2 backups still verify and restore); restoring into `/` needs `--yes` or a terminal; first update after upgrading rebuilds the Master once | documented in CHANGELOG |
| Not done | Vietnamese review by a native reader; screenshots/diagrams for the wizard; docs for the Cloudflare Gateway option (needs your endpoint) | - |
