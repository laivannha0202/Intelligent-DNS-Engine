# Local CI run 20261216T151300Z

- commit: `5c256b4febbde4ec68a2514e489c6a24b7c0eab1` (working tree: clean)
- version file: 1.0.0-rc.3
- host: Linux 6.18.58.1-microsoft-standard-WSL2 x86_64; Ubuntu 24.04.5 LTS
- WSL distro: Ubuntu-24.04
- bash: 5.2.21(1)-release; python: Python 3.12.3; PyYAML: 6.0.1
- shellcheck: version: 0.9.0
- gitleaks: 8.30.1
- actionlint: 1.7.12
- cpus: 12; mem: 31976 MiB

| step | result | exit | seconds | note |
|---|---|---|---|---|
| py-compile | PASS | 0 | 0 |  |
| unit-tests | PASS | 0 | 0 |  |
| config-validation | PASS | 0 | 0 |  |
| yaml-validation | PASS | 0 | 1 |  |
| actionlint | PASS | 0 | 0 |  |
| shell-syntax | PASS | 0 | 0 |  |
| shellcheck | PASS | 0 | 5 |  |
| sandbox-behaviour | PASS | 0 | 162 |  |
| installer-tests | PASS | 0 | 11 |  |
| license-check | PASS | 0 | 0 |  |
| secret-scan | PASS | 0 | 1 |  |
| release-verify | PASS | 0 | 1 |  |
