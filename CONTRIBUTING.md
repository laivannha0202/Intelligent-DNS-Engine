# Contributing

Thank you for helping. This project runs DNS filtering on low-RAM Linux servers, so changes must be small, verifiable and conservative.

## Ground rules

- Document only what the code does. Use real flag names, paths and file names.
- Do not add features, metrics or claims that are not implemented and tested. Say so in [docs/LIMITATIONS.md](docs/LIMITATIONS.md) if something is planned.
- Use placeholders in every example: `203.0.113.10`, `example.com`, `YOUR_HOST`, `/opt/intelligent-dns-engine`.
- Do not commit personal data, credentials, private addresses, keys or host-specific paths. The local CI secret-scan step runs `tools/privacy_scan.py` and gitleaks (when installed).
- Do not add a third-party blocklist, corpus or licence text without checking its licence and recording it in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- Do not add a `*.md` file unless the change needs one. Prefer editing an existing document.
- Keep the style plain: no marketing language and no emojis.

## Before you open a change

Run the local CI from the repository root. It is the project's check suite; GitHub Actions is not used.

```bash
tools/local-ci.sh              # Linux, WSL or Git Bash
tools/local-ci.ps1 -Wsl Ubuntu # Windows PowerShell, Linux steps in a WSL distro
```

Use `--strict` (`-Strict`) to fail on skipped steps. Results go to `ci-logs/<UTC>/`; the last line is `LOCAL CI PASS` or `LOCAL CI FAIL`. Report any step that failed or was skipped in your change description. The step list is in [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md).

Install PyYAML once with `python3 -m pip install 'PyYAML==6.0.2'`.

Do not run the installer, a timer or a live service on a production host to check a change. Use the `--destdir` staging method described in [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md). The integration test (`tools/integration-test.sh`) installs for real, so run it only in a disposable environment marked with `/etc/ide-disposable`.

## Code conventions

- Shell scripts: `set -euo pipefail` and `umask 077` for scripts that write state. Pass shellcheck at the level the local CI uses.
- Python: standard library where possible. Keep the scripts runnable on Python 3.8.
- Background work goes through `engine/ide-run.sh` (governor, then the lock for heavy tasks). Do not start heavy work directly from a unit.
- Source URLs must be `https://`. Do not bypass `safefetch` for discovery.
- When you rename or remove an existing function, script or key, update every caller and every test in the same change. Do not keep aliases or shims.

## Tests

- Add a test only when it catches a plausible user-visible bug or an edge case. Do not test wiring, source text, default values or that code does not raise.
- Tests must be deterministic, isolated and safe to run in parallel with the rest of the suite. No network access and no running AdGuard Home, unless the test is one of the installer tests that already need network.
- If a change breaks an existing test, update the test only if the new behaviour is intended. Do not weaken a test to make it pass.

## Source changes

- A new source needs: a stable URL over HTTPS, an id, a `policy.json` entry, a documented licence, and a `validate_config.py` pass.
- Discovery (`ide discover`) is the normal route for candidates. Promotion (`--promote`) adds at most one source per run and the updater still gates it.
- Read [docs/SOURCE_MANAGEMENT.md](docs/SOURCE_MANAGEMENT.md) before changing the lifecycle.

## Documentation

- The `docs/` files and `SECURITY.md` and `CONTRIBUTING.md` are bilingual. English comes first. The Vietnamese translation follows under a `## Tiếng Việt` heading in the same file. Keep both languages in step when you change one.
- `THIRD_PARTY_LICENSES.md` is English only.
- Changes to user-visible behaviour need a documentation update in the same change.

## Commits and pull requests

- Keep one logical change per commit. Write a short subject in the imperative mood.
- Describe what changed, why, and how it was checked. List any check you did not run.
- Do not include generated artefacts, backups, logs, `ci-logs/` or `/tmp` output.

## Licence of contributions

The project has no licence yet (`LICENSE.md`: all rights reserved pending the owner's decision). Do not assume your contribution is licensed for reuse. Ask the maintainer before submitting material you do not own.

## Security issues

Do not report vulnerabilities in a public issue. Follow [SECURITY.md](SECURITY.md).

---

## Tiếng Việt

# Đóng góp

Cảm ơn bạn đã giúp. Dự án chạy lọc DNS trên máy chủ Linux ít RAM, nên thay đổi phải nhỏ, kiểm chứng được và thận trọng.

## Nguyên tắc chung

- Chỉ tài liệu hóa những gì mã thực hiện. Dùng đúng tên cờ, đường dẫn và tên file thật.
- Không thêm tính năng, số liệu hay khẳng định chưa được triển khai và kiểm thử. Nếu có kế hoạch, ghi trong [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
- Dùng placeholder trong mọi ví dụ: `203.0.113.10`, `example.com`, `YOUR_HOST`, `/opt/intelligent-dns-engine`.
- Không commit dữ liệu cá nhân, thông tin đăng nhập, địa chỉ riêng, khóa hoặc đường dẫn riêng của máy. Bước quét bí mật của local CI chạy `tools/privacy_scan.py` và gitleaks (nếu đã cài).
- Không thêm danh sách chặn, corpus hay nội dung giấy phép bên thứ ba mà chưa kiểm tra giấy phép và ghi vào [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
- Không thêm file `*.md` trừ khi thay đổi cần. Ưu tiên sửa tài liệu có sẵn.
- Giữ văn phong đơn giản: không ngôn từ quảng cáo, không emoji.

## Trước khi mở thay đổi

Chạy local CI từ thư mục gốc repository. Đây là bộ kiểm tra của dự án; không dùng GitHub Actions.

```bash
tools/local-ci.sh              # Linux, WSL hoặc Git Bash
tools/local-ci.ps1 -Wsl Ubuntu # Windows PowerShell, các bước Linux trong distro WSL
```

Dùng `--strict` (`-Strict`) để lỗi khi có bước bị bỏ qua. Kết quả ghi vào `ci-logs/<UTC>/`; dòng cuối là `LOCAL CI PASS` hoặc `LOCAL CI FAIL`. Ghi rõ trong mô tả thay đổi mọi bước bị lỗi hoặc bị bỏ qua. Danh sách bước xem trong [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md).

Cài PyYAML một lần bằng `python3 -m pip install 'PyYAML==6.0.2'`.

Không chạy trình cài đặt, timer hay dịch vụ đang sống trên máy production để kiểm tra thay đổi; dùng phương pháp `--destdir` trong [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md). Integration test (`tools/integration-test.sh`) cài đặt thật, nên chỉ chạy trong môi trường dùng một lần có `/etc/ide-disposable`.

## Quy ước mã

- Script shell: `set -euo pipefail`; `umask 077` với script ghi trạng thái. Đạt mức shellcheck mà local CI dùng.
- Python: ưu tiên thư viện chuẩn; giữ tương thích Python 3.8.
- Công việc nền đi qua `engine/ide-run.sh` (governor, rồi khóa cho tác vụ nặng). Không khởi động việc nặng trực tiếp từ unit.
- URL nguồn phải là `https://`. Không bỏ qua `safefetch` khi khám phá.
- Khi đổi tên hoặc xóa hàm, script hay khóa, cập nhật mọi nơi gọi và mọi test trong cùng thay đổi. Không giữ alias hay shim.

## Kiểm thử

- Chỉ thêm test khi nó bắt được lỗi hợp lý với người dùng hoặc trường hợp biên. Không test cấu hình, mã nguồn văn bản, giá trị mặc định hay việc không ném lỗi.
- Test phải xác định, độc lập, không cần mạng hay AdGuard Home đang chạy, trừ các test trình cài đặt vốn đã cần mạng.
- Nếu thay đổi làm vỡ test cũ, chỉ sửa test khi hành vi mới là chủ ý. Không làm yếu test để nó pass.

## Thay đổi nguồn

- Nguồn mới cần: URL HTTPS ổn định, id, mục trong `policy.json`, giấy phép đã ghi, và `validate_config.py` đạt.
- Khám phá (`ide discover`) là đường chính. `--promote` thêm tối đa một nguồn mỗi lần và cổng cập nhật vẫn áp dụng.
- Đọc [docs/SOURCE_MANAGEMENT.md](docs/SOURCE_MANAGEMENT.md) trước khi đổi vòng đời.

## Tài liệu

- Các file `docs/`, `SECURITY.md` và `CONTRIBUTING.md` song ngữ: tiếng Anh trước, tiếng Việt sau dưới tiêu đề `## Tiếng Việt`. Khi sửa một ngôn ngữ, sửa ngôn ngữ kia.
- `THIRD_PARTY_LICENSES.md` chỉ có tiếng Anh.
- Thay đổi hành vi người dùng thấy được cần cập nhật tài liệu trong cùng thay đổi.

## Commit và pull request

- Mỗi commit một thay đổi logic. Tiêu đề ngắn, dạng mệnh lệnh.
- Mô tả thay đổi gì, vì sao, và đã kiểm tra thế nào. Liệt kê mọi kiểm tra chưa chạy.
- Không đưa vào sản phẩm sinh ra, bản sao lưu, log, `ci-logs/` hay đầu ra `/tmp`.

## Giấy phép đóng góp

Dự án chưa có giấy phép (`LICENSE.md`: mọi quyền được bảo lưu chờ quyết định của chủ sở hữu). Không giả định đóng góp của bạn được phép tái sử dụng. Hỏi người bảo trì trước khi gửi tài liệu bạn không sở hữu.

## Lỗ hổng bảo mật

Không báo cáo lỗ hổng trong issue công khai. Làm theo [SECURITY.md](SECURITY.md).
