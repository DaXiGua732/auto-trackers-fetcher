#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线回归测试：python -m unittest -v test_auto_trackers。"""

import importlib.util
import io
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

_SPEC = importlib.util.spec_from_file_location(
    "auto_trackers_fetcher",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto-trackers-fetcher.py"),
)
tf = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tf)


def tracker(url):
    """测试里造一条 Tracker，口径与解析一致。"""
    parsed = tf.parse_tracker(url)
    assert parsed is not None, url
    return parsed


def trackers(*urls):
    return {tracker(url) for url in urls}


class LanguageTest(unittest.TestCase):
    def test_help_respects_explicit_language_even_after_help_flag(self):
        with mock.patch.dict(os.environ, {"LC_ALL": "zh_CN.UTF-8"}):
            for args, label in ((["--lang", "en"], "Options"), (["--lang=es"], "Opciones"),
                                (["--lang", "ja"], "オプション"), ([], "选项")):
                with self.subTest(args=args), redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as exit:
                    tf.main(["--help", *args])
                self.assertEqual(exit.exception.code, 0)
                self.assertIn(label, out.getvalue())
                self.assertIn("--lang", out.getvalue())

    def test_region_and_fallback_do_not_leak_between_runs(self):
        for locale, label in (("ja_JP.UTF-8", "ミラー"), ("es-MX", "Réplica"),
                              ("zh_CN", "备用"), ("fr_FR.UTF-8", "Mirror")):
            with mock.patch.dict(os.environ, {"LC_ALL": locale}), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(tf.main(["--group", "best", "--list-sources"]), 0)
                self.assertIn(label + ": https://cdn.jsdelivr.net/", out.getvalue())

    def test_invalid_arguments_are_actionable_in_selected_language(self):
        for args, hint in ((["--lang", "de"], "en, zh, es, ja"),
                           (["--lang", "es", "--group", "none"], "Elige entre"),
                           (["--lang", "ja", "--max-workers", "x"], "整数"),
                           (["--lang", "zh", "--max-workers", "0"], "整数")):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exit:
                tf.main(args)
            self.assertEqual(exit.exception.code, 2)
            self.assertIn(hint, err.getvalue())

    @mock.patch.object(tf.urllib3.PoolManager, "request", side_effect=lambda *a, **kw: response())
    def test_translated_worker_logs_do_not_change_tracker_files(self, request):
        for lang, fetched, saved in (("en", "Fetched", "Saved"), ("zh", "拉取成功", "写入"),
                                     ("es", "Descarga completada", "Archivo guardado"), ("ja", "取得完了", "保存")):
            with tempfile.TemporaryDirectory() as dest, self.assertLogs(tf.logger) as logs:
                self.assertEqual(tf.main(["--lang", lang, "--no-validate", "--output-dir", dest]), 0)
                self.assertIn(fetched, "\n".join(logs.output))
                self.assertIn(saved, "\n".join(logs.output))
                for name in ("tracker.txt", "all_trackers.txt"):
                    with open(os.path.join(dest, name), "rb") as f:
                        self.assertEqual(f.read(), b"udp://a.example:80/announce\n")

    def test_localized_messages_preserve_format_arguments(self):
        for key, translations in tf.MESSAGES.items():
            with self.subTest(key=key):
                self.assertEqual(len(translations), len(tf.LANGUAGES))
                formats = [re.findall(r"%[.0-9]*[sdf%]", text) for text in translations]
                for fmt in formats[1:]:
                    self.assertEqual(fmt, formats[0])


class ParseTest(unittest.TestCase):
    def test_parses_scheme_host_and_trailing_slash(self):
        self.assertEqual(
            tracker("  UDP://Tracker.OpenTrackr.ORG:1337/announce/  "),
            tf.Tracker("udp", "tracker.opentrackr.org", "udp://tracker.opentrackr.org:1337/announce"),
        )

    def test_rejects_untrackable_input(self):
        for bad in ("ftp://x.com/a", "tracker.example.com:6969/announce", "", "   ", "http://",
                    "wss://tracker.openwebtorrent.com:443/announce", "udp://example.com/announce",
                    "https://a.b:65536/announce", "http://a.b:bad/announce", "udp://a.b:0/announce",
                    "http://user:pw@a.b/announce", "http://a.b/announce?passkey=secret",
                    "http://a.b/secret/announce", "http://a.b/announce#fragment", "http://a.\tb/announce",
                    "http://localhost/announce", "http://127.1/announce", "http://0x7f000001/announce",
                    "http://10.1.1.1/announce", "http://224.0.0.1/announce", "http://[::1]/announce",
                    "http://[::ffff:127.0.0.1]/announce", "http://[fe80::1%25eth0]/announce"):
            self.assertIsNone(tf.parse_tracker(bad), bad)

    def test_public_ipv6_and_php_endpoint(self):
        self.assertEqual(tracker("https://[2606:4700:4700::1111]:443/announce.php").host,
                         "2606:4700:4700::1111")

    def test_skips_comments_and_dedupes(self):
        text = "# comment\n\nudp://A.B:1/announce\nudp://a.b:1/announce/\nftp://x/y\n"
        self.assertEqual(tf.parse_tracker_lines(text), trackers("udp://a.b:1/announce"))


class PolicyTest(unittest.TestCase):
    """质检判定是纯规则：不联网、不睡、不发请求。"""

    def test_retry_delay_is_exponential_with_jitter(self):
        self.assertTrue(2.0 <= tf.retry_delay(1) < 3.0)
        self.assertTrue(4.0 <= tf.retry_delay(2) < 5.0)

    def test_verdict_for_status(self):
        for status in (None, 301, 404, 410, 429, 500):
            self.assertFalse(tf.verdict_for(status), status)
        for status in (200, 204, 400, 403):
            self.assertTrue(tf.verdict_for(status), status)


def response(status=200, data=b"udp://a.example:80/announce\n", headers=None):
    return tf.urllib3.HTTPResponse(body=io.BytesIO(data), status=status,
                                  headers=headers, preload_content=False)


class FetchTest(unittest.TestCase):
    def test_raw_success_does_not_request_mirror(self):
        pool = mock.Mock()
        pool.request.side_effect = [response()]
        url = "https://raw.githubusercontent.com/ngosang/trackerslist/master/trackers_best.txt"
        self.assertEqual(tf.fetch_trackers_from_url(url, pool), trackers("udp://a.example:80/announce"))
        self.assertEqual(pool.request.call_args.args[1], url)

    @mock.patch.object(tf.time, "sleep")
    def test_raw_failure_uses_matching_mirror_without_waiting(self, sleep):
        for name, failure in (("best", ConnectionResetError(10054, "reset")),
                              ("all", response(503)), ("best", response(data=b"not a feed"))):
            with self.subTest(name=name, failure=failure):
                raw = "https://raw.githubusercontent.com/ngosang/trackerslist/master/trackers_%s.txt" % name
                cdn = "https://cdn.jsdelivr.net/gh/ngosang/trackerslist@master/trackers_%s.txt" % name
                pool = mock.Mock()
                pool.request.side_effect = [failure, response()]
                self.assertEqual(tf.fetch_trackers_from_url(raw, pool), trackers("udp://a.example:80/announce"))
                self.assertEqual([call.args[1] for call in pool.request.call_args_list], [raw, cdn])
        sleep.assert_not_called()

    @mock.patch.object(tf.time, "sleep")
    def test_mirror_shares_attempt_limit_and_rejects_invalid_content(self, sleep):
        raw = "https://raw.githubusercontent.com/ngosang/trackerslist/master/trackers_all.txt"
        pool = mock.Mock()
        pool.request.side_effect = [response(502), response(429), response(503)]
        self.assertEqual(tf.fetch_trackers_from_url(raw, pool), set())
        sleep.assert_called_once()
        pool.request.side_effect = [response(404), response(data=b"udp://a.example:80/announce\n\xff")]
        self.assertEqual(tf.fetch_trackers_from_url(raw, pool), set())

    @mock.patch.object(tf.time, "sleep")
    def test_transient_errors_retry_but_redirects_and_404_do_not(self, sleep):
        pool = mock.Mock()
        pool.request.side_effect = [response(429), response(503), response(), response(302), response(404)]
        url = "https://feed.example/list"
        self.assertEqual(tf.fetch_trackers_from_url(url, pool), trackers("udp://a.example:80/announce"))
        self.assertEqual(tf.fetch_trackers_from_url(url, pool), set())
        self.assertEqual(tf.fetch_trackers_from_url(url, pool), set())
        self.assertEqual(sleep.call_count, 2)

    def test_bad_or_oversized_feed_cannot_publish_partial_results(self):
        pool = mock.Mock()
        prefix = b"udp://a.example:80/announce\n"
        many = b"".join(b"udp://t%d.example:80/announce\n" % n for n in range(1025))
        for bad in (response(data=prefix + b"\xff"), response(data=many),
                    response(data=prefix + b" " * tf.MAX_SOURCE_BYTES),
                    response(headers={"Content-Encoding": "gzip"})):
            pool.request.return_value = bad
            self.assertEqual(tf.fetch_trackers_from_url("https://feed.example/list", pool), set())

    @mock.patch.object(tf.urllib3.PoolManager, "request")
    def test_shared_source_is_one_snapshot_per_run(self, request):
        groups = [tf.TrackerGroup(name, ["https://feed.example/list"], name) for name in ("A", "B")]
        request.side_effect = [response(), response(data=b"udp://b.example:80/announce\n")]
        for host in ("a", "b"):
            expected = trackers("udp://%s.example:80/announce" % host)
            self.assertEqual(tf.fetch_all_trackers(groups), {"A": expected, "B": expected})


class VerdictTest(unittest.TestCase):
    @mock.patch.object(tf.socket, "getaddrinfo")
    def test_mixed_dns_never_connects_or_publishes_udp(self, dns):
        dns.return_value = [(2, 1, 6, "", (ip, 0)) for ip in ("1.1.1.1", "192.168.0.1")]
        entries = trackers("udp://a.example:80/announce", "http://a.example/announce")
        with mock.patch.object(tf.urllib3.HTTPConnectionPool, "request") as request:
            self.assertEqual(tf.filter_valid_trackers(entries), set())
            request.assert_not_called()
        self.assertEqual(dns.call_count, 1)

    @mock.patch.object(tf.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("198.18.1.105", 0))])
    def test_proxy_address_is_filtered_and_explained(self, dns):
        with self.assertLogs(tf.logger, level="DEBUG") as logs:
            self.assertFalse(tf.filter_valid_trackers(trackers("udp://a.example:80/announce")))
        self.assertIn("198.18.1.105", "\n".join(logs.output))
        self.assertIn("Fake-IP", "\n".join(logs.output))

    @mock.patch.object(tf.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("1.1.1.1", 0))])
    def test_https_pins_public_ip_and_keeps_tls_identity_without_following_redirects(self, dns):
        udp = "udp://a.example:80/announce"
        entries = trackers(udp, "https://a.example:8443/announce")
        with mock.patch.object(tf.urllib3.HTTPSConnectionPool, "urlopen", autospec=True,
                               return_value=response(302, headers={"Location": "http://localhost/"})) as send:
            self.assertEqual(tf.filter_valid_trackers(entries), trackers(udp))
        pool = send.call_args.args[0]
        self.assertEqual((pool.host, pool.port, pool.assert_hostname), ("1.1.1.1", 8443, "a.example"))
        self.assertEqual(send.call_args.kwargs["headers"]["Host"], "a.example:8443")
        self.assertFalse(send.call_args.kwargs["redirect"])


class PlanTest(unittest.TestCase):
    """写盘策略是纯函数：所有分支都在这里断言，不需要 mock，也不需要临时目录。"""

    OLD = trackers(*["udp://t%d:1/announce" % i for i in range(20)])

    @mock.patch.object(tf, "_language", tf.LANGUAGES.index("zh"))
    def test_every_write_decision_without_io(self):
        cases = [
            # 场景, raw, valid, old, dry_run, 期望 write, 期望 ok, 日志里该有的字样
            ("拉取为空", set(), set(), self.OLD, False, False, False, "未获取到任何数据"),
            ("质检全灭", trackers("udp://x:1/announce"), set(), self.OLD, False, False, False, "质检后无有效"),
            ("首次生成", trackers("udp://x:1/announce"), trackers("udp://x:1/announce"), set(), False, True, True, "首次生成"),
            ("无变化", self.OLD, self.OLD, self.OLD, False, False, True, "列表无变化"),
            ("少量失效", self.OLD, trackers(*["udp://t%d:1/announce" % i for i in range(1, 20)]), self.OLD, False, True, True, "移除/失效 1"),
            ("骤降", self.OLD, trackers(*["udp://t%d:1/announce" % i for i in range(5)]), self.OLD, False, False, False, "骤降"),
            ("干跑", trackers("udp://x:1/announce"), trackers("udp://x:1/announce"), set(), True, False, True, "干跑模式"),
        ]
        for label, raw, valid, old, dry_run, want_write, want_ok, text in cases:
            with self.subTest(label):
                plan = tf.plan_update(raw, valid, old, dry_run)
                self.assertEqual((plan.write, plan.ok), (want_write, want_ok))
                self.assertIn(text, " ".join(t for _, t in plan.logs))


class FileTest(unittest.TestCase):
    def test_save_is_sorted_by_url_lf_and_leaves_no_temp_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "trackers.txt")
            self.assertTrue(tf.save_trackers(path, trackers("udp://b:1/announce", "udp://a:1/announce")))
            with open(path, "rb") as f:
                self.assertEqual(f.read(), b"udp://a:1/announce\nudp://b:1/announce\n")
            self.assertEqual(os.listdir(d), ["trackers.txt"])

    def test_old_file_is_read_parsed(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "trackers.txt")
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write("UDP://A.B:1/announce/\n# 手写的注释\n")
            self.assertEqual(tf.read_old_trackers(path), trackers("udp://a.b:1/announce"))


class GroupTest(unittest.TestCase):
    """组流水线的接线：plan 说不写，旧文件就必须原样不动。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.path = os.path.join(self.dir, "trackers.txt")
        self.old = ["udp://t%d:1/announce" % i for i in range(20)]
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(line + "\n" for line in self.old))

    def _content(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def _old_lines(self):
        return "".join(line + "\n" for line in self.old)

    def test_empty_fetch_keeps_old_file(self):
        self.assertFalse(tf.process_tracker_group("T", self.path, set(), set()))
        self.assertEqual(self._content(), self._old_lines())

    def test_big_drop_keeps_old_file(self):
        keep = trackers(*self.old[:5])
        self.assertFalse(tf.process_tracker_group("T", self.path, keep, keep))
        self.assertEqual(self._content(), self._old_lines())

    def test_all_invalid_keeps_old_file(self):
        self.assertFalse(tf.process_tracker_group("T", self.path, trackers(*self.old), set()))
        self.assertEqual(self._content(), self._old_lines())

    def test_unreadable_old_file_is_not_treated_as_empty(self):
        with open(self.path, "wb") as f:
            f.write(b"\xff")
        entries = trackers(*self.old)
        self.assertFalse(tf.process_tracker_group("T", self.path, entries, entries))
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"\xff")

    def test_small_drop_is_written(self):
        keep = trackers(*self.old[1:])
        self.assertTrue(tf.process_tracker_group("T", self.path, keep, keep))
        self.assertEqual(self._content(), "\n".join(sorted(t.url for t in keep)) + "\n")

    def test_write_failure_is_reported(self):
        missing = os.path.join(self.dir, "no-such-dir", "trackers.txt")
        entries = trackers("udp://new:1/announce")
        self.assertFalse(tf.process_tracker_group("T", missing, entries, entries))
        self.assertFalse(os.path.exists(os.path.dirname(missing)))

    @mock.patch.object(tf.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("1.1.1.1", 0))])
    def test_combined_validation_keeps_group_membership(self, dns):
        groups = [tf.TrackerGroup("BEST", ["https://example.org/best"], "best.txt"),
                  tf.TrackerGroup("ALL", ["https://example.org/all"], "all.txt")]

        def feed(method, url, **kwargs):
            port = 80 if url.endswith("best") else 81
            return response(data=b"udp://a.example:%d/announce\nhttp://a.example/announce\n" % port)

        with mock.patch.object(tf, "GROUPS", groups), \
                mock.patch.object(tf.urllib3.PoolManager, "request", side_effect=feed), \
                mock.patch.object(tf.urllib3.HTTPConnectionPool, "request", return_value=response()) as probe:
            self.assertEqual(tf.main(["--output-dir", self.dir]), 0)
        self.assertEqual(dns.call_count, 1)
        self.assertEqual(probe.call_count, 1)
        for filename, port in (("best.txt", 80), ("all.txt", 81)):
            self.assertEqual(tf.read_old_trackers(os.path.join(self.dir, filename)),
                             trackers("udp://a.example:%d/announce" % port, "http://a.example/announce"))

    @mock.patch.object(tf.urllib3.PoolManager, "request", side_effect=lambda *args, **kwargs: response())
    def test_group_selection_and_dry_run_do_not_touch_other_files(self, request):
        dest = os.path.join(self.dir, "lists")
        args = ["--group", "best", "--output-dir", dest, "--no-validate"]
        self.assertEqual(tf.main(args + ["--dry-run"]), 0)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(tf.main(args), 0)
        self.assertEqual(os.listdir(dest), ["tracker.txt"])
        self.assertEqual(tf.read_old_trackers(os.path.join(dest, "tracker.txt")), trackers("udp://a.example:80/announce"))


if __name__ == "__main__":
    unittest.main()