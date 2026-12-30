#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""并发聚合公共 Tracker；每轮按源、主机和 URL 去重，分组保护旧文件。"""

import argparse
import logging
import os
import random
import re
import socket
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from ipaddress import ip_address
from typing import Dict, List, NamedTuple, Optional, Set, Tuple
from urllib.parse import urlsplit

try:
    import urllib3
except ImportError as e:  # pragma: no cover
    raise SystemExit("缺少依赖 urllib3，请运行: python -m pip install -r requirements.txt") from e

# --- 配置 ---

# 重试配置
MAX_RETRIES = 3
RETRY_BASE_DELAY = 2.0          # 指数退避基数（秒），实际延迟 = 基数 * 2^(n-1) + 抖动
FETCH_TIMEOUT = urllib3.Timeout(connect=5, read=15)
PROBE_TIMEOUT = urllib3.Timeout(connect=3, read=5)
MAX_SOURCE_BYTES = 256 * 1024
MAX_SOURCE_TRACKERS = 1024

NGOSANG_RAW = "https://raw.githubusercontent.com/ngosang/trackerslist/master/"
MIRRORS = {
    NGOSANG_RAW + filename: "https://cdn.jsdelivr.net/gh/ngosang/trackerslist@master/" + filename
    for filename in ("trackers_best.txt", "trackers_all.txt")
}

STABLE_URLS = [
    "https://newtrackon.com/api/stable",
    "https://newtrackon.co.nz/api/stable",
    "https://tracker.evilbit.de/api/list",
]
BEST_TRACKER_URLS = [
    NGOSANG_RAW + "trackers_best.txt",
    "https://cf.trackerslist.com/best.txt",
    *STABLE_URLS,
]

ALL_TRACKER_URLS = [
    NGOSANG_RAW + "trackers_all.txt",
    "https://cf.trackerslist.com/all.txt",
    "https://trackers.run/s/wp_up_hp_hs_v4_v6.txt",
    *STABLE_URLS,
]

BEST_OUTPUT_FILE = "tracker.txt"
ALL_OUTPUT_FILE = "all_trackers.txt"


class TrackerGroup(NamedTuple):
    """一组 Tracker 的全部定义；加一组 = 加一行数据，不改逻辑。"""

    name: str
    urls: List[str]
    output_file: str


GROUPS: List[TrackerGroup] = [
    TrackerGroup("BEST", BEST_TRACKER_URLS, BEST_OUTPUT_FILE),
    TrackerGroup("ALL", ALL_TRACKER_URLS, ALL_OUTPUT_FILE),
]

HEADERS = {"User-Agent": "auto-trackers-fetcher/3", "Accept-Encoding": "identity"}
logger = logging.getLogger("tracker-fetcher")

# --- Tracker 文本解析与规范化 ---

LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def public_ip(address: str) -> bool:
    ip = ip_address(address)
    if ip.version == 6:
        if ip.is_site_local or ip.ipv4_mapped or ip.sixtofour or ip.teredo:
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


class Tracker(NamedTuple):
    """一条 tracker：协议、主机、规范化 URL。解析是确定性的，相等即同一条。"""

    scheme: str
    host: str
    url: str


def parse_tracker(line: str) -> Optional[Tracker]:
    """只收公共 announce 地址；即使跳过质检也不发布凭据、内网 IP 或畸形地址。"""
    line = line.strip()
    if not line or not line.isascii() or not line.isprintable() or any(c in line for c in " @?#%\\"):
        return None
    try:
        parsed = urlsplit(line)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        return None
    if not host or parsed.scheme not in ("udp", "http", "https"):
        return None
    if port == 0 or (parsed.scheme == "udp" and port is None):
        return None
    path = parsed.path.rstrip("/")
    if path not in ("/announce", "/announce.php"):
        return None
    try:
        if not public_ip(host):
            return None
    except ValueError:
        if len(host) > 253 or not all(LABEL.fullmatch(label) for label in host.split(".")):
            return None
        # 拒绝系统解析器可能当作 IPv4 的十进制、八进制、十六进制简写。
        if re.fullmatch(r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*", host):
            return None
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".home.arpa")):
            return None
    authority = "[%s]" % host if ":" in host else host
    if port is not None:
        authority += ":%d" % port
    if parsed.netloc.lower() != authority:
        return None
    return Tracker(parsed.scheme, host, parsed._replace(netloc=authority, path=path).geturl())


def parse_tracker_lines(text: str) -> Set[Tracker]:
    """解析文本中的 Tracker 行：跳过空行/注释行，并做规范化去重。"""
    trackers: Set[Tracker] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tracker = parse_tracker(line)
        if tracker:
            trackers.add(tracker)
    return trackers


# --- 质检策略 ---

def retry_delay(attempt: int) -> float:
    """第 attempt 次失败后的等待秒数：指数退避 + 抖动。"""
    return RETRY_BASE_DELAY * (2 ** (attempt - 1)) + random.uniform(0, 1)


def verdict_for(status: Optional[int]) -> bool:
    """无种子参数时 400/403 也表示端点有响应；不接受跳转。"""
    return status is not None and (200 <= status < 300 or status in (400, 403))


# --- 拉取 ---

def _read_source(response: urllib3.HTTPResponse) -> Set[Tracker]:
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ValueError("源返回了不支持的压缩内容")
    data = response.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("源超过 %d 字节" % MAX_SOURCE_BYTES)
    trackers = parse_tracker_lines(data.decode("utf-8-sig"))
    if not trackers or len(trackers) > MAX_SOURCE_TRACKERS:
        raise ValueError("源条目数异常 (%d)" % len(trackers))
    return trackers


def fetch_trackers_from_url(url: str, pool: urllib3.PoolManager) -> Set[Tracker]:
    """主源失败立即切换到预设镜像，两者共用同一个尝试次数上限。"""
    for attempt in range(1, MAX_RETRIES + 1):
        if urlsplit(url).scheme != "https":
            logger.error("源必须使用 HTTPS: %s", url)
            return set()
        try:
            with pool.request("GET", url, headers=HEADERS, timeout=FETCH_TIMEOUT, retries=False,
                              redirect=False, preload_content=False, decode_content=False) as response:
                status = response.status
                if status == 200:
                    trackers = _read_source(response)
                    logger.info("[拉取成功] %s -> %d 条", url, len(trackers))
                    return trackers
                reason = "HTTP %d" % status
                retryable = status == 429 or status >= 500
        except (ValueError, urllib3.exceptions.SSLError) as exc:
            reason, retryable = str(exc), False
        except (urllib3.exceptions.HTTPError, OSError) as exc:
            reason, retryable = str(exc), True
        if attempt == MAX_RETRIES:
            break
        if url in MIRRORS:
            logger.warning("[切换备用源] %s -> %s；改用 %s", url, reason, MIRRORS[url])
            url = MIRRORS[url]
            continue
        if not retryable:
            break
        delay = retry_delay(attempt)
        logger.warning("[重试 %d/%d] %s -> %s（%.1f 秒后重试）", attempt, MAX_RETRIES, url, reason, delay)
        time.sleep(delay)
    logger.error("[拉取失败] %s -> %s", url, reason)
    return set()


def fetch_all_trackers(groups: List[TrackerGroup]) -> Dict[str, Set[Tracker]]:
    """一轮只提交一次同一源的拉取任务，包括重试耗尽的源。"""
    urls = {url for group in groups for url in group.urls}
    results = {group.name: set() for group in groups}
    if not urls:
        return results
    with urllib3.PoolManager(maxsize=2) as pool, ThreadPoolExecutor(max_workers=min(len(urls), 10)) as executor:
        futures = {executor.submit(fetch_trackers_from_url, url, pool): url for url in urls}
        for future in as_completed(futures):
            trackers = future.result()
            for group in groups:
                if futures[future] in group.urls:
                    results[group.name].update(trackers)
    return results


# --- 有效性质检 ---

def resolve_global(hostname: str) -> List[str]:
    """拒绝混有非公网 IP 的主机。保留系统地址顺序，连接时不再解析域名。"""
    try:
        infos = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
        addresses = list(dict.fromkeys(info[4][0] for info in infos))
        for ip in addresses:
            if not public_ip(ip):
                logger.debug("过滤 %s: DNS 返回非公网地址 %s", hostname, ip)
                return []
        return addresses
    except (OSError, ValueError) as exc:
        logger.debug("无法解析 %s: %s", hostname, exc)
    return []


def probe_http_tracker(tracker: Tracker, addresses: List[str]) -> Optional[int]:
    """固定连接到已检查的 IP，保留原始 Host、TLS SNI 与证书校验。只读响应头。"""
    parsed = urlsplit(tracker.url)
    headers = dict(HEADERS, Host=parsed.netloc)
    for address in addresses[:2]:
        if tracker.scheme == "https":
            pool = urllib3.HTTPSConnectionPool(address, parsed.port, server_hostname=tracker.host,
                                               assert_hostname=tracker.host, cert_reqs="CERT_REQUIRED")
        else:
            pool = urllib3.HTTPConnectionPool(address, parsed.port)
        try:
            with pool, pool.request("GET", parsed.path, headers=headers, timeout=PROBE_TIMEOUT,
                                    preload_content=False, retries=False, redirect=False) as response:
                return response.status
        except (urllib3.exceptions.HTTPError, OSError) as exc:
            logger.debug("探测失败 %s: %s", tracker.host, exc)
    return None


def filter_valid_trackers(trackers: Set[Tracker], max_workers: int = 20) -> Set[Tracker]:
    """同一主机只查一次 DNS，同一 URL 只做一次质检。"""
    if not trackers:
        return set()
    by_host: Dict[str, List[Tracker]] = {}
    for tracker in trackers:
        by_host.setdefault(tracker.host, []).append(tracker)
    valid: Set[Tracker] = set()
    unprobed = 0
    dns_rejected = 0
    with ThreadPoolExecutor(max_workers=min(max_workers, len(trackers))) as executor:
        dns = {executor.submit(resolve_global, host): host for host in by_host}
        probes = {}
        for future in as_completed(dns):
            addresses = future.result()
            if not addresses:
                dns_rejected += 1
                continue
            for tracker in by_host[dns[future]]:
                if tracker.scheme == "udp":
                    valid.add(tracker)
                    unprobed += 1
                else:
                    probes[executor.submit(probe_http_tracker, tracker, addresses)] = tracker
        for future in as_completed(probes):
            tracker = probes[future]
            status = future.result()
            if verdict_for(status):
                valid.add(tracker)
            else:
                logger.debug("过滤 %s: %s", tracker.url, status or "连接失败")
    if dns_rejected:
        logger.warning("%d/%d 个主机解析失败或含非公网地址；用 --log-level DEBUG 查看详情，"
                       "如大量返回 198.18.x.x 或 198.19.x.x，请检查代理的 Fake-IP 设置",
                       dns_rejected, len(by_host))
    logger.info("质检 %d 条，有效 %d 条（UDP 未探测 %d 条），过滤 %d 条",
                len(trackers), len(valid), unprobed, len(trackers) - len(valid))
    return valid


# --- 文件读写 ---

def read_old_trackers(file_path: str) -> Set[Tracker]:
    """读取旧 Tracker 文件。"""
    try:
        with open(file_path, "r", encoding="utf-8-sig") as f:
            return {t for t in (parse_tracker(line) for line in f) if t}
    except FileNotFoundError:
        return set()


def save_trackers(file_path: str, trackers: Set[Tracker]) -> bool:
    """原子写入 Tracker 文件（临时文件 + os.replace）；按 url 排序，与解析顺序无关。"""
    try:
        urls = sorted(t.url for t in trackers)
        content = "\n".join(urls) + ("\n" if urls else "")
        dir_path = os.path.dirname(os.path.abspath(file_path)) or "."
        fd, tmp_path = tempfile.mkstemp(prefix=".trackers-", suffix=".tmp", dir=dir_path)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(content)
            os.replace(tmp_path, file_path)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        logger.info("写入 %s 完成: %d 条", file_path, len(trackers))
        return True
    except (IOError, OSError) as e:
        logger.error("写入失败 %s: %s", file_path, e)
        return False


# --- 分组处理 ---

class UpdatePlan(NamedTuple):
    """写盘判断的结果：一次算清，让调用方只剩「落日志 + 落盘」。"""

    write: bool  # 是否写文件
    ok: bool  # 是否算成功（决定退出码）；write 为真时必为真
    logs: Tuple[Tuple[int, str], ...]  # (logging 级别, 文案)，按序落


def plan_update(
    raw_trackers: Set[Tracker],
    valid_trackers: Set[Tracker],
    old_trackers: Set[Tracker],
    dry_run: bool,
) -> UpdatePlan:
    """决定这一组写不写、算不算成功（纯函数：不联网、不碰磁盘、不记日志）。

    调用方把 plan.logs 落成日志、按 plan.write 落盘即可。不变量：write 为真时 ok 必为真。
    """
    if not raw_trackers:
        return UpdatePlan(False, False, ((logging.ERROR, "未获取到任何数据，保留旧文件不变"),))
    if not valid_trackers:
        return UpdatePlan(False, False, ((logging.ERROR, "质检后无有效 Tracker，保留旧文件不变"),))

    logs: List[Tuple[int, str]] = []
    if old_trackers:
        added = valid_trackers - old_trackers
        removed = old_trackers - valid_trackers
        if added:
            logs.append((logging.INFO, "新增 %d 个 Tracker" % len(added)))
        if removed:
            logs.append((logging.INFO, "移除/失效 %d 个 Tracker" % len(removed)))
        if not added and not removed:
            logs.append((logging.INFO, "列表无变化，跳过写入"))
            return UpdatePlan(False, True, tuple(logs))
    else:
        logs.append((logging.INFO, "首次生成: %d 条" % len(valid_trackers)))

    if old_trackers and len(old_trackers) - len(valid_trackers) > max(5, len(old_trackers) // 5):
        logs.append((logging.ERROR, "有效数从 %d 骤降到 %d（超过 20%%），保留旧文件不变；请检查网络和源，或用 --output-dir 在新目录核对"
                                  % (len(old_trackers), len(valid_trackers))))
        return UpdatePlan(False, False, tuple(logs))

    if dry_run:
        logs.append((logging.INFO, "干跑模式（--dry-run），不写入文件"))
        return UpdatePlan(False, True, tuple(logs))

    return UpdatePlan(True, True, tuple(logs))


def process_tracker_group(
    name: str,
    output_file: str,
    raw_trackers: Set[Tracker],
    valid_trackers: Set[Tracker],
    dry_run: bool = False,
) -> bool:
    """按组比较和写入，读不出旧文件时绝不覆盖。"""
    logger.info("%s: 去重后 %d 条，生效 %d 条 -> %s", name, len(raw_trackers), len(valid_trackers), output_file)
    try:
        old = read_old_trackers(output_file)
    except (OSError, UnicodeError) as exc:
        logger.error("无法读取 %s，保留旧文件: %s", output_file, exc)
        return False
    plan = plan_update(raw_trackers, valid_trackers, old, dry_run)
    for level, text in plan.logs:
        logger.log(level, "%s %s", name, text)
    if not plan.write:
        return plan.ok
    return save_trackers(output_file, valid_trackers)


# --- 主入口 ---

def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Tracker 列表自动更新脚本：拉取 → 质检 → 增量对比 → 原子写入",
    )
    parser.add_argument("--group", type=str.lower, choices=[g.name.lower() for g in GROUPS],
                        help="只更新指定组（默认两组）")
    parser.add_argument("--list-sources", action="store_true", help="列出所选组的源并退出，不联网")
    parser.add_argument("--output-dir", default=".", help="输出目录（默认当前目录）")
    parser.add_argument("--no-validate", action="store_true", help="跳过有效性质检（仅合并去重）")
    parser.add_argument("--dry-run", action="store_true", help="干跑：拉取/质检但不写文件")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="日志级别（默认 INFO）")
    parser.add_argument("--max-workers", type=int, default=20, help="质检线程数上限（1-64，默认 20）")
    args = parser.parse_args(argv)
    if not 1 <= args.max_workers <= 64:
        parser.error("--max-workers 必须在 1 到 64 之间")
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=getattr(logging, args.log_level.upper()),
                        format="%(levelname)s: %(message)s")
    groups = [g for g in GROUPS if not args.group or args.group == g.name.lower()]
    if args.list_sources:
        for group in groups:
            print("%s -> %s" % (group.name, group.output_file))
            for url in group.urls:
                print("  " + url)
                if url in MIRRORS:
                    print("    备用: " + MIRRORS[url])
        return 0

    start = time.monotonic()
    try:
        if not args.dry_run:
            os.makedirs(args.output_dir, exist_ok=True)
        fetched = fetch_all_trackers(groups)
        if args.no_validate:
            logger.warning("跳过 DNS 和 HTTP 质检，域名可能指向内网或失效")
        else:
            valid = filter_valid_trackers(set().union(*fetched.values()), args.max_workers)
        ok = True
        for group in groups:
            raw = fetched[group.name]
            effective = raw if args.no_validate else raw & valid
            if not process_tracker_group(group.name, os.path.join(args.output_dir, group.output_file),
                                         raw, effective, args.dry_run):
                ok = False
        logger.info("更新%s，耗时 %.2f 秒", "成功" if ok else "失败", time.monotonic() - start)
        return 0 if ok else 1
    except OSError as exc:
        logger.error("更新失败: %s", exc)
        return 1
    except KeyboardInterrupt:
        logger.error("收到中断信号，退出")
        return 130


if __name__ == "__main__":
    sys.exit(main())
