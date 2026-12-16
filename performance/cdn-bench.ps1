<#
.SYNOPSIS
  Per-host, per-resolver DNS / TCP / TLS / HTTP latency benchmark.
  Windows PowerShell 5.1 and PowerShell 7 on Windows. No external modules, no admin rights.
  On Linux/macOS use dns_bench.py (same methodology and JSON/CSV schema).

.DESCRIPTION
  Phases (each measured and reported separately, never cumulative):
    dns   : Resolve-DnsName A and AAAA; sample 1 = 'first', samples 2..N = 'repeat'
    tcp   : TCP connect (port 443) to the address the resolver returned
    tls   : TLS handshake only, certificate validation ON (cert errors = failures)
    http  : GET / over TLS, max 1 MiB read; status (4xx/5xx = failure), TTFB, total,
            small-object throughput (NOT max bandwidth)
  Also: Google DoH ECS check (once per run) and, for 8.8.8.8/8.8.4.4 only, a DNS
  interception check comparing UDP/53 answers with Google DoH answers.

  DNS latency alone does not determine CDN performance. A single run is not evidence.

.EXAMPLE
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\cdn-bench.ps1
.EXAMPLE
  .\cdn-bench.ps1 -Resolver 'google=8.8.8.8','cf=1.1.1.1' -Samples 10 -Rounds 3 -Pause 600
.EXAMPLE
  .\cdn-bench.ps1 -Compare before.json, after.json
#>
[CmdletBinding()]
param(
    [string]$HostSets = (Join-Path $PSScriptRoot 'hostsets'),
    [string[]]$Categories,
    [string[]]$Resolver,
    [ValidateRange(1, 1000)][int]$Samples = 10,
    [ValidateRange(1, 1000)][int]$Rounds = 1,
    [ValidateRange(0, 86400)][int]$Pause = 0,
    [ValidateRange(1, 120)][int]$TimeoutSec = 8,
    [string]$OutDir = (Join-Path ([IO.Path]::GetTempPath()) 'intelligent-dns-bench'),
    [string[]]$Compare
)

$ErrorActionPreference = 'Stop'
$script:Version = '1.0'
$script:UA = 'intelligent-dns-bench/1.0 (PowerShell)'
$script:DohUrl = 'https://dns.google/resolve'
$script:EcsName = 'o-o.myaddr.l.google.com'
$script:GoogleResolvers = @('8.8.8.8', '8.8.4.4')
$script:MaxRead = 1048576
$script:MinKibpsBytes = 16384
$script:LowN = 5
$script:Inv = [Globalization.CultureInfo]::InvariantCulture
$script:CsvFields = @('run_id', 'round', 'timestamp_utc', 'resolver', 'category', 'host', 'metric',
    'sample_index', 'ok', 'value_ms', 'error', 'detail')
$script:HttpMetrics = @('http.status', 'http.ttfb', 'http.total', 'http.small_object_kibps')

# ----------------------------------------------------------------- inputs
function Read-HostSets {
    param([string]$Dir, [string[]]$Only)
    if (-not (Test-Path -LiteralPath $Dir)) { throw "hostsets dir not found: $Dir" }
    $seen = @{}
    $cats = @{}
    $out = New-Object System.Collections.ArrayList
    foreach ($f in (Get-ChildItem -LiteralPath $Dir -Filter '*.txt' | Sort-Object Name)) {
        $cat = [IO.Path]::GetFileNameWithoutExtension($f.Name)
        $cats[$cat] = $true
        if ($Only -and ($Only -notcontains $cat)) { continue }
        foreach ($line in (Get-Content -LiteralPath $f.FullName -Encoding UTF8)) {
            $h = ($line -split '#', 2)[0].Trim().ToLowerInvariant().TrimEnd('.')
            if ($h -eq '' -or $seen.ContainsKey($h)) { continue }
            $seen[$h] = $true
            [void]$out.Add(@{ cat = $cat; host = $h })
        }
    }
    if ($Only) {
        foreach ($o in $Only) { if (-not $cats.ContainsKey($o)) { throw "unknown category: $o" } }
    }
    if ($out.Count -eq 0) { throw 'no hosts loaded' }
    return , $out.ToArray()
}

function ConvertTo-Resolver {
    param([string]$Spec)
    if ($Spec -eq 'system') { return @{ name = 'system'; ip = $null } }
    $eq = $Spec.IndexOf('=')
    if ($eq -lt 1) { throw "expected NAME=IP or 'system', got '$Spec'" }
    $name = $Spec.Substring(0, $eq)
    $addr = $Spec.Substring($eq + 1)
    $ip = $null
    if (-not [Net.IPAddress]::TryParse($addr, [ref]$ip)) {
        throw "bad IP in '$Spec' (PowerShell supports IP only, no port; use dns_bench.py for ports)"
    }
    return @{ name = $name; ip = $ip.ToString() }
}

# ----------------------------------------------------------------- errors
function Get-ErrLabel {
    param($Exc)
    $x = $Exc
    while ($null -ne $x -and $null -ne $x.InnerException -and
           ($x -is [AggregateException] -or $x -is [System.Management.Automation.RuntimeException] -or
            $x -is [System.IO.IOException])) {
        $x = $x.InnerException
    }
    if ($x -is [System.Security.Authentication.AuthenticationException]) {
        if ($x.Message -match 'certificate') { return 'cert_error' }
        return 'tls_error'
    }
    if ($x -is [System.Net.Sockets.SocketException]) {
        if ($x.ErrorCode -eq 10060) { return 'timeout' }
        if ($x.ErrorCode -eq 10061) { return 'refused' }
        return 'os_error(' + $x.ErrorCode + ')'
    }
    if ($x -is [TimeoutException]) { return 'timeout' }
    return 'error(' + $x.GetType().Name + ')'
}

# ----------------------------------------------------------------- DNS (Resolve-DnsName, Windows only)
function Measure-Dns {
    param([string]$HostName, [string]$Type, $Server)
    $p = @{ Name = $HostName; Type = $Type; ErrorAction = 'Stop' }
    if ($null -ne $Server) { $p['Server'] = $Server; $p['DnsOnly'] = $true }
    $sw = New-Object System.Diagnostics.Stopwatch
    $sw.Start()
    try {
        $recs = @(Resolve-DnsName @p)
        $sw.Stop()
    } catch {
        $sw.Stop()
        $msg = ($_.Exception.Message -replace '\s+', ' ')
        $err = 'dns_error'
        if ($msg -match 'does not exist') { $err = 'nxdomain' }
        elseif ($msg -match 'timed out|timeout') { $err = 'timeout' }
        if ($msg.Length -gt 120) { $msg = $msg.Substring(0, 120) }
        return @{ ms = $null; addrs = @(); error = $err; detail = $msg }
    }
    $addrs = @($recs | Where-Object { ("$($_.Type)" -eq $Type) -and ("$($_.Section)" -eq 'Answer') } |
        ForEach-Object { "$($_.IPAddress)" })
    $det = ''
    if ($addrs.Count -eq 0) { $det = 'nodata' }
    return @{ ms = $sw.Elapsed.TotalMilliseconds; addrs = $addrs; error = $null; detail = $det }
}

# ----------------------------------------------------------------- TCP / TLS / HTTP
function Connect-Tcp {
    param([string]$Ip, [int]$Port, [int]$TmoMs)
    $addr = [Net.IPAddress]::Parse($Ip)
    $c = New-Object -TypeName System.Net.Sockets.TcpClient -ArgumentList $addr.AddressFamily
    $sw = New-Object -TypeName System.Diagnostics.Stopwatch
    try {
        $sw.Start()
        $t = $c.ConnectAsync($addr, $Port)
        if (-not $t.Wait($TmoMs)) {
            throw (New-Object -TypeName System.TimeoutException -ArgumentList 'connect timeout')
        }
        $sw.Stop()
    } catch {
        $c.Close()
        throw
    }
    $c.ReceiveTimeout = $TmoMs
    $c.SendTimeout = $TmoMs
    return @{ client = $c; ms = $sw.Elapsed.TotalMilliseconds }
}

function Measure-TcpConnect {
    param([string]$Ip, [int]$TmoMs)
    try {
        $cn = Connect-Tcp $Ip 443 $TmoMs
    } catch {
        return @{ ms = $null; error = (Get-ErrLabel $_.Exception); detail = '' }
    }
    $cn.client.Close()
    return @{ ms = $cn.ms; error = $null; detail = $Ip }
}

function Measure-Tls {
    param([string]$Ip, [string]$HostName, [int]$TmoMs)
    $cn = $null
    $ssl = $null
    try {
        $cn = Connect-Tcp $Ip 443 $TmoMs            # TCP connect here, NOT timed
        $ns = $cn.client.GetStream()
        $ssl = New-Object -TypeName System.Net.Security.SslStream -ArgumentList $ns, $false
        $sw = New-Object -TypeName System.Diagnostics.Stopwatch
        $sw.Start()
        $ssl.AuthenticateAsClient($HostName)        # default validation ON; only handshake timed
        $sw.Stop()
        return @{ ms = $sw.Elapsed.TotalMilliseconds; error = $null; detail = [string]$ssl.SslProtocol }
    } catch {
        return @{ ms = $null; error = (Get-ErrLabel $_.Exception); detail = '' }
    } finally {
        if ($null -ne $ssl) { $ssl.Dispose() }
        if ($null -ne $cn) { $cn.client.Close() }
    }
}

function Get-StatusCode {
    param([string]$Line)
    $p = $Line.Split(' ')
    if ($p.Length -ge 2 -and $p[0].StartsWith('HTTP/') -and $p[1] -match '^\d{3}$') { return [int]$p[1] }
    return -1
}

function Measure-Http {
    param([string]$Ip, [string]$HostName, [int]$TmoMs)
    $res = @{ status = $null; error = $null; detail = ''; ttfb = $null; total = $null; kibps = $null }
    $cn = $null
    $ssl = $null
    try {
        $cn = Connect-Tcp $Ip 443 $TmoMs            # handshake NOT timed here
        $ns = $cn.client.GetStream()
        $ssl = New-Object -TypeName System.Net.Security.SslStream -ArgumentList $ns, $false
        $ssl.AuthenticateAsClient($HostName)
        $reqText = "GET / HTTP/1.1`r`nHost: $HostName`r`nUser-Agent: $script:UA`r`nAccept: */*`r`n" +
                   "Accept-Encoding: identity`r`nConnection: close`r`n`r`n"
        $req = [Text.Encoding]::ASCII.GetBytes($reqText)
        $sw = New-Object -TypeName System.Diagnostics.Stopwatch
        $sw.Start()
        $ssl.Write($req, 0, $req.Length)
        $ssl.Flush()
        $buf = New-Object byte[] 65536
        $total = 0
        $first = $null
        $head = ''
        $status = $null
        while ($total -lt $script:MaxRead) {
            $want = [Math]::Min(65536, $script:MaxRead - $total)
            $n = $ssl.Read($buf, 0, $want)
            if ($n -le 0) { break }
            if ($null -eq $first) { $first = $sw.Elapsed.TotalMilliseconds }
            $total += $n
            if ($null -eq $status) {
                $head += [Text.Encoding]::ASCII.GetString($buf, 0, $n)
                $idx = $head.IndexOf("`r`n")
                if ($idx -ge 0) { $status = Get-StatusCode $head.Substring(0, $idx) }
            }
        }
        $tEnd = $sw.Elapsed.TotalMilliseconds
    } catch {
        $res.error = Get-ErrLabel $_.Exception
        return $res
    } finally {
        if ($null -ne $ssl) { $ssl.Dispose() }
        if ($null -ne $cn) { $cn.client.Close() }
    }
    if ($null -eq $first) { $res.error = 'no_response'; return $res }
    if ($null -eq $status -or $status -lt 0) { $res.error = 'bad_status_line'; return $res }
    $res.status = $status
    $res.detail = "status=$status bytes=$total"
    if ($status -ge 400) {
        $res.error = 'http_' + [int][Math]::Floor($status / 100) + 'xx'
        return $res
    }
    $res.ttfb = $first
    $res.total = $tEnd
    if ($total -ge $script:MinKibpsBytes) {
        $win = ($tEnd - $first) / 1000.0
        if ($win -gt 0) { $res.kibps = ($total / 1024.0) / $win }
    }
    return $res
}

# ----------------------------------------------------------------- DoH checks
function Get-Doh {
    param([string]$Name, [string]$Type, [int]$Tmo)
    $u = $script:DohUrl + '?name=' + [Uri]::EscapeDataString($Name) + '&type=' + $Type
    $r = Invoke-WebRequest -Uri $u -Headers @{ Accept = 'application/dns-json' } -UseBasicParsing `
        -TimeoutSec $Tmo -UserAgent $script:UA
    return ($r.Content | ConvertFrom-Json)
}

function Get-JsonProp {
    param($Obj, [string]$Name)
    $p = $Obj.PSObject.Properties[$Name]
    if ($null -eq $p) { return $null }
    return $p.Value
}

function Test-Special {
    param([string]$A)
    $ip = [Net.IPAddress]::Parse($A)
    $b = $ip.GetAddressBytes()
    if ($ip.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork) {
        $x = $b[0]
        $y = $b[1]
        return ($x -eq 10 -or $x -eq 127 -or $x -eq 0 -or ($x -eq 172 -and $y -ge 16 -and $y -le 31) -or
                ($x -eq 192 -and $y -eq 168) -or ($x -eq 169 -and $y -eq 254) -or $x -ge 224)
    }
    return ($A -eq '::1' -or $A -eq '::' -or $A.StartsWith('fe80') -or $A.StartsWith('fc') -or
            $A.StartsWith('fd') -or $A.StartsWith('ff'))
}

function Get-Verdict {
    param($Udp, $Doh, $DohErr)
    if ($Udp.error) { return 'udp_error' }
    if ($DohErr) { return 'doh_error' }
    if ($Udp.rcode -ne $Doh.rcode) { return 'rcode_mismatch' }
    $uSpecial = @($Udp.addrs | Where-Object { Test-Special $_ }).Count -gt 0
    $dSpecial = @($Doh.addrs | Where-Object { Test-Special $_ }).Count -gt 0
    if ($uSpecial -and -not $dSpecial) { return 'suspicious_special_answer' }
    $a = @($Udp.addrs | Sort-Object -Unique) -join ','
    $b = @($Doh.addrs | Sort-Object -Unique) -join ','
    if ($a -ne $b) { return 'answer_mismatch' }
    return 'match'
}

function Invoke-Checks {
    param($Resolvers, $Hosts, [int]$Tmo)
    $out = @{ ecs = $null; interception = New-Object System.Collections.ArrayList }
    try {
        $j = Get-Doh $script:EcsName 'TXT' $Tmo
        $txt = @($(Get-JsonProp $j 'Answer') | ForEach-Object { "$(Get-JsonProp $_ 'data')" })
        $subnet = $null
        foreach ($t in $txt) {
            if ($t.StartsWith('edns0-client-subnet ')) { $subnet = $t.Substring(20) }
        }
        $out.ecs = @{ error = $null; status = (Get-JsonProp $j 'Status'); txt_answers = $txt
                      edns_client_subnet = $subnet
                      note = 'reports the egress address Google sees for this machine; shared only with dns.google' }
    } catch {
        $out.ecs = @{ error = (Get-ErrLabel $_.Exception) }
    }
    foreach ($rs in $Resolvers) {
        if ($null -eq $rs.ip) {
            [void]$out.interception.Add(@{ resolver = 'system'; skipped = 'system resolver has no raw UDP path; pass NAME=IP to check' })
            continue
        }
        if ($script:GoogleResolvers -notcontains $rs.ip) {
            [void]$out.interception.Add(@{ resolver = $rs.name; skipped = 'only Google DoH is used as reference; same resolver only for 8.8.8.8/8.8.4.4' })
            continue
        }
        $rows = New-Object System.Collections.ArrayList
        $counts = @{}
        foreach ($h in $Hosts) {
            $u = Measure-Dns $h.host 'A' $rs.ip
            $udp = @{ error = $u.error; rcode = 0; addrs = $u.addrs }
            if ($u.error -eq 'nxdomain') { $udp.rcode = 3; $udp.error = $null; $udp.addrs = @() }
            elseif ($u.error) { $udp.rcode = $null }
            $dohErr = $null
            $doh = @{ rcode = $null; addrs = @() }
            try {
                $d = Get-Doh $h.host 'A' $Tmo
                $doh.rcode = [int](Get-JsonProp $d 'Status')
                $doh.addrs = @($(Get-JsonProp $d 'Answer') | Where-Object { (Get-JsonProp $_ 'type') -eq 1 } |
                    ForEach-Object { "$(Get-JsonProp $_ 'data')" })
            } catch {
                $dohErr = Get-ErrLabel $_.Exception
            }
            $verdict = Get-Verdict $udp $doh $dohErr
            if ($null -ne $dohErr) { $verdict = 'doh_error' }
            if ($counts.ContainsKey($verdict)) { $counts[$verdict]++ } else { $counts[$verdict] = 1 }
            [void]$rows.Add(@{ host = $h.host; verdict = $verdict; udp_rcode = $udp.rcode; udp_addrs = @($udp.addrs)
                               udp_error = $udp.error; doh_rcode = $doh.rcode; doh_addrs = @($doh.addrs); doh_error = $dohErr })
        }
        [void]$out.interception.Add(@{ resolver = $rs.name; resolver_ip = $rs.ip; reference = $script:DohUrl
            compared = $rows.Count; counts = $counts; src_check = 'not available in PowerShell (Resolve-DnsName)'
            note = 'CDN answers are location-dependent; answer_mismatch is a flag to inspect, not proof of interception'
            rows = @($rows) })
    }
    return $out
}

# ----------------------------------------------------------------- runner
function Add-Sample {
    param($List, $Meta, [int]$Round, $Res, [string]$Cat, [string]$HostName, [string]$Metric,
          [int]$Idx, [bool]$Ok, $Value, [string]$Err, [string]$Det)
    $v = $null
    if ($null -ne $Value) { $v = [Math]::Round([double]$Value, 3) }
    [void]$List.Add([pscustomobject]@{
        run_id = $Meta.run_id; round = $Round; timestamp_utc = $Meta.ts; resolver = $Res.name
        category = $Cat; host = $HostName; metric = $Metric; sample_index = $Idx; ok = $Ok
        value_ms = $v; error = $Err; detail = $Det })
}

function Invoke-Round {
    param($Round, $Meta, $Hosts, $Resolvers, [int]$N, [int]$Tmo, $Out)
    $addr = @{}
    foreach ($rs in $Resolvers) {
        foreach ($h in $Hosts) {
            foreach ($qt in @('A', 'AAAA')) {
                for ($i = 0; $i -lt $N; $i++) {
                    $label = 'repeat'
                    if ($i -eq 0) { $label = 'first' }
                    $r = Measure-Dns $h.host $qt $rs.ip
                    $key = $rs.name + '|' + $h.host
                    if ($i -eq 0 -and $r.addrs.Count -gt 0 -and -not $addr.ContainsKey($key)) { $addr[$key] = $r.addrs[0] }
                    $ok = ($null -eq $r.error)
                    $val = $null
                    if ($ok) { $val = $r.ms }
                    Add-Sample $Out $Meta $Round $rs $h.cat $h.host ("dns.$qt.$label") $i $ok $val $r.error $r.detail
                }
            }
        }
    }
    foreach ($rs in $Resolvers) {
        foreach ($h in $Hosts) {
            $ip = $addr[($rs.name + '|' + $h.host)]
            for ($i = 0; $i -lt $N; $i++) {
                if ($null -eq $ip) {
                    Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'tcp.connect' $i $false $null 'no_address' ''
                    continue
                }
                $r = Measure-TcpConnect $ip $Tmo
                Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'tcp.connect' $i ($null -eq $r.error) $r.ms $r.error $ip
            }
        }
    }
    foreach ($rs in $Resolvers) {
        foreach ($h in $Hosts) {
            $ip = $addr[($rs.name + '|' + $h.host)]
            for ($i = 0; $i -lt $N; $i++) {
                if ($null -eq $ip) {
                    Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'tls.handshake' $i $false $null 'no_address' ''
                    continue
                }
                $r = Measure-Tls $ip $h.host $Tmo
                $det = $r.detail
                if (-not $det) { $det = $ip }
                Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'tls.handshake' $i ($null -eq $r.error) $r.ms $r.error $det
            }
        }
    }
    foreach ($rs in $Resolvers) {
        foreach ($h in $Hosts) {
            $ip = $addr[($rs.name + '|' + $h.host)]
            for ($i = 0; $i -lt $N; $i++) {
                if ($null -eq $ip) {
                    foreach ($m in $script:HttpMetrics) {
                        Add-Sample $Out $Meta $Round $rs $h.cat $h.host $m $i $false $null 'no_address' ''
                    }
                    continue
                }
                $r = Measure-Http $ip $h.host $Tmo
                if ($r.error) {
                    foreach ($m in $script:HttpMetrics) {
                        Add-Sample $Out $Meta $Round $rs $h.cat $h.host $m $i $false $null $r.error $r.detail
                    }
                    continue
                }
                Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'http.status' $i $true $null '' $r.detail
                Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'http.ttfb' $i $true $r.ttfb '' $r.detail
                Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'http.total' $i $true $r.total '' $r.detail
                $kOk = ($null -ne $r.kibps)
                $kErr = ''
                if (-not $kOk) { $kErr = 'read<16KiB' }
                Add-Sample $Out $Meta $Round $rs $h.cat $h.host 'http.small_object_kibps' $i $kOk $r.kibps $kErr $r.detail
            }
        }
    }
}

# ----------------------------------------------------------------- statistics
function Get-Summary {
    param($Samples)
    $groups = [ordered]@{}
    foreach ($s in $Samples) {
        $k = $s.resolver + '|' + $s.host + '|' + $s.metric
        if (-not $groups.Contains($k)) { $groups[$k] = New-Object System.Collections.ArrayList }
        [void]$groups[$k].Add($s)
    }
    $rows = New-Object System.Collections.ArrayList
    foreach ($k in $groups.Keys) {
        $rs = @($groups[$k])
        $n = $rs.Count
        $nOk = @($rs | Where-Object { $_.ok }).Count
        $vals = @($rs | Where-Object { $_.ok -and $null -ne $_.value_ms } | ForEach-Object { [double]$_.value_ms })
        $item = [ordered]@{
            key = $k; resolver = $rs[0].resolver; category = $rs[0].category; host = $rs[0].host
            metric = $rs[0].metric; n = $n; n_ok = $nOk
            fail_rate = [Math]::Round(1.0 - $nOk / $n, 4); n_value = $vals.Count
        }
        if ($vals.Count -gt 0) {
            $sv = @($vals | Sort-Object)
            $cnt = $sv.Count
            $sum = 0.0
            foreach ($v in $sv) { $sum += $v }
            $avg = $sum / $cnt
            if ($cnt % 2 -eq 1) { $med = $sv[[int](($cnt - 1) / 2)] }
            else { $med = ($sv[$cnt / 2 - 1] + $sv[$cnt / 2]) / 2.0 }
            $p95 = $sv[[Math]::Max(0, [int][Math]::Ceiling(0.95 * $cnt) - 1)]
            $p99 = $sv[[Math]::Max(0, [int][Math]::Ceiling(0.99 * $cnt) - 1)]
            $sd = $null
            if ($cnt -ge 2) {
                $ss = 0.0
                foreach ($v in $sv) { $ss += ($v - $avg) * ($v - $avg) }
                $sd = [Math]::Sqrt($ss / ($cnt - 1))
            }
            $jit = $null
            if ($vals.Count -ge 2) {
                $dsum = 0.0
                for ($j = 1; $j -lt $vals.Count; $j++) { $dsum += [Math]::Abs($vals[$j] - $vals[$j - 1]) }
                $jit = $dsum / ($vals.Count - 1)
            }
            $item['avg_ms'] = [Math]::Round($avg, 3)
            $item['median_ms'] = [Math]::Round([double]$med, 3)
            $item['p95_ms'] = [Math]::Round([double]$p95, 3)
            $item['p99_ms'] = [Math]::Round([double]$p99, 3)
            $item['min_ms'] = [Math]::Round([double]$sv[0], 3)
            $item['max_ms'] = [Math]::Round([double]$sv[$cnt - 1], 3)
            $item['stdev_ms'] = $null
            if ($null -ne $sd) { $item['stdev_ms'] = [Math]::Round($sd, 3) }
            $item['jitter_ms'] = $null
            if ($null -ne $jit) { $item['jitter_ms'] = [Math]::Round($jit, 3) }
        } else {
            foreach ($f in @('avg_ms', 'median_ms', 'p95_ms', 'p99_ms', 'min_ms', 'max_ms', 'stdev_ms', 'jitter_ms')) {
                $item[$f] = $null
            }
        }
        [void]$rows.Add([pscustomobject]$item)
    }
    return , $rows.ToArray()
}

function Format-Num {
    param($X)
    if ($null -eq $X) { return '-' }
    return ([double]$X).ToString('0.0', $script:Inv)
}

function Format-Delta {
    param($X, $Y)
    if ($null -eq $X -or $null -eq $Y) { return '-' }
    $d = ([double]$Y) - ([double]$X)
    return $d.ToString('+0.0;-0.0;0.0', $script:Inv)
}

function Write-Summary {
    param($Rows)
    '{0,-10} {1,-26} {2,-26} {3,4} {4,6} {5,9} {6,9} {7,9}' -f 'resolver', 'host', 'metric', 'n', 'fail%', 'avg_ms', 'med_ms', 'p95_ms' | Write-Host
    foreach ($r in $Rows) {
        $hn = $r.host
        if ($hn.Length -gt 26) { $hn = $hn.Substring(0, 26) }
        $mn = $r.metric
        if ($mn.Length -gt 26) { $mn = $mn.Substring(0, 26) }
        $line = '{0,-10} {1,-26} {2,-26} {3,4} {4,6} {5,9} {6,9} {7,9}' -f $r.resolver, $hn, $mn, $r.n,
            ([double]$r.fail_rate * 100).ToString('0.0', $script:Inv),
            (Format-Num $r.avg_ms), (Format-Num $r.median_ms), (Format-Num $r.p95_ms)
        Write-Host $line
    }
}

function Write-Outputs {
    param([string]$Dir, [string]$RunId, $Doc, $Samples)
    if (-not (Test-Path -LiteralPath $Dir)) { [void](New-Item -ItemType Directory -Path $Dir -Force) }
    $jPath = Join-Path $Dir ($RunId + '.json')
    $cPath = Join-Path $Dir ($RunId + '.csv')
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($jPath, ($Doc | ConvertTo-Json -Depth 12), $enc)
    $lines = New-Object System.Collections.ArrayList
    [void]$lines.Add(($script:CsvFields -join ','))
    foreach ($s in $Samples) {
        $cells = New-Object System.Collections.ArrayList
        foreach ($f in $script:CsvFields) {
            $v = $s.$f
            if ($null -eq $v) { $txt = '' }
            elseif ($v -is [double]) { $txt = ([double]$v).ToString('R', $script:Inv) }
            else { $txt = [string]$v }
            if ($txt -match '[,"\r\n]') { $txt = '"' + $txt.Replace('"', '""') + '"' }
            [void]$cells.Add($txt)
        }
        [void]$lines.Add(($cells -join ','))
    }
    [IO.File]::WriteAllText($cPath, (($lines -join "`r`n") + "`r`n"), $enc)
    return @($jPath, $cPath)
}

# ----------------------------------------------------------------- compare
function Invoke-Compare {
    param([string]$Before, [string]$After)
    $a = Get-Content -LiteralPath $Before -Raw -Encoding UTF8 | ConvertFrom-Json
    $b = Get-Content -LiteralPath $After -Raw -Encoding UTF8 | ConvertFrom-Json
    Write-Host ('before: run {0}  {1}' -f $a.run_id, $a.started_utc)
    Write-Host ('after : run {0}  {1}' -f $b.run_id, $b.started_utc)
    $ha = @($a.params.hosts | Sort-Object -Unique)
    $hb = @($b.params.hosts | Sort-Object -Unique)
    $onlyA = @($ha | Where-Object { $hb -notcontains $_ }).Count
    $onlyB = @($hb | Where-Object { $ha -notcontains $_ }).Count
    if ($onlyA -gt 0 -or $onlyB -gt 0) {
        Write-Host ('WARNING: host sets differ; only common hosts compared. only_before={0} only_after={1}' -f $onlyA, $onlyB)
    }
    $sa = @{}
    foreach ($s in $a.summary) { $sa[$s.key] = $s }
    $sb = @{}
    foreach ($s in $b.summary) { $sb[$s.key] = $s }
    $keys = @($sa.Keys | Where-Object { $sb.ContainsKey($_) } | Sort-Object)
    if ($keys.Count -eq 0) { throw 'no common resolver/host/metric keys' }
    '{0,-10} {1,-24} {2,-24} {3,9} {4,9} {5,9} {6,9} {7,9} {8,9} {9,9} {10,9} {11,9}' -f 'resolver', 'host', 'metric',
        'n_bef', 'n_aft', 'avg_bef', 'avg_aft', 'd_avg', 'd_med', 'd_p95', 'fail_bef', 'fail_aft' | Write-Host
    $low = $false
    foreach ($k in $keys) {
        $x = $sa[$k]
        $y = $sb[$k]
        if ([Math]::Min([int]$x.n, [int]$y.n) -lt $script:LowN) { $low = $true }
        $hn = [string]$x.host
        if ($hn.Length -gt 24) { $hn = $hn.Substring(0, 24) }
        $mn = [string]$x.metric
        if ($mn.Length -gt 24) { $mn = $mn.Substring(0, 24) }
        $line = '{0,-10} {1,-24} {2,-24} {3,9} {4,9} {5,9} {6,9} {7,9} {8,9} {9,9} {10,8} {11,8}' -f $x.resolver, $hn, $mn,
            $x.n, $y.n, (Format-Num $x.avg_ms), (Format-Num $y.avg_ms), (Format-Delta $x.avg_ms $y.avg_ms),
            (Format-Delta $x.median_ms $y.median_ms), (Format-Delta $x.p95_ms $y.p95_ms),
            (([double]$x.fail_rate) * 100).ToString('0.0', $script:Inv) + '%',
            (([double]$y.fail_rate) * 100).ToString('0.0', $script:Inv) + '%'
        Write-Host $line
    }
    Write-Host 'Deltas are after - before (ms; fail in percentage points). n = attempts per side.'
    if ($low) { Write-Host ('WARNING: some rows have fewer than {0} samples; those deltas are not evidence.' -f $script:LowN) }
    Write-Host 'A single pair of runs does not establish a trend; use several rounds/time windows.'
}

# ----------------------------------------------------------------- main
if ($Compare -and $Compare.Count -eq 2) {
    Invoke-Compare $Compare[0] $Compare[1]
    return
}
if ($Compare) { throw '-Compare needs exactly two files: -Compare before.json, after.json' }

# Resolve-DnsName, Invoke-WebRequest: enable TLS 1.2 for PS 5.1 (process-scoped only).
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch {
    # Tls12 unavailable on this .NET runtime; DoH calls will fail and be recorded as errors.
}

if (-not $Resolver -or $Resolver.Count -eq 0) { $Resolver = @('system') }
$resolvers = @()
foreach ($spec in $Resolver) {
    foreach ($part in $spec.Split(',')) {
        if ($part.Trim() -ne '') { $resolvers += ,(ConvertTo-Resolver $part.Trim()) }
    }
}
$hosts = Read-HostSets $HostSets $Categories
$now = [DateTime]::UtcNow
$suffix = [Guid]::NewGuid().ToString('N').Substring(0, 6)
$runId = $now.ToString('yyyyMMdd', $script:Inv) + 'T' + $now.ToString('HHmmss', $script:Inv) + 'Z-' + $suffix
$meta = @{ run_id = $runId; ts = $now.ToString("yyyy-MM-dd'T'HH:mm:ss", $script:Inv) + '+00:00' }

Write-Host ('run {0}: {1} hosts, resolvers={2}, samples={3}, rounds={4}' -f $runId, $hosts.Count,
    (($resolvers | ForEach-Object { $_.name }) -join ','), $Samples, $Rounds)
[Console]::Error.WriteLine('NOTE: DNS latency alone does not determine CDN performance; one run is not evidence.')

$sampleList = New-Object System.Collections.ArrayList
for ($rnd = 1; $rnd -le $Rounds; $rnd++) {
    Write-Host ('round {0}/{1} ...' -f $rnd, $Rounds)
    Invoke-Round $rnd $meta $hosts $resolvers $Samples $(($TimeoutSec) * 1000) $sampleList
    if ($rnd -lt $Rounds -and $Pause -gt 0) { Start-Sleep -Seconds $Pause }
}

$checks = Invoke-Checks $resolvers $hosts $TimeoutSec
$summary = Get-Summary $sampleList
$catOrder = @($hosts | ForEach-Object { $_.cat } | Sort-Object -Unique)
$hsMap = [ordered]@{}
foreach ($c in $catOrder) { $hsMap[$c] = @($hosts | Where-Object { $_.cat -eq $c } | ForEach-Object { $_.host }) }
$resList = @($resolvers | ForEach-Object { [pscustomobject]@{ name = $_.name; ip = $_.ip; port = 53 } })
$doc = [ordered]@{
    schema = 'intelligent-dns-bench/1'
    tool = [ordered]@{ name = 'cdn-bench.ps1'; version = $script:Version }
    run_id = $runId
    started_utc = $meta.ts
    platform = [Environment]::OSVersion.VersionString
    powershell = $PSVersionTable.PSVersion.ToString()
    params = [ordered]@{ resolvers = $resList; samples = $Samples; rounds = $Rounds; pause_s = $Pause
        timeout_s = $TimeoutSec; hosts = @($hosts | ForEach-Object { $_.host }); hostsets = $hsMap }
    checks = $checks
    summary = $summary
    samples = @($sampleList)
}
$paths = Write-Outputs $OutDir $runId $doc $sampleList
Write-Summary $summary
Write-Host ''
Write-Host ('wrote ' + $paths[0])
Write-Host ('wrote ' + $paths[1])
