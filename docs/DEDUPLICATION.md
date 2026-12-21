# Deduplication and gates

This document describes the steps that reduce, check or reject rules before a Master is published. Each step is conservative: when in doubt, it keeps the rule.

## Order

1. `deduplicate.py`: exact deduplication across sources, with URL validation and a quarantine report.
2. `semdedup.py`: removes only rules that a covering rule proves redundant.
3. `publish-gate.py`: volume, syntax and shared-suffix guard.
4. `semantic-gate.py`: differential test through the real AdGuard Home engine.
5. `gate.py`: valid-corpus false-positive check, coverage, resource guard.

If a step fails, the build is not published. The previous Master stays in service.

## 1. Exact deduplication (`engine/deduplicate.py`)

- Runs with `umask 077`.
- Reads `config/sources.json` (or `SRC_CFG`).
- Builds three profiles of source ids:

| Profile | Source ids |
|---------|-----------|
| A | `673`, `674`, `675` |
| B | `646`, `670`, `647`, `673`, `674`, `675` |
| C | all enabled sources |

`bootstrap.sh` and the updater use profile C (`C/master-ads.txt`, `C/master-security.txt`, `C/master-vietnam.txt`).

- Removes exact duplicate rules across sources.
- Writes `QUARANTINE_RULES.csv` with the columns `source`, `line`, `SHA256`, `reason`. The updater copies this file to `reports/last-rejected.csv` when it is not empty and the run returns exit code 3 or fails.

### URL validation and download

- Each source URL is passed to `safefetch.validate_url()` before use.
- The download itself runs `curl` with `--proto =https`, `--max-time 35`, `--connect-timeout 6`, `--retry 2` and `--max-filesize`.

This means the download path in `deduplicate.py` is not the pinned fetch in `safefetch.fetch`. See [SECURITY.md](../SECURITY.md) for the consequence.

## 2. Semantic deduplication (`engine/semdedup.py`)

`semdedup.py` removes a rule only in these cases:

| Case | Example | Action |
|------|---------|--------|
| Exact duplicate after canonicalisation (case, trailing dot, IDN to punycode) | `Example.COM.` and `example.com` | Keep one |
| Plain child of a plain parent | `a.example.com` when `example.com` is also a plain rule | Remove child |
| Hosts-format `0.0.0.0 host` covered by an adblock rule | `0.0.0.0 ads.example.com` with `||example.com^` | Remove the hosts line |
| Wildcard whose tail is covered | `*.example.com` covered by `||example.com^` | Remove wildcard |

It never touches:

- exceptions (`@@`);
- rules with modifiers (`$...`);
- regular expressions (only exact duplicates are removed);
- targets of `$badfilter`;
- a bare TLD as a parent.

Every removal is logged with the covering rule in `SEMANTIC_REMOVED.csv`. Tests: `tests/test_semdedup.py` (8 tests).

## 3. Publish gate (`engine/publish-gate.py`)

Checks the candidate against fixed guards:

- volume (rule count) against expected bounds;
- syntax of each rule;
- shared-suffix guard: a rule that would block a widely shared suffix is rejected.

The exact thresholds are in the script. A failure stops the publish.

## 4. Semantic gate (`engine/semantic-gate.py`)

Runs a differential test: the candidate and the previous Master are loaded into the real AdGuard Home engine and the same queries are compared. The result is written as part of the report. It runs in bootstrap when `semantic/master.pre.txt` exists.

## 5. Daily gate (`engine/gate.py`)

Checks:

- **equivalence**: valid-corpus false positives (domains that must not be blocked);
- **coverage**: expected blocked domains are blocked;
- **resources**: AdGuard Home resource use in isolated instances, with a network namespace.

On failure it raises `RuntimeError` for one of `equivalence`, `private-review`, `coverage` or `resources`. On success it writes `report/gate.json` and `report/PASS` (SHA256 of `master.txt`).

Initial build (bootstrap) runs `gate.py initial`.

## Corpora in the repository

`config/p2/blind.tsv` and `config/p2/marginal.tsv` are labelled domain samples derived from third-party lists. `tools/validate_config.py` checks they have 600 rows each. Their upstream terms still apply (see [LIMITATIONS.md](LIMITATIONS.md)).

## Checking a result

```bash
cd /opt/intelligent-dns-engine
ls filters/
cat report/gate.json 2>/dev/null | jq .
tail -n 20 SEMANTIC_REMOVED.csv 2>/dev/null
cat reports/last-rejected.csv 2>/dev/null | head
```

Paths may differ: the staging and report files live under the staging directory of the run. Use `sudo ide report` for the daily summary.

---

## Tiếng Việt

# Khử trùng lặp và các cổng kiểm tra

Tài liệu này mô tả các bước giảm, kiểm tra hoặc từ chối quy tắc trước khi xuất bản Master. Mỗi bước thận trọng: nếu không chắc, giữ lại quy tắc.

## Thứ tự

1. `deduplicate.py`: khử trùng lặp chính xác giữa các nguồn, kiểm tra URL, báo cáo cách ly.
2. `semdedup.py`: chỉ xóa quy tắc đã được quy tắc khác bao phủ một cách chứng minh được.
3. `publish-gate.py`: kiểm tra khối lượng, cú pháp và hậu tố dùng chung.
4. `semantic-gate.py`: kiểm thử vi phân qua engine AdGuard Home thật.
5. `gate.py`: kiểm tra dương tính giả trên tập hợp lệ, độ phủ, và tài nguyên.

Nếu bước nào thất bại, bản build không được xuất bản; Master trước đó vẫn phục vụ.

## 1. Khử trùng lặp chính xác

- Chạy với `umask 077`.
- Đọc `config/sources.json`.
- Có ba profile nguồn: A (`673`, `674`, `675`), B (`646`, `670`, `647`, `673`, `674`, `675`), C (mọi nguồn bật). Cập nhật và bootstrap dùng C.
- Ghi `QUARANTINE_RULES.csv` (các cột: nguồn, dòng, SHA256, lý do). Khi không rỗng và lần chạy trả về mã 3 hoặc lỗi, bản này được chép thành `reports/last-rejected.csv`.

Mỗi URL được kiểm tra bằng `safefetch.validate_url()` trước khi dùng. Việc tải thực tế chạy `curl` với HTTPS, giới hạn thời gian và `--max-filesize`. Đường tải này không phải là `safefetch.fetch` có ghim IP; xem [SECURITY.md](../SECURITY.md).

## 2. Khử trùng lặp ngữ nghĩa (`semdedup.py`)

Chỉ xóa trong các trường hợp sau:

- Trùng lặp chính xác sau chuẩn hóa (chữ hoa/thường, dấu chấm cuối, IDN sang punycode).
- Con đơn giản của cha đơn giản.
- Dòng kiểu hosts `0.0.0.0 host` đã được quy tắc adblock bao phủ.
- Ký tự đại diện (wildcard) có phần đuôi đã được bao phủ.

Không bao giờ chạm vào: `@@` (ngoại lệ), quy tắc có `$` (tùy chọn), biểu thức chính quy (chỉ xóa trùng lặp chính xác), mục tiêu `$badfilter`, và TLD trần làm cha. Mỗi lần xóa được ghi vào `SEMANTIC_REMOVED.csv` cùng quy tắc bao phủ. Test: `tests/test_semdedup.py` (8 test).

## 3. Cổng xuất bản (`publish-gate.py`)

Kiểm tra khối lượng quy tắc, cú pháp từng quy tắc và hậu tố dùng chung. Ngưỡng nằm trong script.

## 4. Cổng ngữ nghĩa (`semantic-gate.py`)

Chạy kiểm thử vi phân: Master ứng viên và Master trước đó được nạp vào engine AdGuard Home thật, cùng một tập truy vấn được so sánh. Bootstrap chạy bước này khi có `semantic/master.pre.txt`.

## 5. Cổng hằng ngày (`gate.py`)

- **equivalence**: dương tính giả trên tập hợp lệ (tên miền không được chặn).
- **coverage**: tên miền kỳ vọng phải bị chặn.
- **resources**: mức dùng tài nguyên của AdGuard Home trong các instance cách ly, dùng network namespace.

Khi thất bại, script ném `RuntimeError` với một trong bốn nhãn trên. Khi đạt, ghi `report/gate.json` và `report/PASS`. Bootstrap chạy `gate.py initial`.

## Kiểm tra kết quả

Dùng `sudo ide report` để xem tóm tắt hằng ngày. Đường dẫn báo cáo nằm trong thư mục staging của lần chạy.
