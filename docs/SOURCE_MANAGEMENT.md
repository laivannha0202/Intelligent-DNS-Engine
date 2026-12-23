# Source management

A **source** is one blocklist URL in `config/sources.json`, with an id, a conversion mode and a policy entry in `config/policy.json`. Sources are the only input of the update pipeline.

This document states the lifecycle as the code implements it. Where a state named in the project plan has no code path, it is marked **not implemented**.

## Source record

`config/sources.json` entry (excerpt, `ep` is EasyPrivacy):

```json
"ep": {"enabled": true, "name": "EasyPrivacy (plain ||host^ only)", "url": "https://easylist.to/easylist/easyprivacy.txt", "convert": "plain"}
```

- `convert`: `plain` keeps only plain `||host^` rules; `exceptions` is for allow-list-style sources (`ubou`, `ubq`, both disabled).
- `enabled`: `false` means the source is neither downloaded nor applied, including the exceptions-only lists `ubou` and `ubq`. A missing flag means enabled.
- `config/fetch-state.json` separates accepted `sha`, `etag`, `lm`, `last_ok`, `last_update` from `rejected_sha`, `last_rejected`, `last_error`, `fail_count` and `backoff_until`. A failed input reuses verified serving bytes only. `CONTENT_REJECTED` and `NEEDS_REVIEW` identify content requiring investigation. Compare the rejected hash with the official upstream commit. Never relax the turnover threshold or accept new exceptions automatically.
- After a failure, `backoff_until` is 1 hour × 2^n, capped at 24 hours. A source in backoff with a serving copy is not fetched before that time. A new source that fails aborts the run. The state is saved even when nothing changed.
- The source-state version is 2, so the first update after upgrading rebuilds the Master once through the normal gates.
- Numeric ids (for example `646`, `673`) are HostlistsRegistry or HaGeZi entries. String ids (`ep`, `ag2`) are direct upstream lists.
- `config/policy.json` holds the `hours` (minimum age before a source is re-fetched) and `group` (for example `ads-tracking`, `threat`, `native-device`, `bypass`, `vietnam`, `exceptions`) for each id.

Every source URL must be `https://`. `tools/validate_config.py` enforces this, and checks that ids are unique and that `sources.json` and `policy.json` agree.

### Optional unattended recovery

Set `IDE_AUTO_RECOVERY=1` in `/etc/ide/ide.conf` to enable these rules on scheduled updates. Leave it unset for the strict policy above. No new timer is needed.

- Check ad feeds together when one is due. Retry rejected content at the next six-hour run. Network failures retain exponential backoff.
- Isolate up to 32 new conflicting blocks per direct feed (at most one per 1,000 existing rules, minimum one). Direct exceptions and complex changes still fail closed. For plain conversion only, allow up to ten changed exclusion hosts per revision; retain removed protections (up to 100). No allow rules are generated.
- For a large HaGeZi rotation, require matching CDN and official GitHub bytes, at least 40% of old rules retained, size within 15% by rule count and at most 100,000 changed rules or 110% of the original count, whichever is smaller. Defer unrelated changes. Never skip the final publication or DNS gates.
- A failed check keeps the last verified data. Persistent upstream problems can still leave a feed stale. After native acceptance, only the Master digest can advance, and only if all other tracked files still match.

## Lifecycle as implemented

```text
                 discover-sources.py                    discover-sources.py --promote
 (web/registry) --> discovered --> [evaluate] --> rejected | watch | qualified --> promotable --> active + managed (config/sources.json)
 managed --> rejected input --> verified last good copy or stop the entire build

 managed (config/sources.json) --> retired by source-quality.py --apply   (only zero-coverage-loss sources)
 managed (config/sources.json) --> quarantined (manual: ide source quarantine) --> restored (ide source restore) or record removed (ide source remove)
```

### States

| State | Where it lives | Set by | Status |
|-------|----------------|--------|--------|
| `discovered` | `config/sources-registry.json`, field `status` | `discover-sources.py` when a new URL is found | Implemented |
| `evaluated` | field `evaluated` (timestamp) and `eval` (result) | `discover-sources.py` after evaluation | Implemented as a timestamp, not a status value |
| `rejected` | registry `status`, field `verdict_reasons` | `discover-sources.py` (out of scope, error, or failed checks) | Implemented |
| `watch` | registry `status` | `discover-sources.py` (not yet qualified, or licence not verified as open) | Implemented |
| `qualified` | registry `status`, `qualified_runs` counter | `discover-sources.py` verdict | Implemented |
| `promotable` | registry `status` | `discover-sources.py`, when `qualified` in at least 2 consecutive runs | Implemented |
| `active` | registry `status` | `discover-sources.py --promote` after adding to `config/sources.json` | Implemented |
| `managed` | registry `status` | `discover-sources.py` for URLs already in `config/sources.json` | Implemented |
| `quarantined` | registry `status`, field `quarantined` | `quarantine-discovered.py` | Implemented |

### Transitions

| Transition | Implemented by | Trigger | Notes |
|-----------|----------------|---------|-------|
| new URL to `discovered` | `discover-sources.py` | `ide discover`, timer `ide-discover` (Mon 02:20 UTC) | Fetches through `safefetch.fetch` (pinned, see [SECURITY.md](../SECURITY.md)) |
| `discovered` to `rejected`, `watch` or `qualified` | `discover-sources.py` | evaluation pass | Evaluation runs when status is `discovered`, or when the last evaluation is at least 6 days old |
| `watch` to `qualified` | `discover-sources.py` | later runs | Verdicts are recomputed each run |
| `qualified` to `promotable` | `discover-sources.py` | 2 consecutive qualified runs | Counter resets to 0 on any non-qualified verdict |
| `qualified` to `watch` | `discover-sources.py` | licence not verified as open and source not curated | Reason `license-not-verified-open:<licence>` |
| `promotable` to `active` | `discover-sources.py --promote` | Weekly `ide-discover` timer (Mon 02:20 UTC) runs `--promote`; also manual `sudo ide discover --promote` | Adds at most `MAX_PROMOTE` (1) source per run; backs up `config/sources.json` and `policy.json` to `config/backup-promote/` |
| `active` to next run | `update-blocklists.sh` | normal weekly/4x daily update | The normal updater applies every gate; promotion does not bypass gates |
| Failure after promotion | Update | No trusted copy | Stop without modifying the registry or serving Master. Quarantine only an explicitly reviewed ID. |
| `managed` to removed | `source-quality.py --apply` | Monthly `ide-quality` timer (1st of month, 04:10 UTC) runs `--apply` automatically; manual `ide quality` is report only | Retires only sources where effective-exclusive coverage is 0 and score is below 50 (`retire-proven-no-coverage-loss`); backs up to `config/backup-quality/` first |
| `managed` to manual `quarantined` record | `ide source quarantine ID --reason TEXT` | Operator | Separate from the automatic registry status `quarantined`. See "Quarantine, review, restore and remove a source" below |
| manual `quarantined` record to `managed` | `ide source restore ID [--force]` | Operator | Needs a passing `ide source review` within 7 days, unless `--force` |

### Not implemented

These states or transitions are named in the project plan but have **no code path**:

| Name | Status | What exists instead |
|------|--------|---------------------|
| Evaluated (as a status) | Not a status | Timestamp and `eval` record |
| Staging (as a source state) | Not implemented | Staging is a file-level step in the update pipeline (`stage.py`, staging directory, `IDE_KEEP_STAGING_DAYS`). It does not change a source's status |
| Approved | Not implemented | `promotable` and `--promote` are the nearest step. There is no separate approval record |
| Production (as a state name) | Not implemented | `managed` (in `config/sources.json`) and `active` (after promotion) |
| Review (state) | Not a state | `ide source review ID` runs the gates on a fresh fetch and records `reviewed_utc`. `source-quality.py` also prints a `REVIEW-integrity` label in its report. No registry status changes |
| Restore (source) | Implemented | `ide source restore ID`, for manually quarantined sources only |
| Remove | Implemented | `ide source remove ID` deletes the quarantine record. It does not touch `sources.json` |

The Vietnam overlay source (`647`) is added at install time with `--vietnam`. It is not a discovered source.

## Operator tasks

### List sources and their policy

```bash
jq -r 'to_entries[] | [.key, (.value.enabled|tostring), .value.name] | @tsv' /opt/intelligent-dns-engine/config/sources.json
```

### Run discovery now (read-only report, no promotion)

```bash
sudo ide discover
ls /opt/intelligent-dns-engine/reports/discovery-*.md
```

The report lists each candidate with its status, origin, repository, trust, domain count and reasons.

### Promote at most one qualified source

```bash
sudo ide discover --promote
```

The updater gates the new source on the next run. Failures do not remove promotions. The `ide-discover` timer runs this promotion every week; a manual run only promotes earlier.

### Run quality review now

```bash
sudo ide quality                  # report only
sudo python3 /opt/intelligent-dns-engine/scripts/source-quality.py --apply   # retire proven-redundant sources
```

The `ide-quality` timer runs `--apply` on the 1st of each month (04:10 UTC) without a manual review. Run `--apply` by hand only after reading the report.

### Quarantine, review, restore and remove a source

```bash
sudo ide source list                          # read-only, no root needed
sudo ide source quarantine ID --reason "text"
sudo ide source review ID [--accept-license NAME]
sudo ide source restore ID [--force]
sudo ide source remove ID
```

- `quarantine` removes the source from production and writes `config/quarantine/<id>.json` (mode 0600). It refuses unknown ids and the last remaining source. It backs up `sources.json` and `policy.json` to `config/backup-lifecycle/` and rewrites the manifest.
- `review` fetches the source once (through `safefetch`, 60 s timeout, size limit) and runs the gates: size (2 KiB to 32 MiB), syntax (at least 90% valid rules, not HTML), scope (cosmetic or script rules under 2%), budget (at most `IDE_MAX_SOURCE_RULES`, default 600000) and licence (an open licence, or `--accept-license NAME`). A passing review sets `reviewed_utc` in the record.
- `restore` returns the source to production. It refuses if the id is already in production. Without `--force` it needs a passing review within 7 days. The record is renamed to `<id>.json.restored`.
- `remove` deletes the quarantine record only.
- Commands exit 75 when `update.lock` is busy. Changes are appended to `logs/source-lifecycle.jsonl`.

### Disable a source without removing it

Set `"enabled": false` in `config/sources.json` for that id, then update the manifest:

```bash
cd /opt/intelligent-dns-engine
jq '."ep".enabled = false' config/sources.json > /tmp/sources.new && mv /tmp/sources.new config/sources.json
sha256sum config/sources.json > config/p2/source-manifest.sha
```

The manifest `config/p2/source-manifest.sha` must match `sources.json` for the updater to run (`sha256sum --quiet -c`). Rewrite it after the edit, as shown above. `drift.py --accept` does not update the manifest; it only records the current drift baseline.

## Evaluating candidate sources

`tools/evaluate_sources.py` assesses candidate blocklists before anyone adds them. It runs on a development machine, never on the DNS host. For each candidate URL it fetches the list through `safefetch`, then compares the parsed domains with a local Master file. It reports:

- domains parsed and skipped;
- domains already covered by the Master (exact or parent rule);
- NEW domains, the marginal contribution;
- growth of the rule count, the RAM budget;
- collisions with protected corpora: the valid corpus, operator exclusions, and top-ranked sites (`--top-rank`, default 5000);
- with `--qcounts`, how many real household queries the new domains would have blocked. The file holds domain counts only, no client data.

The decision rule the script follows: add a source only with marginal value, zero protected collisions, an acceptable licence and an acceptable rule growth.

Usage:

```bash
python3 tools/evaluate_sources.py --master master.txt --config-dir config [--top config/top20k.txt] [--qcounts counts.json] NAME=URL [NAME=URL ...]
```

The result of the last evaluation round: none of the 11 candidate lists were added. See [docs/reports/FINAL_ADBLOCK_REPORT.md](reports/FINAL_ADBLOCK_REPORT.md).

## Licence rule

`discover-sources.py` only promotes a candidate to `qualified` with an open licence (`OPEN_LIC`) or when the source is curated. A candidate with an unknown or closed licence stays in `watch`. The licence of each **configured** source is listed in [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md); where the licence was not verified, it says so.

---

## Tiếng Việt

# Quản lý nguồn

**Nguồn** là một URL danh sách chặn trong `config/sources.json`, có id, chế độ chuyển đổi và mục tương ứng trong `config/policy.json`. Nguồn là đầu vào duy nhất của pipeline cập nhật.

Tài liệu này mô tả vòng đời theo đúng những gì mã thực hiện. Trạng thái nào được nêu trong kế hoạch dự án nhưng không có đường đi trong mã sẽ được đánh dấu **chưa triển khai**.

## Bản ghi nguồn

- `convert`: `plain` chỉ giữ quy tắc `||host^` đơn giản; `exceptions` dành cho nguồn kiểu danh sách cho phép (`ubou`, `ubq`, cả hai đang tắt).
- `enabled`: `false` nghĩa là nguồn không được tải và không được áp dụng, kể cả các danh sách chỉ có ngoại lệ `ubou` và `ubq`. Thiếu cờ nghĩa là bật.
- `config/fetch-state.json` tách `sha`, `etag`, `lm`, `last_ok`, `last_update` của bản tốt khỏi `rejected_sha`, `last_rejected`, `last_error`, `fail_count`, `backoff_until`. Khi có `CONTENT_REJECTED` và `NEEDS_REVIEW`, đối chiếu SHA với commit upstream. Không tự nới ngưỡng turnover hoặc tự duyệt ngoại lệ.
- Sau lỗi, `backoff_until` là 1 giờ × 2^n, tối đa 24 giờ. Nguồn đang backoff và còn bản phục vụ sẽ không được tải trước thời điểm đó. Nguồn mới mà lỗi sẽ làm dừng lần chạy. Trạng thái luôn được lưu, kể cả khi không có gì thay đổi.
- Phiên bản trạng thái nguồn là 2, nên lần cập nhật đầu tiên sau khi nâng cấp sẽ dựng lại Master một lần qua các cổng thông thường.
- Bật `IDE_AUTO_RECOVERY=1` trong `/etc/ide/ide.conf` để kiểm tra cùng lúc các nguồn quảng cáo liên quan và thử lại nội dung bị từ chối ở kỳ kế tiếp. Hệ thống tách quy tắc chặn mới có xung đột, giữ ngoại lệ bảo vệ cũ khi chuyển đổi và không thêm quy tắc cho phép vào Master. Thay đổi lớn của HaGeZi phải khớp bản GitHub chính thức và qua kiểm tra riêng. Nguồn không đạt vẫn dùng bản tốt gần nhất. Tắt bằng cách xóa tùy chọn này.

- id số (ví dụ `646`, `673`) là mục từ HostlistsRegistry hoặc HaGeZi; id chuỗi (`ep`, `ag2`) là danh sách upstream trực tiếp.
- `config/policy.json` có `hours` (tuổi tối thiểu trước khi tải lại) và `group` cho mỗi id.

Mọi URL phải là `https://`. `tools/validate_config.py` kiểm tra điều này, kiểm tra id duy nhất, và kiểm tra `sources.json` khớp với `policy.json`.

## Vòng đời theo mã

Các trạng thái registry: `discovered`, `rejected`, `watch`, `qualified`, `promotable`, `active`, `managed`, `quarantined`.

- **Discovered**: `discover-sources.py` ghi URL mới với trạng thái `discovered`. Tải qua `safefetch.fetch` (ghim IP, xem [SECURITY.md](../SECURITY.md)).
- **Evaluated**: không phải trạng thái; là dấu thời gian `evaluated` và bản ghi `eval`. Đánh giá chạy khi trạng thái là `discovered`, hoặc khi lần đánh giá trước đã cách 6 ngày.
- **Rejected / Watch / Qualified**: kết quả đánh giá. `watch` cũng dùng khi giấy phép không được xác minh là mở.
- **Promotable**: `qualified` trong ít nhất 2 lần chạy liên tiếp.
- **Active**: sau `discover-sources.py --promote`, nguồn được thêm vào `config/sources.json`. Tối đa một nguồn mỗi lần chạy; timer `ide-discover` hằng tuần chạy việc này. Bản sao lưu được ghi vào `config/backup-promote/`.
- **Managed**: URL đã có trong `config/sources.json`.
- **Quarantined**: không tự xóa nguồn sau khi cập nhật lỗi. Chỉ cách ly ID cụ thể đã rà soát. Nếu không có bản tốt đã xác minh thì dừng build và giữ Master cũ.
- **Retire**: `source-quality.py --apply` chỉ gỡ nguồn có độ phủ độc quyền hiệu dụng bằng 0 và điểm dưới 50. Timer `ide-quality` hằng tháng chạy `--apply` tự động.

### Chưa triển khai

- Trạng thái Evaluated như một giá trị trạng thái.
- Staging như trạng thái nguồn. Staging trong mã là bước theo file của pipeline cập nhật.
- Approved: không có bản ghi phê duyệt riêng. `promotable` và `--promote` là bước gần nhất.
- Production như tên trạng thái: dùng `managed` và `active`.
- Review (không phải trạng thái): `ide source review ID` chạy các cổng kiểm tra và ghi `reviewed_utc`. `source-quality.py` chỉ in nhãn `REVIEW-integrity` trong báo cáo, không đổi trạng thái.
- Restore: `ide source restore ID` chỉ áp dụng cho nguồn đã được cách ly thủ công.
- Remove: `ide source remove ID` chỉ xóa bản ghi cách ly, không đụng `sources.json`. Việc gỡ nguồn có độ phủ bằng 0 vẫn do `source-quality.py --apply` thực hiện tự động.

## Tác vụ vận hành

- Xem nguồn: lệnh `jq` trên `config/sources.json` trong phần tiếng Anh.
- Chạy khám phá (chỉ báo cáo): `sudo ide discover`, sau đó xem `reports/discovery-*.md`.
- Thăng cấp tối đa một nguồn: `sudo ide discover --promote`. Timer `ide-discover` hằng tuần cũng làm việc này. Lần cập nhật kế tiếp vẫn áp dụng mọi cổng kiểm tra.
- Rà soát chất lượng: `sudo ide quality` (chỉ báo cáo). Timer `ide-quality` chạy `--apply` tự động hằng tháng; chạy `--apply` thủ công chỉ sau khi đọc báo cáo.
- Cách ly, rà soát, khôi phục, gỡ bản ghi bằng `ide source` (cần root, trừ `list`): `quarantine ID --reason TEXT` đưa nguồn ra khỏi production và ghi `config/quarantine/<id>.json`; `review ID [--accept-license NAME]` tải nguồn một lần và chạy các cổng (kích thước, cú pháp, phạm vi, ngân sách, giấy phép); `restore ID [--force]` đưa nguồn trở lại, cần review đạt trong 7 ngày trừ khi có `--force`; `remove ID` xóa bản ghi cách ly. Lệnh thoát 75 khi `update.lock` đang bận; nhật ký ở `logs/source-lifecycle.jsonl`.
- Tắt một nguồn mà không xóa: đặt `"enabled": false`, rồi ghi lại manifest: `sha256sum config/sources.json > config/p2/source-manifest.sha`. `drift.py --accept` không cập nhật manifest.

## Đánh giá nguồn ứng viên

`tools/evaluate_sources.py` đánh giá các danh sách chặn ứng viên trước khi ai đó thêm chúng vào. Công cụ chạy trên máy phát triển, không bao giờ chạy trên máy DNS. Với mỗi URL ứng viên, công cụ tải danh sách qua `safefetch`, rồi so sánh các tên miền đã phân tích với một tệp Master cục bộ. Báo cáo gồm:

- số tên miền đã phân tích và bỏ qua;
- tên miền đã được Master bao phủ (quy tắc khớp chính xác hoặc quy tắc cha);
- tên miền MỚI, tức phần đóng góp biên;
- mức tăng số quy tắc, tức ngân sách RAM;
- va chạm với các kho được bảo vệ: kho hợp lệ, danh sách loại trừ của người vận hành, và các trang xếp hạng cao (`--top-rank`, mặc định 5000);
- với `--qcounts`, số truy vấn thực của hộ gia đình mà các tên miền mới sẽ chặn. Tệp chỉ chứa số đếm theo tên miền, không có dữ liệu client.

Quy tắc quyết định công cụ áp dụng: chỉ thêm nguồn khi có giá trị biên, không va chạm với kho được bảo vệ, giấy phép chấp nhận được và mức tăng quy tắc chấp nhận được.

Cách dùng:

```bash
python3 tools/evaluate_sources.py --master master.txt --config-dir config [--top config/top20k.txt] [--qcounts counts.json] NAME=URL [NAME=URL ...]
```

Kết quả của lượt đánh giá gần nhất: không có danh sách ứng viên nào trong 11 danh sách được thêm vào. Xem [docs/reports/FINAL_ADBLOCK_REPORT.md](reports/FINAL_ADBLOCK_REPORT.md).

## Quy tắc giấy phép

Khám phá chỉ đưa ứng viên lên `qualified` khi giấy phép mở (`OPEN_LIC`) hoặc nguồn được curate. Giấy phép của từng nguồn đã cấu hình được liệt kê trong [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md); chỗ nào chưa xác minh sẽ ghi rõ.
