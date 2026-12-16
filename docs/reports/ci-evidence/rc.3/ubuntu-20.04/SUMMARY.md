# Local CI run 20261216T155035Z

- commit: `ed122208471161054dde249860b1d6910ab2a132` (working tree: clean)
- version file: 1.0.0-rc.3
- host: Linux 6.18.58.1-microsoft-standard-WSL2 x86_64; Ubuntu 20.04.5 LTS
- WSL distro: ide-focal
- bash: 5.0.17(1)-release; python: Python 3.8.10; PyYAML: 5.3.1
- shellcheck: version: 0.7.0
- gitleaks: 8.30.1
- actionlint: 1.7.12
- cpus: 12; mem: 31976 MiB

| step | result | exit | seconds | note |
|---|---|---|---|---|
| py-compile | PASS | 0 | 0 |  |
| unit-tests | PASS | 0 | 1 |  |
| config-validation | PASS | 0 | 0 |  |
| yaml-validation | PASS | 0 | 0 |  |
| actionlint | PASS | 0 | 0 |  |
| shell-syntax | PASS | 0 | 0 |  |
| shellcheck | PASS | 0 | 3 |  |
| sandbox-behaviour | PASS | 0 | 150 |  |
| installer-tests | PASS | 0 | 8 |  |
| license-check | PASS | 0 | 0 |  |
| secret-scan | PASS | 0 | 1 |  |
| release-verify | PASS | 0 | 1 |  |
