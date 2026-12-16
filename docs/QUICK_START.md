# Quick start

Goal: a DNS resolver on a Linux VPS with AdGuard Home and the Master blocklist, served only to your own networks. Full details: [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md).

Requirements: Linux with systemd, root access, a fixed public IP (example `203.0.113.10`), port 53 free on that address, at least 700 MiB RAM and 3 GiB free disk. Ubuntu 20.04 works but is not recommended for new Internet-facing hosts. The installer was integration-tested under WSL2 on Ubuntu 20.04, 22.04 and 24.04 (x86_64). Debian is not tested.

## 1. Get a verified release

```bash
TAG=v1.0.0-rc.1
REPO=https://example.com/YOUR_ORG/intelligent-dns-engine
curl --proto '=https' --tlsv1.2 -fLO "$REPO/releases/download/$TAG/intelligent-dns-engine-$TAG.tar.gz"
curl --proto '=https' --tlsv1.2 -fLO "$REPO/releases/download/$TAG/SHA256SUMS"
sha256sum -c SHA256SUMS
```

Do not pipe a remote script into a shell. The `sha256sum -c` line must print `OK`.

Releases are built locally with `tools/build-release.sh` into `dist/`. If a release is published, its archive and `SHA256SUMS` are uploaded to the release page by hand. To check a local build, run `tools/verify-release.sh dist`.

## 2. Unpack and preflight

```bash
sudo mkdir -p /opt/src && sudo tar -xzf "intelligent-dns-engine-$TAG.tar.gz" -C /opt/src
cd "/opt/src/intelligent-dns-engine-$TAG"
sudo ./installer/install.sh --dry-run --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

The dry run prints the plan and changes nothing.

## 3. Install

```bash
sudo ./installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

`--allow-client` is required for any non-loopback `--listen-ip`. Use your own client CIDR. The installer builds the first Master before AdGuard Home starts, which can take several minutes.

## 4. Check

```bash
ide status
ide doctor
dig @203.0.113.10 pagead2.googlesyndication.com +short    # expect 0.0.0.0
dig @203.0.113.10 example.com +short                     # expect a real address
```

The admin UI listens on `127.0.0.1:3000`. Reach it through an SSH tunnel:

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_HOST
```

The admin password is in `/root/.ide-admin-credentials` (mode 0600). Read it with `sudo cat`, then delete the file after you store the password elsewhere.

## 5. Point a device at it

Set the DNS server on one device to `203.0.113.10` and confirm blocking. See the client sections in [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md).

---

## Tiếng Việt

Mục tiêu: một bộ phân giải DNS trên VPS Linux với AdGuard Home và danh sách Master, chỉ phục vụ mạng của bạn. Chi tiết đầy đủ: [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md).

Yêu cầu: Linux có systemd, quyền root, địa chỉ IP công cộng cố định (ví dụ `203.0.113.10`), cổng 53 trống trên địa chỉ đó, tối thiểu 700 MiB RAM và 3 GiB đĩa trống. Ubuntu 20.04 chạy được nhưng không khuyến nghị cho máy mới hướng Internet. Trình cài đặt đã chạy integration test trong WSL2 trên Ubuntu 20.04, 22.04 và 24.04 (x86_64). Debian chưa được kiểm thử.

## 1. Lấy bản phát hành đã xác minh

```bash
TAG=v1.0.0-rc.1
REPO=https://example.com/YOUR_ORG/intelligent-dns-engine
curl --proto '=https' --tlsv1.2 -fLO "$REPO/releases/download/$TAG/intelligent-dns-engine-$TAG.tar.gz"
curl --proto '=https' --tlsv1.2 -fLO "$REPO/releases/download/$TAG/SHA256SUMS"
sha256sum -c SHA256SUMS
```

Không đưa script từ xa vào shell. Dòng `sha256sum -c` phải in `OK`.

Bản phát hành được dựng cục bộ bằng `tools/build-release.sh` vào `dist/`. Nếu có phát hành công khai, tệp nén và `SHA256SUMS` được tải lên trang phát hành thủ công. Để kiểm tra bản dựng cục bộ, chạy `tools/verify-release.sh dist`.

## 2. Giải nén và kiểm tra trước

```bash
sudo mkdir -p /opt/src && sudo tar -xzf "intelligent-dns-engine-$TAG.tar.gz" -C /opt/src
cd "/opt/src/intelligent-dns-engine-$TAG"
sudo ./installer/install.sh --dry-run --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

Lệnh dry run in kế hoạch và không thay đổi gì.

## 3. Cài đặt

```bash
sudo ./installer/install.sh -y --listen-ip 203.0.113.10 --allow-client 198.51.100.0/24
```

`--allow-client` bắt buộc với mọi `--listen-ip` không phải loopback. Dùng CIDR client của bạn. Trình cài đặt dựng Master đầu tiên trước khi AdGuard Home khởi động, việc này có thể mất vài phút.

## 4. Kiểm tra

```bash
ide status
ide doctor
dig @203.0.113.10 pagead2.googlesyndication.com +short    # kỳ vọng 0.0.0.0
dig @203.0.113.10 example.com +short                     # kỳ vọng địa chỉ thật
```

Giao diện quản trị lắng nghe tại `127.0.0.1:3000`. Truy cập qua đường hầm SSH:

```bash
ssh -L 3000:127.0.0.1:3000 YOUR_USER@YOUR_HOST
```

Mật khẩu quản trị nằm trong `/root/.ide-admin-credentials` (quyền 0600). Đọc bằng `sudo cat`, rồi xóa tệp sau khi đã lưu mật khẩu ở nơi khác.

## 5. Trỏ một thiết bị về máy chủ

Đặt DNS của một thiết bị thành `203.0.113.10` và kiểm tra việc chặn. Xem các phần theo thiết bị trong [INSTALLATION_GUIDE.md](INSTALLATION_GUIDE.md).
