# auto-trackers-fetcher

**English** · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [日本語](README.ja.md)

![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
[![Auto Update](https://github.com/DaXiGua732/auto-trackers-fetcher/actions/workflows/update-trackers.yml/badge.svg)](https://github.com/DaXiGua732/auto-trackers-fetcher/actions/workflows/update-trackers.yml)
![Last Update](https://img.shields.io/github/last-commit/DaXiGua732/auto-trackers-fetcher)

Two plain-text lists of public BitTorrent trackers, collected from six projects, deduplicated and checked hourly by GitHub Actions. **You don't need Python to use the lists.**

## Subscribe in your client

Start with **Best**. If your client supports automatic updates from a URL, copy the GitHub Raw link below into its tracker list settings. If it only accepts individual tracker addresses, open the link and paste the **contents** instead. The jsDelivr mirrors may lag behind GitHub.

| List | GitHub Raw | jsDelivr |
| --- | --- | --- |
| Best · everyday use | [tracker.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/tracker.txt) | [tracker.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/tracker.txt) |
| All · wider coverage | [all_trackers.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/all_trackers.txt) | [all_trackers.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/all_trackers.txt) |

Trackers help clients find peers. They don't host files, guarantee faster downloads or bring back missing seeds. **Don't add public trackers to private torrents.** A tracker can see your IP address and the torrent's info hash.

Open-source clients include [qBittorrent](https://github.com/qbittorrent/qBittorrent), [qBittorrent Enhanced Edition](https://github.com/c0re100/qBittorrent-Enhanced-Edition), [Transmission](https://github.com/transmission/transmission), [LibreTorrent for Android](https://github.com/proninyaroslav/libretorrent) and [Motrix](https://github.com/agalwood/Motrix). Subscription support varies by client and version.

## Run the fetcher yourself

Use Python 3.8+ (a maintained release is recommended). Run the following commands from the repository directory. If upgrading, reinstall the requirements: the script now uses `urllib3` instead of `requests`.

**Network privacy:** The script connects directly to sources and trackers. It does not automatically use `HTTP_PROXY`, `HTTPS_PROXY` or `.netrc`. If your traffic must go through a proxy, use the published lists instead.

```bash
python -m pip install -r requirements.txt
python auto-trackers-fetcher.py --lang en --help

# Show the Best sources and mirrors without connecting
python auto-trackers-fetcher.py --group best --list-sources

# Preview changes, then update both files in the current directory
python auto-trackers-fetcher.py --dry-run
python auto-trackers-fetcher.py

# Update only the All list in a separate directory
python auto-trackers-fetcher.py --group all --max-workers 8 --output-dir ./lists
```

### Language and options

`--lang` overrides automatic detection. The first available setting wins: `LC_ALL`, `LC_MESSAGES`, `LANG`, then the system locale. Regional variants such as `es_MX.UTF-8` use the base language. Unsupported system languages fall back to English. Language selection affects help and messages, never tracker URLs or file contents.

| Option | Effect |
| --- | --- |
| `--lang {en,zh,es,ja}` | English, Simplified Chinese, Spanish or Japanese |
| `--group best` / `--group all` | Process only one list; the default is both |
| `--list-sources` | Print output names, sources and mirrors, then exit offline |
| `--output-dir DIR` | Write to `DIR` instead of the current directory; create it if needed |
| `--dry-run` | Fetch, check and compare without creating files or directories |
| `--max-workers N` | Limit concurrent validation threads to 1–64 (default: 20) |
| `--log-level LEVEL` | `DEBUG`, `INFO` (default), `WARNING` or `ERROR` |
| `--no-validate` | Skip DNS and HTTP checks, not URL filtering. Use with `--dry-run` for troubleshooting only |
| `-h`, `--help` | Show command help |

## Sources and checks

The two lists share eight primary URLs. Each source is scheduled once per run, with up to ten concurrent downloads. Each distinct host is resolved once and each tracker URL checked once across both lists. Sources may overlap; inclusion in several lists is not independent verification.

| Project | Best | All |
| --- | --- | --- |
| [ngosang/trackerslist](https://github.com/ngosang/trackerslist) | `trackers_best.txt` | `trackers_all.txt` |
| [XIU2/TrackersListCollection](https://github.com/XIU2/TrackersListCollection) | `best.txt` | `all.txt` |
| [newTrackon](https://newtrackon.com/) | `/api/stable` | `/api/stable` |
| [newTrackon NZ](https://newtrackon.co.nz/list) · online, score ≥90, listed ≥7 days | `/api/stable` | `/api/stable` |
| [evilbit](https://tracker.evilbit.de/lists) · answering now, tracked ≥10 days, ≥95% uptime in the 30-day window | `/api/list` | `/api/list` |
| [Trackers.Run](https://trackers.run/about/) · automated dual-stack checks | — | [UDP, HTTP, HTTPS](https://trackers.run/s/wp_up_hp_hs_v4_v6.txt) |

- **Downloads:** HTTPS only, no redirects. If an ngosang Raw request fails or yields an invalid list, the script immediately switches to the corresponding jsDelivr mirror. Primary and mirror share a three-attempt limit. Transient failures, 429 and 5xx responses use exponential backoff with jitter. Compressed, non-UTF-8, empty or oversized feeds are discarded (256 KiB or 1,024 unique trackers per feed maximum).
- **URLs:** Only `udp`, `http` and `https` with `/announce` or `/announce.php` are accepted. Credentials, query strings, fragments, invalid ports and non-public IP literals are rejected. UDP requires a port. The script normalizes scheme and host case, strips trailing slashes and sorts unique URLs.
- **DNS:** Hosts must resolve exclusively to public addresses. **UDP is DNS-only**; the script does not perform UDP handshakes.
- **HTTP(S):** The script connects to a checked IP with the original Host header and TLS hostname verification. It sends no torrent details, reads only the response headers and never follows redirects. A 2xx, 400 or 403 response indicates a reachable endpoint, not a successful announce or a trustworthy operator.

## Troubleshooting

Each list is updated independently using an atomic file replacement. Unchanged files are not rewritten. The previous file is preserved if it cannot be read, no entries remain, or the count drops by **both more than 20% and more than five entries**. A single failed feed need not fail the entire run.

If many entries disappear, run `python auto-trackers-fetcher.py --dry-run --log-level DEBUG`. If many unrelated hosts resolve to `198.18.x.x` or `198.19.x.x`, check your proxy's Fake-IP mode. Use a resolver that returns public addresses or use the published lists. Compare results in a new `--output-dir` before replacing an existing list. Do not bypass validation to overwrite a checked list.

Exit codes: `0` success (including preview, unchanged files and listing sources), `1` update failure or file protection triggered, `2` invalid arguments, `130` interrupted.

## Development and scheduling

- Edit [the script](auto-trackers-fetcher.py), not the generated lists. `STABLE_URLS` is shared; `BEST_TRACKER_URLS` and `ALL_TRACKER_URLS` define the groups. The [project glossary](GLOSSARY.md) is in Chinese.
- Run [offline tests](test_auto_trackers.py) with `python -m unittest -v test_auto_trackers`. Files are written only inside temporary directories.
- The [workflow](.github/workflows/update-trackers.yml) is scheduled at the top of each hour UTC. You can also select **Actions → Auto Update Trackers → Run workflow**. Only successful runs with changed lists create a commit.

[MIT License](LICENSE). Created with assistance from Gemini for learning and technical exchange.
