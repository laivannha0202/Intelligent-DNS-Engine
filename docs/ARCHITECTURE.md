# Architecture

Intelligent-DNS-Engine (IDE) runs a self-managed AdGuard Home (AGH) instance and feeds it one generated blocklist, the **Master**. IDE builds, gates and publishes the Master on a schedule. AGH serves DNS; IDE never sits in the DNS data path.

Version: `1.0.0-rc.2` (`VERSION`). Pinned AGH: `v1.0.2` (`installer/versions.env`). Rendered AGH config: schema version 35.

## Components

| Component | Location | Role |
|-----------|----------|------|
| Installer | `installer/install.sh`, `preflight.sh`, `render_config.py`, `render_units.py` | Preflight, download and verify AGH, render `AdGuardHome.yaml` and systemd units, write `/etc/ide/ide.conf` |
| Lifecycle scripts | `installer/upgrade.sh`, `migrate.sh`, `uninstall.sh` | Upgrade, adopt an existing install, remove |
| Config | `/etc/ide/ide.conf` | Host values and profile limits. Read through `engine/ide-env.sh` (bash) and `engine/idecfg.py` (python) |
| Scheduler wrapper | `engine/ide-run.sh` | Resource governor, then optional exclusive lock, then the task |
| Governor | `engine/governor.py` | Go / defer decision from host resources |
| Update pipeline | `engine/update-blocklists.sh` and the scripts it calls | Download, dedup, gate, publish the Master |
| Health and promotion | `engine/health-tick.sh`, `healthcheck.sh`, `confirm-master.sh` | Verify the published Master and promote or roll back |
| Discovery and quality | `engine/discover-sources.py`, `source-quality.py`, `source-watch.py` | Find and score candidate sources |
| Query-log intelligence | `engine/qlog_intel.py`, entry `qlog-intel.py` | Read-only candidate report from the AGH query log |
| Backup and recovery | `engine/ide-backup.sh`, `verify-backup.sh`, `restore.sh` | Snapshot, verify, restore |
| Maintenance | `engine/retention.py`, `drift.py`, `report.py` | Disk retention, drift report, daily report |
| Operator CLI | `engine/ide` (symlink `/usr/local/bin/ide`) | Single entry point for the commands below |
| Safe fetch | `engine/safefetch.py` | SSRF-restricted HTTPS fetch used by discovery |

## Data flow

```mermaid
flowchart TD
    T[systemd timer<br/>ide-master-update, ide-source-watch, ...] --> RUN[ide-run.sh --heavy]
    RUN --> GOV{governor.py}
    GOV -- exit 75: defer --> DEF[logs/deferred.log<br/>unit exits 75 = not a failure]
    GOV -- go --> LCK{flock update.lock}
    LCK -- busy --> DEF
    LCK -- acquired --> UPD[update-blocklists.sh]
    UPD --> DL[Staged conditional download<br/>https only, ETag/Last-Modified,<br/>min age per source, size caps]
    DL --> DD[deduplicate.py<br/>exact dedup]
    DD --> SD[semdedup.py<br/>provable reductions only]
    SD --> PG[publish-gate.py<br/>volume, syntax, shared-suffix guard]
    PG -- reject --> STOP[build not published<br/>reports/last-rejected.csv]
    PG --> SG[semantic-gate.py<br/>differential test through AGH engine]
    SG --> GT[gate.py<br/>valid-corpus FP check, coverage,<br/>resource guard in isolated AGH, netns]
    GT -- fail --> STOP
    GT --> SUM[SHA256SUMS]
    SUM --> VAL[write $AGH_DIR/userfilters/validated.txt<br/>symlink filters/pending]
    VAL --> RELOAD[AGH reloads filter natively<br/>no restart]
    RELOAD --> HT[ide-health timer<br/>confirm-master.sh]
    HT -- pass --> PROMO[promote: serving, previous, current]
    HT -- fail --> ROLL[restore previous Master<br/>candidate moved to filters/rejected]
```

Notes on the flowchart:

- The arrow from `PG` to `STOP` is a rejection. Any non-zero exit from a gate ends the run without publishing. `update-blocklists.sh` then copies the quarantine report when it exists (see [DEDUPLICATION.md](DEDUPLICATION.md)).
- `confirm-master.sh` runs from the health timer, not at the end of the update. A published Master is only promoted after the health checks pass (see below).

## Scheduler and lock policy

```mermaid
flowchart LR
    subgraph Light[light class: governor only]
        QL[ide-qlog-intel]
        SW[ide-source-watch --light]
    end
    subgraph Heavy[heavy class: governor + update.lock]
        MU[ide-master-update]
        DI[ide-discover]
        QU[ide-quality]
        RE[ide-retention]
        BA[ide-backup]
    end
    subgraph Health[own lock: health.lock]
        HE[ide-health, every 5 min]
    end
    Light --> GOV{governor.py}
    Heavy --> GOV
    GOV -- defer --> EXIT75[exit 75]
    GOV -- go, heavy --> FLOCK{flock -n update.lock}
    FLOCK -- busy --> EXIT75
    FLOCK -- held --> RUN[task runs, IDE_LOCK_HELD=1]
    HE --> HL{flock -n health.lock}
    HL -- busy --> EXIT0[exit 0, skipped]
    HL -- held --> CHECK[healthcheck.sh]
```

Rules, as implemented in `engine/ide-run.sh` and `engine/health-tick.sh`:

1. Every background task goes through `ide-run.sh`. The governor runs first for every class.
2. Heavy tasks take an exclusive `flock` on `$IDE_HOME/update.lock`. Update, discovery, quality, retention and backup share this lock, so at most one runs at a time.
3. A busy lock or a deferral returns exit 75. Units set `SuccessExitStatus=75`, so a deferral is not a failure.
4. The kernel releases `flock` locks when the holder dies, so a crash cannot leave a stale lock.
5. The health check uses `health.lock` and is never blocked by a build.
6. `ide-run.sh` runs the task with `nice -n 15 ionice -c3`. The `--light` class skips the lock.
7. A governor error other than 0 or 75 propagates as its own exit code, which is not 75 and therefore reported as a unit failure.

### Governor checks

`engine/governor.py` reads host state and defers when a threshold is crossed. Defaults come from the profile (see [CONFIGURATION.md](CONFIGURATION.md)).

| Check | Source | Config key |
|-------|--------|------------|
| Available memory | `MemAvailable` | `IDE_MIN_MEM_KB` |
| Memory pressure | PSI `some avg10` | `IDE_MAX_PSI` |
| Load per CPU | load average / CPU count | `IDE_MAX_LOAD_PER_CPU` |
| CPU steal | steal % | `IDE_MAX_STEAL` (default 20) |
| Swap-in rate | pages per second | `IDE_MAX_SWAPIN` (default 200) |
| Free disk | free MB on `IDE_HOME` | `IDE_MIN_DISK_MB` |

AGH resident memory is read and reported but is not a limit.

`update-blocklists.sh` also has its own hard-coded pre-checks: `MemAvailable` below 335872 kB and free disk at or below 1024 MB stop the run. A second `MemAvailable` check with a 320000 kB threshold appears later in the same script. Both are fixed values, not read from `ide.conf`.

## Transactions, task state and health classes

- **Transactions.** `installer/migrate.sh`, `installer/upgrade.sh` and `engine/restore.sh` use `engine/lib-tx.sh`. Each change is journalled, and a failure or signal rolls back every journalled path. A hard kill leaves `current` in the journal directory (`$IDE_HOME/.migrate/`, `.upgrade/`, `.restore/`); the matching `--rollback` clears it.
- **Task state.** `engine/ide-run.sh` writes `logs/task.<name>.status` (`<epoch> <rc> ok|deferred|failed`) and counts consecutive deferrals in `logs/task.<name>.defer`.
- **Health classes.** `engine/healthclass.sh` prints one of `ok`, `process`, `dns-core`, `upstream`, `external-network`, `transport`, `tls`, `filter`, `memory`. `engine/health-tick.sh` restarts AdGuard Home only for `process`, `dns-core` or `memory` (RSS above `IDE_AGH_MAX_RSS_KB`), and never more than `IDE_HEALTH_MAX_RESTARTS` per hour. Events go to `logs/health-events.jsonl`.
## Systemd units

Templates are in `systemd/*.in` (`@IDE_HOME@`, `@LIMIT_*@` placeholders) and are rendered by `installer/render_units.py`. All IDE units use `ProtectSystem=strict`, `PrivateTmp=yes` and `SuccessExitStatus=75`.

| Timer | Schedule (UTC) | Randomized delay | Class |
|-------|----------------|------------------|-------|
| `ide-health` | every 5 min (`*:0/5`) | none | own lock |
| `ide-master-update` | 05, 11, 17, 23 at :15 | 20 min | heavy |
| `ide-qlog-intel` | daily 03:40 | 15 min | light |
| `ide-source-watch` | Sun 03:30 | 30 min | light (`--light`) |
| `ide-discover` | Mon 02:20 | 60 min | heavy |
| `ide-quality` | 1st of month 04:10 | 45 min | heavy |
| `ide-retention` | daily 06:50 | 30 min | heavy |
| `ide-backup` | Sun 01:30 | 30 min | heavy |
| `ide-report` | daily 07:10 | 20 min | light |
| `ide-relay-health` | every 30 min | 120 s | light; no-op unless `IDE_NEXTDNS_ID` is set |

All timers set `Persistent=true`, so a missed run executes after boot. Serialisation through the lock prevents a reboot from starting several heavy tasks at once.

## Master lifecycle

The Master is the single generated filter file served by AGH. IDE keeps three named revisions:

| Name | Meaning |
|------|---------|
| `filters/pending` | symlink to the candidate Master waiting for health confirmation |
| `filters/serving` | Last Known Good (LKG): the Master that passed confirmation |
| `filters/previous`, `filters/current` | previous and current published revisions, kept for rollback |
| `filters/rejected` | candidates that failed confirmation |

`$AGH_DIR/userfilters/validated.txt` is the file AGH loads (`filters[0].url` in `AdGuardHome.yaml`, id 1900000001).

`confirm-master.sh` runs when `filters/pending` is a symlink. It checks:

1. `cmp` of `validated.txt` against `filters/pending/master.txt`.
2. The AGH cache file `1900000001.txt` matches.
3. `acceptance.py refresh` succeeds.
4. `health`: `pagead2.googlesyndication.com` answers `0.0.0.0`, and `MemAvailable` is at least 184320 kB.

On success it rotates `serving`, `previous` and `current`. On failure it restores `serving/master.txt` to `validated.txt`, moves `pending` to `filters/rejected`, and restarts AGH only if the cache file differs.

`healthcheck.sh` counts consecutive failures; after 3 it runs `systemctl restart AdGuardHome`.

`ide rollback` republishes `filters/previous` through the same native-refresh path (root only).

## Installation layout

| Path | Content |
|------|---------|
| `/opt/intelligent-dns-engine` (`IDE_HOME`) | `scripts/` (copied from `engine/`), `config/`, `filters/`, `reports/`, `logs/`, `update.lock` |
| `/opt/AdGuardHome` (`AGH_DIR`) | AGH binary, `AdGuardHome.yaml`, `userfilters/`, `data/` |
| `/etc/ide/ide.conf` | host values and profile limits |
| `/root/.ide-admin-credentials` | generated admin credentials, mode 0600 |
| `/var/backups/ide` (`IDE_BACKUP_DIR`) | backup snapshots, directory mode 0700 |
| `/usr/local/bin/ide` | CLI symlink |

Install paths are given by `--prefix` and `--agh-dir` (see [CONFIGURATION.md](CONFIGURATION.md)).

## CLI

`engine/ide` subcommands: `status`, `doctor`, `health`, `report`, `update`, `discover`, `quality`, `qlog`, `benchmark`, `backup [--secrets]`, `restore` (passthrough to `restore.sh`, including `restore DIR --apply --yes` and `restore --rollback`), `verify-backup`, `rollback` (Master rollback), `drift [--accept]`, `retention [--apply]`, `config show|get`, `logs`, `bootstrap`, `version`.

Commands that change state (`update`, `discover`, `quality`, `backup`) run through `ide-run.sh --heavy --lock-wait 600` and require root.

## Related documents

- [SOURCE_MANAGEMENT.md](SOURCE_MANAGEMENT.md): how sources enter and leave `config/sources.json`.
- [DEDUPLICATION.md](DEDUPLICATION.md): what each dedup and gate step removes or rejects.
- [CONFIGURATION.md](CONFIGURATION.md): every key.
- [LIMITATIONS.md](LIMITATIONS.md) and [TESTING_GUIDE.md](TESTING_GUIDE.md): what is and is not verified.

---

## Tiếng Việt

# Kiến trúc

Intelligent-DNS-Engine (IDE) chạy một instance AdGuard Home (AGH) tự quản lý và cung cấp cho nó một danh sách chặn duy nhất, gọi là **Master**. IDE xây dựng, kiểm tra và xuất bản Master theo lịch. AGH phục vụ DNS; IDE không nằm trên đường xử lý DNS.

Phiên bản: `1.0.0-rc.2` (`VERSION`). AGH được ghim ở `v1.0.2` (`installer/versions.env`). Cấu hình AGH được render theo schema 35.

## Thành phần

| Thành phần | Vị trí | Vai trò |
|-----------|--------|---------|
| Trình cài đặt | `installer/install.sh`, `preflight.sh`, `render_config.py`, `render_units.py` | Kiểm tra trước, tải và xác minh AGH, render `AdGuardHome.yaml` và unit systemd, ghi `/etc/ide/ide.conf` |
| Script vòng đời | `installer/upgrade.sh`, `migrate.sh`, `uninstall.sh` | Nâng cấp, nhận quản lý cài đặt có sẵn, gỡ bỏ |
| Cấu hình | `/etc/ide/ide.conf` | Giá trị theo máy và giới hạn profile. Đọc qua `engine/ide-env.sh` (bash) và `engine/idecfg.py` (python) |
| Lớp bọc bộ lập lịch | `engine/ide-run.sh` | Governor tài nguyên, sau đó khóa độc quyền tùy chọn, rồi mới chạy tác vụ |
| Governor | `engine/governor.py` | Quyết định chạy hoặc hoãn dựa trên tài nguyên máy |
| Pipeline cập nhật | `engine/update-blocklists.sh` và các script nó gọi | Tải, khử trùng lặp, kiểm tra, xuất bản Master |
| Kiểm tra sức khỏe và thăng cấp | `engine/health-tick.sh`, `healthcheck.sh`, `confirm-master.sh` | Xác minh Master đã xuất bản, rồi thăng cấp hoặc quay lui |
| Khám phá và chất lượng | `engine/discover-sources.py`, `source-quality.py`, `source-watch.py` | Tìm và chấm điểm nguồn ứng viên |
| Thông tin từ query log | `engine/qlog_intel.py`, điểm vào `qlog-intel.py` | Báo cáo chỉ đọc về ứng viên từ query log của AGH |
| Sao lưu và khôi phục | `engine/ide-backup.sh`, `verify-backup.sh`, `restore.sh` | Chụp snapshot, xác minh, khôi phục |
| Bảo trì | `engine/retention.py`, `drift.py`, `report.py` | Lưu giữ đĩa, báo cáo drift, báo cáo hằng ngày |
| CLI vận hành | `engine/ide` (symlink `/usr/local/bin/ide`) | Điểm vào duy nhất cho các lệnh bên dưới |
| Tải an toàn | `engine/safefetch.py` | Tải HTTPS có giới hạn SSRF, dùng bởi khám phá nguồn |

## Luồng dữ liệu

Sơ đồ Mermaid ở phần tiếng Anh mô tả đầy đủ luồng. Tóm tắt:

1. Timer systemd gọi `ide-run.sh --heavy`.
2. Governor kiểm tra tài nguyên. Nếu thiếu tài nguyên, tác vụ bị hoãn với mã thoát 75.
3. `flock` trên `update.lock` được lấy. Nếu bận, tác vụ bị hoãn.
4. `update-blocklists.sh` tải nguồn có điều kiện (ETag/Last-Modified, tuổi tối thiểu theo nguồn, giới hạn kích thước, chỉ HTTPS).
5. `deduplicate.py` khử trùng lặp chính xác; `semdedup.py` chỉ thực hiện các rút gọn có thể chứng minh.
6. `publish-gate.py` kiểm tra khối lượng, cú pháp và nguy cơ hậu tố dùng chung.
7. `semantic-gate.py` chạy kiểm thử vi phân qua engine AGH thật.
8. `gate.py` kiểm tra false positive trên tập hợp lệ, độ phủ, và tài nguyên trong các instance AGH cách ly (network namespace).
9. Nếu mọi cổng đều đạt, `SHA256SUMS` được tạo, `validated.txt` được ghi và `filters/pending` được trỏ tới. AGH tải lại filter bằng cơ chế gốc, không khởi động lại.
10. Timer health chạy `confirm-master.sh`. Nếu đạt, Master được thăng cấp (`serving`, `previous`, `current`). Nếu không, Master trước đó được khôi phục và ứng viên được chuyển vào `filters/rejected`.

## Chính sách lịch và khóa

- Mọi tác vụ nền đi qua `engine/ide-run.sh`.
- Tác vụ nặng (update, discover, quality, retention, backup) dùng chung một khóa độc quyền `$IDE_HOME/update.lock`.
- Tác vụ nhẹ (`--light`) chỉ qua governor, không khóa.
- Health dùng `health.lock` riêng và không bao giờ bị build chặn. Nếu khóa đang bận, health thoát với mã 0 và bỏ qua lần chạy đó.
- Mã thoát 75 nghĩa là bị hoãn. Các unit khai báo `SuccessExitStatus=75`, nên hoãn không tính là lỗi.
- Khóa `flock` được kernel giải phóng khi tiến trình giữ khóa kết thúc, nên khóa cũ không thể tồn tại sau khi crash.
- Ngưỡng governor lấy từ profile: `MemAvailable`, PSI bộ nhớ, tải trên mỗi CPU, steal CPU, tốc độ swap-in, và dung lượng đĩa trống. RSS của AGH chỉ được đọc để báo cáo, không phải là giới hạn.
- `update-blocklists.sh` có hai kiểm tra bộ nhớ cố định trong script (335872 kB và 320000 kB) và kiểm tra đĩa 1024 MB. Các giá trị này không đọc từ `ide.conf`.

## Vòng đời Master

- `filters/pending`: symlink tới Master ứng viên, chờ xác nhận sức khỏe.
- `filters/serving`: Last Known Good (LKG), Master đã qua xác nhận.
- `filters/previous`, `filters/current`: các bản đã xuất bản gần nhất, dùng để quay lui.
- `filters/rejected`: ứng viên không qua xác nhận.
- `$AGH_DIR/userfilters/validated.txt`: file mà AGH tải (id filter 1900000001).

`ide rollback` xuất bản lại `filters/previous` qua cùng đường làm mới gốc (chỉ root).

## Giao dịch, trạng thái tác vụ và lớp sức khỏe

- **Giao dịch.** `installer/migrate.sh`, `installer/upgrade.sh` và `engine/restore.sh` dùng `engine/lib-tx.sh`. Mỗi thay đổi được ghi vào nhật ký, và lỗi hoặc tín hiệu sẽ hoàn lại mọi đường dẫn đã ghi. Hard kill để lại `current` trong thư mục nhật ký (`$IDE_HOME/.migrate/`, `.upgrade/`, `.restore/`); lệnh `--rollback` tương ứng sẽ xóa nó.
- **Trạng thái tác vụ.** `engine/ide-run.sh` ghi `logs/task.<name>.status` (`<epoch> <rc> ok|deferred|failed`) và đếm số lần hoãn liên tiếp trong `logs/task.<name>.defer`.
- **Lớp sức khỏe.** `engine/healthclass.sh` in ra một trong các lớp `ok`, `process`, `dns-core`, `upstream`, `external-network`, `transport`, `tls`, `filter`, `memory`. `engine/health-tick.sh` chỉ restart AdGuard Home với `process`, `dns-core` hoặc `memory` (RSS vượt `IDE_AGH_MAX_RSS_KB`), và không quá `IDE_HEALTH_MAX_RESTARTS` lần mỗi giờ. Sự kiện được ghi vào `logs/health-events.jsonl`.

## Đường dẫn cài đặt

| Đường dẫn | Nội dung |
|-----------|----------|
| `/opt/intelligent-dns-engine` (`IDE_HOME`) | `scripts/`, `config/`, `filters/`, `reports/`, `logs/`, `update.lock` |
| `/opt/AdGuardHome` (`AGH_DIR`) | Binary AGH, `AdGuardHome.yaml`, `userfilters/`, `data/` |
| `/etc/ide/ide.conf` | Giá trị theo máy và giới hạn profile |
| `/root/.ide-admin-credentials` | Thông tin đăng nhập quản trị được sinh tự động, quyền 0600 |
| `/var/backups/ide` (`IDE_BACKUP_DIR`) | Bản sao lưu, quyền thư mục 0700 |

## Tài liệu liên quan

- [SOURCE_MANAGEMENT.md](SOURCE_MANAGEMENT.md): cách nguồn vào và rời `config/sources.json`.
- [DEDUPLICATION.md](DEDUPLICATION.md): mỗi bước khử trùng lặp và kiểm tra loại bỏ hoặc từ chối gì.
- [CONFIGURATION.md](CONFIGURATION.md): mọi khóa cấu hình.
- [LIMITATIONS.md](LIMITATIONS.md) và [TESTING_GUIDE.md](TESTING_GUIDE.md): những gì đã và chưa được xác minh.
