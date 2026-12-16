# Local CI run 20261216T082345Z

- commit: `c6a56aa561998ad329290ad02c2453744b5bbe3f` (working tree: clean)
- version file: 1.0.0-rc.1
- host: Linux 6.18.58.1-microsoft-standard-WSL2 x86_64; Ubuntu 22.04.5 LTS
- WSL distro: Ubuntu-22.04
- bash: 5.1.16(1)-release; python: Python 3.10.12; PyYAML: 5.4.1
- shellcheck: version: 0.8.0
- gitleaks: 8.30.1
- actionlint: 1.7.12
- cpus: 12; mem: 31976 MiB

| step | result | exit | seconds | note |
|---|---|---|---|---|
| py-compile | PASS | 0 | 0 |  |
| unit-tests | PASS | 0 | 0 |  |
| config-validation | PASS | 0 | 1 |  |
| yaml-validation | PASS | 0 | 0 |  |
| actionlint | PASS | 0 | 0 |  |
| shell-syntax | PASS | 0 | 0 |  |
| shellcheck | PASS | 0 | 1 |  |
| sandbox-behaviour | PASS | 0 | 15 |  |
| installer-tests | PASS | 0 | 18 |  |
| license-check | PASS | 0 | 0 |  |
| secret-scan | PASS | 0 | 1 |  |
| release-verify | PASS | 0 | 1 |  |
