Tokyo VPS -> public resolvers, 70 hostnames, A records, 3 rounds, resolver order shuffled/ run once without. Median over rounds of the per-round median (ms).
| resolver | warm query (new conn) | warm query (reused conn) | first query | cold unique-NXDOMAIN | warm total incl. connect | warm P95 | fail |
|---|---|---|---|---|---|---|---|
| gUDP[udp] | 3.0 | None | 3.2 | 8.7 | None | 72.3 | 0.0 |
| gDoT[tls] | 11.6 | 3.2 | 12.4 | 16.7 | 19.7 | 25.5 | 0.0 |
| gDoH[https] | 5.1 | 4.3 | 5.0 | 12.7 | 15.5 | 15.5 | 0.0 |
| cfUDP[udp] | 2.5 | None | 2.6 | 6.7 | None | 8.0 | 0.0 |
| cfDoT[tls] | 45.3 | 1.9 | 45.2 | 49.3 | 52.9 | 51.7 | 0.0 |
| cfDoH[https] | 4.4 | 3.3 | 4.4 | 7.8 | 15.9 | 11.0 | 0.0 |
| q9UDP[udp] | 1.6 | None | 1.7 | 6.3 | None | 11.6 | 0.0 |
| q9DoT[tls] | 3.5 | 1.7 | 4.0 | 8.9 | 11.6 | 9.1 | 0.0 |
| q9DoH[https] | None | None | None | None | None | None | 1.0 |
