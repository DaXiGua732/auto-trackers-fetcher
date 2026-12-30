# auto-trackers-fetcher

[English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · **日本語**

6 つのプロジェクトから BitTorrent の公開トラッカーを集め、重複を除いて接続先を確認し、2 種類のテキストファイルを作成します。GitHub Actions で毎時更新を試みます。**公開リストを使うだけなら Python は不要です。**

## クライアントでリストを使う

まずは **Best** をお試しください。URL からの自動更新に対応している場合は、以下の GitHub Raw のリンク先をコピーしてクライアントのトラッカー設定に貼り付けます。個別のアドレスしか登録できない場合は、リンクを開いて**ファイルの中身**を貼り付けてください。jsDelivr はキャッシュのため更新が遅れることがあります。

| リスト | GitHub Raw | jsDelivr |
| --- | --- | --- |
| Best · 普段使い向け | [tracker.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/tracker.txt) | [tracker.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/tracker.txt) |
| All · より多くの接続先を収録 | [all_trackers.txt](https://raw.githubusercontent.com/DaXiGua732/auto-trackers-fetcher/main/all_trackers.txt) | [all_trackers.txt](https://cdn.jsdelivr.net/gh/DaXiGua732/auto-trackers-fetcher@main/all_trackers.txt) |

トラッカーは、同じトレントを共有しているピアを見つける仕組みです。ファイル自体を配信するものではなく、数を増やしても高速化は保証されません。運営者には利用者の IP アドレスとトレントの識別子（info hash）が伝わるため、**プライベートトレントには公開トラッカーを追加しないでください。**

オープンソースのクライアントには [qBittorrent](https://github.com/qbittorrent/qBittorrent)、[qBittorrent Enhanced Edition](https://github.com/c0re100/qBittorrent-Enhanced-Edition)、[Transmission](https://github.com/transmission/transmission)、[Android 用 LibreTorrent](https://github.com/proninyaroslav/libretorrent)、[Motrix](https://github.com/agalwood/Motrix) などがあります。自動更新への対応は製品やバージョンによって異なります。

## 自分でリストを作成する

Python 3.8 以上が必要です。サポート期間内のバージョンを推奨します。リポジトリのディレクトリで以下を実行してください。旧版の `requests` から `urllib3` に変更されたため、更新時も依存パッケージをインストールし直してください。

**通信について:** スクリプトは取得元やトラッカーに直接接続します。`HTTP_PROXY`、`HTTPS_PROXY`、`.netrc` は自動では使用しません。プロキシ経由の通信が必須の場合は、公開リストをご利用ください。

```bash
python -m pip install -r requirements.txt
python auto-trackers-fetcher.py --lang ja --help

# 通信せずに Best の取得元を表示
python auto-trackers-fetcher.py --lang ja --group best --list-sources

# 変更を確認してから両方のリストを更新
python auto-trackers-fetcher.py --lang ja --dry-run
python auto-trackers-fetcher.py --lang ja

# All のみを別のディレクトリに保存
python auto-trackers-fetcher.py --lang ja --group all --max-workers 8 --output-dir ./lists
```

### 言語とオプション

`--lang` を指定しない場合は `LC_ALL`、`LC_MESSAGES`、`LANG`、システムのロケールの順に、最初に設定されている値を使います。`ja_JP.UTF-8` などの地域別設定にも対応します。未対応の言語では英語を使います。言語を切り替えても購読 URL や出力ファイルの内容は変わりません。

| オプション | 説明 |
| --- | --- |
| `--lang {en,zh,es,ja}` | 英語、簡体字中国語、スペイン語、日本語から選択 |
| `--group best` / `--group all` | 指定したリストのみを処理。既定は両方 |
| `--list-sources` | 通信せずにファイル名、取得元、ミラーを表示して終了 |
| `--output-dir DIR` | 現在のディレクトリの代わりに `DIR` に保存。必要に応じて作成 |
| `--dry-run` | 取得、確認、比較のみを行い、ファイルやディレクトリを作成しない |
| `--max-workers N` | 確認用スレッド数の上限。1～64、既定は 20 |
| `--log-level LEVEL` | `DEBUG`、`INFO`（既定）、`WARNING`、`ERROR` |
| `--no-validate` | URL の形式は確認し、DNS と HTTP の確認は省略。調査時に `--dry-run` と併用する場合のみ推奨 |
| `-h`、`--help` | ヘルプを表示 |

## 取得元と確認方法

2 つのリストで合計 8 個の取得元 URL を使用し、最大 10 件を並行して取得します。同じ取得元、ホスト名の名前解決、トラッカー URL の確認はそれぞれ 1 回の実行内で共有します。複数のプロジェクトが同じトラッカーを掲載することもあります。

| プロジェクト | Best | All |
| --- | --- | --- |
| [ngosang/trackerslist](https://github.com/ngosang/trackerslist) | `trackers_best.txt` | `trackers_all.txt` |
| [XIU2/TrackersListCollection](https://github.com/XIU2/TrackersListCollection) | `best.txt` | `all.txt` |
| [newTrackon](https://newtrackon.com/) | `/api/stable` | `/api/stable` |
| [newTrackon NZ](https://newtrackon.co.nz/list) · 稼働中、スコア 90 以上、掲載期間 7 日以上 | `/api/stable` | `/api/stable` |
| [evilbit](https://tracker.evilbit.de/lists) · 現在応答あり、監視期間 10 日以上、直近 30 日間の集計で稼働率 95% 以上 | `/api/list` | `/api/list` |
| [Trackers.Run](https://trackers.run/about/) · IPv4 と IPv6 を自動確認 | — | [UDP、HTTP、HTTPS](https://trackers.run/s/wp_up_hp_hs_v4_v6.txt) |

- **取得:** HTTPS のみを使用し、リダイレクトはたどりません。ngosang の GitHub Raw への接続に失敗した場合やリストが無効な場合は、該当する jsDelivr ミラーにすぐ切り替えます。ミラーを含めて最大 3 回まで試行します。一時的な通信エラー、429、5xx では再試行の間隔を延ばします。圧縮された応答、UTF-8 以外のデータ、空のリスト、256 KiB または重複除去後 1,024 件を超えるリストは破棄します。
- **URL:** `udp`、`http`、`https` の `/announce` と `/announce.php` のみを採用します。認証情報、クエリ、フラグメント、不正なポート、非公開 IP は除外します。UDP ではポートが必須です。スキームとホスト名を小文字にし、末尾のスラッシュと重複を取り除き、URL 順に並べます。
- **DNS:** すべての解決先が公開 IP である必要があります。**UDP はアドレスのみを確認し、ハンドシェイクは行いません。**
- **HTTP(S):** 確認済みの IP に接続し、元の Host ヘッダーと TLS 証明書のホスト名検証を維持します。トレント情報は送信せず、応答ヘッダーのみを読みます。2xx、400、403 は応答があることを示すだけで、実際の announce の成功や運営者の信頼性は保証しません。

## 更新できないとき

ファイルごとに既存リストと比較し、変更がある場合のみ一時ファイルを使って置き換えます。既存ファイルを読み込めない、結果が空、または件数が **20% を超えて減少し、かつ減少数が 5 件を超える** 場合は既存ファイルを保持します。取得元の一部に障害があっても更新できる場合があります。

件数が急減したら `python auto-trackers-fetcher.py --lang ja --dry-run --log-level DEBUG` を実行してください。多数の無関係なドメインが `198.18.x.x` や `198.19.x.x` に解決される場合は、プロキシの Fake-IP 設定を確認してください。公開 IP を返す DNS 環境で実行するか、公開リストを利用してください。`--output-dir` で別の保存先を指定して比較し、確認を省略して既存リストを上書きすることは避けてください。

終了コード: `0` 成功（試行、変更なし、取得元の表示を含む）、`1` 更新失敗またはファイル保護の作動、`2` 引数エラー、`130` 中断。

## 開発と自動更新

- 生成されたファイルではなく[スクリプト](auto-trackers-fetcher.py)を編集してください。`STABLE_URLS` は両方で共有する取得元、`BEST_TRACKER_URLS` と `ALL_TRACKER_URLS` は各グループの設定です。
- [オフラインテスト](test_auto_trackers.py)は `python -m unittest -v test_auto_trackers` で実行します。ファイル操作には一時ディレクトリを使用します。
- [GitHub Actions](.github/workflows/update-trackers.yml) は UTC の毎時 0 分に実行する設定です。**Actions → Auto Update Trackers → Run workflow** から手動でも実行できます。更新が正常に完了し、リストに変更があった場合のみコミットします。

[MIT ライセンス](LICENSE)。学習と技術交流を目的として、Gemini の支援を受けて作成されました。
