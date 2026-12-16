<#
.SYNOPSIS
  Local CI for Windows (PowerShell 5.1 / 7): runs every platform-independent check, and optionally the Linux checks inside a WSL distro.
.DESCRIPTION
  Zero cost, no GitHub Actions. Writes logs, SUMMARY.md and result.json under ci-logs\<UTC>. Prints LOCAL CI PASS or LOCAL CI FAIL; exit code 0/1.
.PARAMETER Wsl
  Name of a WSL distro. When given, the repository is copied into it and tools/local-ci.sh runs there; its result is included.
.PARAMETER Integration
  With -Wsl: also run tools/integration-test.sh as root in that distro (the distro MUST be disposable and contain /etc/ide-disposable).
.PARAMETER Strict
  Count skipped steps as failures.
#>
[CmdletBinding()]
param([string]$Wsl = '', [switch]$Integration, [switch]$Strict, [string]$LogDir = '')
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $repo
$ts = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
if (-not $LogDir) { $LogDir = Join-Path $repo "ci-logs\$ts" }
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$py = (Get-Command python -ErrorAction SilentlyContinue); if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) { Write-Host 'python not found'; exit 2 }
$sha = (git rev-parse HEAD 2>$null); $dirty = if (git status --porcelain 2>$null) { 'dirty' } else { 'clean' }
$results = New-Object System.Collections.ArrayList
function Invoke-Step([string]$Name, [scriptblock]$Block, [string]$SkipReason = '') {
    if ($SkipReason) { Write-Host "SKIP  $Name ($SkipReason)"; [void]$results.Add([pscustomobject]@{name=$Name;result='SKIP';exit='-';seconds=0;note=$SkipReason}); return }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $log = Join-Path $LogDir "$Name.log"
    & $Block *> $log
    $rc = $LASTEXITCODE; if ($null -eq $rc) { $rc = 0 }
    $sw.Stop()
    $res = if ($rc -eq 0) { 'PASS' } else { 'FAIL' }
    Write-Host ("{0,-5} {1} (exit {2}, {3:N0}s)" -f $res, $Name, $rc, $sw.Elapsed.TotalSeconds)
    [void]$results.Add([pscustomobject]@{name=$Name;result=$res;exit=$rc;seconds=[int]$sw.Elapsed.TotalSeconds;note=''})
}
$sc = $null
foreach ($c in @((Get-Command shellcheck -ErrorAction SilentlyContinue), (Get-ChildItem "$env:APPDATA\Python\*\Scripts\shellcheck.exe" -ErrorAction SilentlyContinue | Select-Object -First 1))) { if ($c) { $sc = if ($c.Source) { $c.Source } else { $c.FullName }; break } }
$gl = Get-Command gitleaks -ErrorAction SilentlyContinue
$al = Get-Command actionlint -ErrorAction SilentlyContinue
$pyexe = $py.Source
Invoke-Step 'py-compile'        { & $pyexe -m compileall -q engine installer tools tests performance }
Invoke-Step 'unit-tests'        { & $pyexe -m unittest discover -s tests -v }
Invoke-Step 'config-validation' { & $pyexe tools\validate_config.py }
Invoke-Step 'license-check'     { & $pyexe tools\license_check.py }
Invoke-Step 'yaml-validation'   { & $pyexe -c "import glob,yaml;[yaml.safe_load(open(f,encoding='utf-8')) for f in glob.glob('.github/workflows/*.yml')];print('ok')" }
Invoke-Step 'actionlint'        { & $al.Source } $(if (-not $al) { 'actionlint not installed' } else { '' })
Invoke-Step 'shellcheck'        { & $sc --severity=error (Get-ChildItem engine\*.sh, installer\*.sh, tests\*.sh, tools\*.sh | ForEach-Object { $_.FullName }) engine\ide } $(if (-not $sc) { 'shellcheck not installed' } else { '' })
Invoke-Step 'secret-scan'       { & $pyexe tools\privacy_scan.py; if ($LASTEXITCODE -eq 0 -and $gl) { & $gl.Source detect --redact --no-banner } ; if ($LASTEXITCODE -eq 0 -and $env:IDE_PRIVATE_DENYLIST) { & $pyexe tools\denylist_scan.py --history } }
if ($Wsl) {
    $tmpTar = Join-Path $env:TEMP "ide-ci-$ts.tar"
    git archive --format=tar -o $tmpTar HEAD
    $wslTar = (wsl -d $Wsl -- wslpath -a $tmpTar).Trim()
    Invoke-Step 'wsl-local-ci' {
        wsl -d $Wsl -u root -- bash -c "rm -rf /root/ide-ci && mkdir /root/ide-ci && tar -xf '$wslTar' -C /root/ide-ci && cd /root/ide-ci && git init -q . && git add -A >/dev/null && git -c user.name=ci -c user.email=ci@localhost commit -qm snapshot && bash tools/local-ci.sh --log-dir /root/ide-ci-logs"
    }
    if ($Integration) {
        Invoke-Step 'wsl-integration' { wsl -d $Wsl -u root -- bash -c "cd /root/ide-ci && bash tools/integration-test.sh" }
    }
    Remove-Item $tmpTar -ErrorAction SilentlyContinue
}
$fail = @($results | Where-Object result -eq 'FAIL').Count; $skip = @($results | Where-Object result -eq 'SKIP').Count; $pass = @($results | Where-Object result -eq 'PASS').Count
$final = if ($fail -gt 0 -or ($Strict -and $skip -gt 0)) { 'FAIL' } else { 'PASS' }
$head = @("# Local CI run $ts (Windows)", '', "- commit: ``$sha`` (working tree: $dirty)", "- version file: $((Get-Content VERSION -Raw).Trim())",
  "- host: $([Environment]::OSVersion.VersionString); PowerShell $($PSVersionTable.PSVersion)", "- python: $(& $pyexe --version 2>&1)",
  "- shellcheck: $(if ($sc) { (& $sc --version | Select-String 'version:').Line } else { 'not installed' })", "- gitleaks: $(if ($gl) { & $gl.Source version } else { 'not installed' })", '')
$table = @('| step | result | exit | seconds | note |', '|---|---|---|---|---|') + ($results | ForEach-Object { "| $($_.name) | $($_.result) | $($_.exit) | $($_.seconds) | $($_.note) |" })
($head + $table) | Set-Content -Encoding UTF8 (Join-Path $LogDir 'SUMMARY.md')
[pscustomobject]@{ result = "LOCAL CI $final"; commit = $sha; tree = $dirty; strict = [bool]$Strict; passed = $pass; failed = $fail; skipped = $skip; steps = $results } | ConvertTo-Json -Depth 4 | Set-Content -Encoding UTF8 (Join-Path $LogDir 'result.json')
Write-Host ""; Write-Host "passed=$pass failed=$fail skipped=$skip commit=$($sha.Substring(0,12)) ($dirty) logs=$LogDir"
Write-Host "LOCAL CI $final"
exit $(if ($final -eq 'PASS') { 0 } else { 1 })
