# Third-party licences

This file lists the upstream projects behind the software and data that Intelligent-DNS-Engine uses or fetches. It states a licence only where a file in the research record or in the repository states it. Everything else is marked `unverified`. Verify before you redistribute anything.

## Redistribution policy

- **The compiled Master blocklist is not redistributed.** The repository contains `config/sources.json` (URLs and ids), not the built list. Each host builds its own list from the URLs.
- The installer downloads AdGuard Home (pinned version, checksum-verified), the Tranco ranking, and the Public Suffix List at install time. These are not redistributed in the repository.
- Two corpora are in the repository: `config/p2/blind.tsv` and `config/p2/marginal.tsv`. They are labelled domain samples derived from third-party lists. Their licence review is pending. They must be reviewed before any public release.
- Gate every source on a verified licence. Do not add sources with non-commercial, no-derivatives, all-rights-reserved or missing licences (research: Part B, redistribution section).

## Software

| Component | Upstream | Licence | Source of statement |
|-----------|----------|---------|---------------------|
| AdGuard Home (pinned `v1.0.2`) | `AdguardTeam/AdGuardHome` | GPL-3.0 | `research/part-A-dns-engines.md` (LICENSE.txt verified) |
| dnsproxy (inside AdGuard Home) | `AdguardTeam/dnsproxy` | not read | `unverified` |
| Public Suffix List | publicsuffix.org | MPL-2.0 | Stated in the project assignment; not in the research files. Not research-verified |
| Tranco ranking | tranco-list.eu | `unverified` | No licence statement in the research files or repository |

## Blocklist sources (`config/sources.json`)

Licence column uses the wording of the research files. "Repo" is the upstream repository named in the URL; "list" is the individual filter file. Where only the repository is known, the list licence is `unverified`.

| ID | Name | Upstream project (from URL) | Licence of upstream | Status |
|----|------|-----------------------------|---------------------|--------|
| 646 | HaGeZi Pro++ | `hagezi/dns-blocklists` (jsDelivr) | GPL-3.0 (repo LICENSE and README, research Part B and C) | Repo verified; list-level upstream terms unverified |
| 651 | Dandelion Sprout Anti-Malware | `AdguardTeam/HostlistsRegistry` (filter_12) | Registry GPL-3.0 (research Part B); list upstream unverified | List `unverified` |
| 656 | Dandelion Sprout Anti Push Notifications | `AdguardTeam/HostlistsRegistry` (filter_39) | Registry GPL-3.0; list upstream unverified | List `unverified` |
| 658 | HaGeZi Gambling Mini | `hagezi/dns-blocklists` | GPL-3.0 (repo) | Repo verified; list upstream unverified |
| 659 | AWAvenue Ads Rule (Only Ads) | `TG-Twilight/AWAvenue-Ads-Rule` | not in research files | `unverified` |
| 664 | Perflyst & Dandelion Sprout Smart-TV | `AdguardTeam/HostlistsRegistry` (filter_7) | Registry GPL-3.0; list upstream unverified (`Perflyst/PiHoleBlocklist` is MIT in research Part C, but its link to filter_7 is not verified) | List `unverified` |
| 670 | TIF Mini (threat intelligence) | `hagezi/dns-blocklists` | GPL-3.0 (repo); threat-feed upstreams unverified | Repo verified; feed upstreams unverified |
| 671 | Encrypted DNS Bypass | `hagezi/dns-blocklists` (doh-vpn-proxy-bypass) | GPL-3.0 (repo) | Repo verified; list upstream unverified |
| 673 | AdGuard DNS filter | `AdguardTeam/HostlistsRegistry` (filter_1), upstream `AdguardTeam/AdGuardSDNSFilter` | GPL-3.0 (AdGuardSDNSFilter LICENSE read, research Part C) | Verified for the upstream repo |
| 674 | URLhaus malware protection | abuse.ch URLhaus, via HostlistsRegistry (filter_11) | not in research files | `unverified` |
| 675 | PhishTank and OpenPhish anti-phishing | PhishTank and OpenPhish, via HostlistsRegistry (filter_30) | not in research files | `unverified` |
| ep | EasyPrivacy | `easylist/easylist` (easylist.to) | "GPLv3 + second licence" (research Part C; second licence text not read) | Dual licence; second licence `unverified` |
| el | EasyList | `easylist/easylist` (easylist.to) | "GPLv3 + second licence" (research Part C; second licence text not read) | Dual licence; second licence `unverified` |
| ag3 | AdGuard Tracking Protection | `AdguardTeam/AdguardFilters` (filters.adtidy.org) | GPL-3.0 (AdguardFilters repo API, research Part C) | Repo verified; file-level `unverified` |
| ag2 | AdGuard Base | `AdguardTeam/AdguardFilters` | GPL-3.0 (repo) | Repo verified; file-level `unverified` |
| ag11 | AdGuard Mobile Ads | `AdguardTeam/AdguardFilters` | GPL-3.0 (repo) | Repo verified; file-level `unverified` |
| ubof | uBlock filters | `uBlockOrigin/uAssets` | GPL-3.0 (repo, API, research Part C) | Repo verified; file-level `unverified` |
| ubop | uBlock privacy | `uBlockOrigin/uAssets` | GPL-3.0 (repo) | Repo verified; file-level `unverified` |
| ubob | uBlock badware | `uBlockOrigin/uAssets` | GPL-3.0 (repo) | Repo verified; file-level `unverified` |
| ubou | uBlock unbreak (disabled) | `uBlockOrigin/uAssets` | GPL-3.0 (repo) | Disabled in `config/sources.json` |
| ubq | uBlock quick-fixes (disabled) | `uBlockOrigin/uAssets` | GPL-3.0 (repo) | Disabled in `config/sources.json` |

## Vietnam overlay (`profiles/vietnam.sources.json`)

| ID | Name | Upstream project | Licence | Status |
|----|------|------------------|---------|--------|
| 647 | ABPVN Viet Nam | `abpvn/abpvn` (HostlistsRegistry filter_16 mirrors it) | GPL-3.0 (repo LICENSE and README read, research Part C) | Repo verified; the HostlistsRegistry copy is not separately checked |

## Other repositories named in research (not configured)

These are not sources in `config/sources.json` and are listed so their licence status is on record.

| Project | Licence | Status |
|---------|---------|--------|
| `bigdargon/hostsVN` | MIT (API, research Part C) | Not configured |
| `AdguardTeam/cname-trackers` | MIT-style text (LICENSE read, research Part C) | Not configured |
| `StevenBlack/hosts` | MIT (API, research Part C) | Not configured |
| `badmojr/1Hosts` | MPL-2.0 (API, research Part C) | Not configured |
| `mitchellkrogza/Phishing.Database` | MIT (API, research Part C) | Not configured |
| `AdAway/adaway.github.io` | Site GPLv3+, blocklist CC BY 3.0 (LICENSE.md read, research Part C) | Not configured |
| `Perflyst/PiHoleBlocklist` | MIT (LICENSE read, research Part C) | Not configured |
| `DandelionSprout/adfilt` | NOASSERTION; README not available | `unverified` |
| `LoganBarnett/dns-smart-block` | no licence | Must not be used |
| `notracking`, `Spam404/lists`, `kboghdady` lists | `unverified` | Not configured |

## Items that need action before public release

1. Verify the list-level licence of each `unverified` source, or remove the source.
2. Verify the Tranco and Public Suffix List licence text from the upstream projects (the MPL-2.0 for PSL is not research-verified).
3. Complete the licence review of `config/p2/blind.tsv` and `config/p2/marginal.tsv`.
4. Choose the project licence (`LICENSE.md` currently reserves all rights).
