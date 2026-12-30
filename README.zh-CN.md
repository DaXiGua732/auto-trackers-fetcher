# auto-trackers-fetcher 🛰️

[English](README.md) · **简体中文** · [Español](README.es.md) · [日本語](README.ja.md)

![Python](https://img.shields.io/badge/python-3.8%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Auto Update](https://github.com/DaXiGua732/auto-trackers-fetcher/actions/workflows/update-trackers.yml/badge.svg)
![Last Update](https://img.shields.io/github/last-commit/DaXiGua732/auto-trackers-fetcher)

从 6 个公开项目聚合 BitTorrent Tracker，去重、质检并生成两份纯文本列表。GitHub Actions 每小时尝试更新一次，内容有变化时才提交。

## 直接订阅

如果客户端支持从 URL 自动更新 Tracker，复制下面的 **Raw** 地址。只支持手动添加的客户端，请打开链接并粘贴文件内容，而不是订阅地址本身。

| 列表 | GitHub Raw | jsDelivr（可能有缓存） |
| --- | --- | --- |
| 精选，日常使用 | [tracker.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/tracker.txt) | [tracker.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/tracker.txt) |
| 全量，扩大覆盖范围 | [all_trackers.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/all_trackers.txt) | [all_trackers.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/all_trackers.txt) |

Tracker 帮助客户端找到正在分享同一种子的其他用户，不提供文件本身。更多 Tracker 不保证更快，也不能让无人做种的资源恢复。公共 Tracker 可能看到你的 IP 和种子标识，**不要给私有种子添加公共列表**。

## 自己运行

使用 Python 3.8+，推荐仍在维护的 Python 版本。旧版用户也请重新安装依赖：网络库已从 `requests` 改为 `urllib3`。脚本直接连接源和 Tracker，不自动读取 `HTTP_PROXY`、`HTTPS_PROXY` 或 `.netrc`。如果必须经代理访问，请勿直接运行。

命令行按 `LC_ALL` → `LC_MESSAGES` → `LANG` → 系统语言的顺序选择界面语言，未支持的语言回退到英文。可用 `--lang` 指定英语 `en`、简体中文 `zh`、西班牙语 `es` 或日语 `ja`。此设置只影响帮助、日志和提示，不改变订阅地址或文件内容。

```bash
python -m pip install -r requirements.txt

# 查看中文帮助
python auto-trackers-fetcher.py --lang zh --help

# 不联网，查看精选组订阅了哪些源
python auto-trackers-fetcher.py --group best --list-sources

# 预览两组的变化，不写文件也不创建目录
python auto-trackers-fetcher.py --dry-run

# 更新两组，默认写到当前目录
python auto-trackers-fetcher.py

# 只更新全量组，降低质检并发，写到指定目录
python auto-trackers-fetcher.py --group all --max-workers 8 --output-dir ./lists
```

| 参数 | 用法 |
| --- | --- |
| `--lang {en,zh,es,ja}` | 指定本次运行的语言，优先于系统设置 |
| `--group best` / `--group all` | 只拉取、质检和更新指定组；省略则处理两组 |
| `--list-sources` | 打印所选组的输出文件名和源 URL，随后退出 |
| `--output-dir DIR` | 输出目录，默认当前目录；正常运行时自动创建 |
| `--dry-run` | 只预览，同样检查空结果和骤降 |
| `--max-workers N` | 质检线程上限，1–64，默认 20 |
| `--log-level LEVEL` | `DEBUG`、`INFO`（默认）、`WARNING`、`ERROR` |
| `--no-validate` | 跳过 DNS 和 HTTP 质检，仍执行 URL 筛选与去重；仅建议配合 `--dry-run` 排查源问题 |
| `-h` / `--help` | 查看命令帮助 |

## 来源与筛选

每轮最多并发拉取 10 个源。两组共用 **8 个不同的主地址**，每个地址只安排一次拉取任务，合并质检后按组输出。各项目可能收录相同的 Tracker，项目数量不代表独立背书的次数。

**GitHub Raw 无法访问时**，ngosang 的精选和全量列表各自自动切换到对应的 jsDelivr 镜像。主地址首次请求失败或返回无效列表就立即切换；成功时不请求镜像。主备合计最多尝试 3 次，镜像也须通过相同的检查。镜像有缓存，内容可能稍旧。用 `--list-sources` 查看主备地址，日志中的 `[切换备用源]` 会说明切换原因。

| 项目及维护说明 | 精选 | 全量 |
| --- | --- | --- |
| [ngosang/trackerslist](https://github.com/ngosang/trackerslist) | `trackers_best.txt` | `trackers_all.txt` |
| [XIU2/TrackersListCollection](https://github.com/XIU2/TrackersListCollection) | `best.txt` | `all.txt` |
| [newTrackon](https://newtrackon.com/) | `/api/stable` | `/api/stable` |
| [newTrackon NZ](https://newtrackon.co.nz/list)：当前在线，评分至少 90，已收录至少 7 天 | `/api/stable` | `/api/stable` |
| [evilbit](https://tracker.evilbit.de/lists)：当前有响应，已监测至少 10 天，过去 30 天窗口内可用率至少 95% | `/api/list` | `/api/list` |
| [Trackers.Run](https://trackers.run/about/)：自动测试，提供双栈列表 | — | [UDP、HTTP、HTTPS](https://trackers.run/s/wp_up_hp_hs_v4_v6.txt) |

### 本地质检的边界

- **拉取**：仅使用配置中的 HTTPS 源，不跟随跳转。每个源最多尝试 3 次，网络错误、429 和 5xx 使用指数退避加随机抖动。单源超过 256 KiB 或去重后超过 1,024 条、编码不是 UTF-8、返回压缩内容时，整份舍弃，不截取前半份发布。
- **解析**：仅收录 `udp`、`http`、`https`，路径限定为 `/announce` 或 `/announce.php`。拒绝凭据、查询参数、片段、异常端口和非公网 IP 字面量。UDP 必须指定端口。协议和主机名转小写，移除末尾斜杠，按 URL 去重并排序。
- **DNS**：同一主机每轮只查一次。没有地址或解析结果混有非公网地址就过滤。**UDP 仅检查地址，不发送 UDP 握手**。使用 `--no-validate` 时无法判断域名是否指向内网。
- **HTTP(S)**：只连接已检查的公网 IP，保留原始 Host 和 HTTPS 证书主机名校验；不跟随跳转。GET 请求不携带种子信息，不读取响应正文。2xx、400 和 403 仅表示端点有响应，不保证实际 announce 成功，也不代表运营者可信。

## 更新失败怎么办？

每组独立比较旧文件。没有条目、质检后为空、读不出旧文件，或条目数下降**超过 20% 且减少超过 5 条**时，保留旧文件。无变化时跳过写入；有变化时用同目录临时文件原子替换。一个组失败不会撤销另一个组的本地更新。

遇到骤降时，先检查日志中的失败源和网络环境，再用 `--output-dir` 指向一个新目录核对结果，不必先删除原文件。单个源失败不一定导致整组失败。

如果源都能拉取，但质检大量过滤，请运行 `python auto-trackers-fetcher.py --dry-run --log-level DEBUG`。若许多无关域名都解析为 `198.18.x.x` 或 `198.19.x.x`，可能是代理在使用 Fake-IP。这些地址不属于公网。请在能返回真实公网地址的 DNS 环境中运行，或使用仓库订阅地址。不要用 `--no-validate` 覆盖已质检的列表。

| 退出码 | 含义 |
| --- | --- |
| `0` | 所选组成功（含无变化或预览），或成功列出源 |
| `1` | 任一组失败、触发保护或目录操作失败 |
| `2` | 参数错误 |
| `130` | Ctrl-C 中断 |

## 开发与定时更新

- [脚本](auto-trackers-fetcher.py) 中的 `STABLE_URLS` 是两组共用的源，`BEST_TRACKER_URLS` 和 `ALL_TRACKER_URLS` 定义各组。术语见 [GLOSSARY.md](GLOSSARY.md)。
- [离线回归测试](test_auto_trackers.py)：`python -m unittest -v test_auto_trackers`。网络请求由测试替代，文件操作使用临时目录。
- [GitHub Actions](.github/workflows/update-trackers.yml) 按 UTC 每小时整点调度，也可在 **Actions → Auto Update Trackers → Run workflow** 手动触发。只有脚本成功且列表发生变化才提交。请修改源配置而非手动维护生成文件。

## 💻 推荐开源下载软件

为了获得最佳的下载体验，建议配合以下优秀的开源 BT 客户端使用本项目提供的 Tracker 列表：

| 软件名称 | 平台 | 特点 | 开源地址 |
| :--- | :--- | :--- | :--- |
| **qBittorrent-EE** | Windows/macOS/Linux | **强烈推荐**。增强版支持自动屏蔽吸血客户端，内置 Tracker 自动更新。 | [GitHub](https://github.com/c0re100/qBittorrent-Enhanced-Edition) |
| **qBittorrent** | Windows/macOS/Linux | 全球最流行的开源 BT 客户端，功能全面且稳定。 | [GitHub](https://github.com/qbittorrent/qBittorrent) |
| **LibreTorrent** | **Android** | **移动端首选**。完全开源、零广告、功能强大的安卓下载器。 | [GitHub](https://github.com/proninyaroslav/libretorrent) |
| **Motrix** | Windows/macOS/Linux | 极简高颜值，支持 BT、磁力、HTTP、FTP 等全能下载。 | [GitHub](https://github.com/agalwood/Motrix) |
| **Transmission** | macOS/Linux/Docker | 极度轻量，资源占用极低，适合 NAS 或服务器使用。 | [GitHub](https://github.com/transmission/transmission) |

## 📄 开源协议
本项目基于 [MIT License](LICENSE) 协议开源。

## 💬 补充说明
* 本项目使用 **Gemini** 辅助创作。
* 仅供技术交流与学习使用，不进行任何商业用途。