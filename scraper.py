#!/usr/bin/env python3
"""Fetch the public 408 question-wall catalog without crossing access gates.

This crawler intentionally limits itself to the same catalog metadata exposed on
the anonymous wall. It never calls the gated single-question endpoint.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urljoin, urlparse
from urllib.robotparser import RobotFileParser

from scrapling.fetchers import FetcherSession


DEFAULT_BASE_URL = "https://408.luoyanedu.com"
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "app" / "data" / "catalog.json"
USER_AGENT = "408-public-catalog-mirror/1.0 (noncommercial; contact the operator before redistribution)"
PUBLIC_ENDPOINTS = (
    "/zhenti/front/paper/groups",
    "/zhenti/front/tree",
    "/zhenti/front/wall",
)
GATED_ENDPOINT = "/zhenti/front/timu"


class CrawlError(RuntimeError):
    """Raised when a remote response is unsafe or malformed."""


def normalize_preview(value: str | None) -> str:
    """Turn the public wall's HTML-escaped preview into readable plain text."""
    if not value:
        return ""
    text = unescape(value).replace("\xa0", " ").replace("\r", "\n")
    lines: list[str] = []
    for line in text.splitlines():
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def clean_topic(node: dict[str, Any]) -> dict[str, Any]:
    """Keep only public, presentation-oriented fields from a topic node."""
    return {
        "id": str(node.get("id", "")),
        "name": str(node.get("name", "")),
        "level": int(node.get("level") or 0),
        "question_count": int(node.get("tiMuNum") or 0),
        "children": [clean_topic(child) for child in node.get("children") or []],
    }


def build_topic_paths(topics: list[dict[str, Any]]) -> dict[str, list[dict[str, str]]]:
    paths: dict[str, list[dict[str, str]]] = {}

    def visit(node: dict[str, Any], parents: list[dict[str, str]]) -> None:
        item = {"id": str(node.get("id", "")), "name": str(node.get("name", ""))}
        current = [*parents, item]
        paths[item["id"]] = current
        for child in node.get("children") or []:
            visit(child, current)

    for topic in topics:
        visit(topic, [])
    return paths


def make_catalog(
    *,
    base_url: str,
    group: dict[str, Any],
    tree: list[dict[str, Any]],
    wall: dict[str, Any],
    robots_status: int,
) -> dict[str, Any]:
    topics = [clean_topic(node) for node in tree]
    topic_paths = build_topic_paths(topics)
    questions: list[dict[str, Any]] = []

    for column in wall.get("columns") or []:
        year = int(column.get("year") or 0)
        for item in column.get("timuList") or []:
            category_id = str(item.get("typeId", ""))
            path = topic_paths.get(category_id, [])
            questions.append(
                {
                    "id": str(item.get("tiMuId", "")),
                    "category_id": category_id,
                    "topic_path": path,
                    "topic_ids": [part["id"] for part in path],
                    "year": year,
                    "index": int(item.get("zhenIndex") or 0),
                    "difficulty": int(item.get("zhenDiff") or 0),
                    "score": float(item.get("zhenScore") or 0),
                    "question_type": int(item.get("tiMuType") or 0),
                    "preview": normalize_preview(item.get("titleText")),
                }
            )

    questions.sort(key=lambda item: (-item["year"], item["index"], item["id"]))
    years = sorted({item["year"] for item in questions if item["year"]}, reverse=True)
    topic_leaf_count = sum(1 for path in topic_paths.values() if path and len(path) >= 3)

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "name": "珞研教育真题墙公开目录",
            "url": urljoin(base_url.rstrip("/") + "/", "zt/index/index.html"),
            "base_url": base_url.rstrip("/"),
            "robots_status": robots_status,
        },
        "scope": {
            "kind": "public_catalog_only",
            "description": "仅包含匿名真题墙公开展示的考点、年份、分值、难度和题干预览。",
            "excluded": ["选项", "正确答案", "解析", "笔记", "用户数据"],
            "gated_endpoint_called": False,
        },
        "group": {"id": str(group.get("id", "")), "name": str(group.get("name", ""))},
        "stats": {
            "question_count": len(questions),
            "year_count": len(years),
            "years": years,
            "topic_leaf_count": topic_leaf_count,
        },
        "topics": topics,
        "questions": questions,
    }


class PublicCatalogCrawler:
    def __init__(self, base_url: str, delay: float) -> None:
        parsed = urlparse(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("base_url 必须是有效的 http(s) 地址")
        self.base_url = base_url.rstrip("/")
        self.delay = max(delay, 0.5)
        self._last_request_at = 0.0
        self.session = FetcherSession(
            impersonate="chrome",
            stealthy_headers=True,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/plain,*/*"},
            timeout=30,
            retries=2,
            retry_delay=2,
            follow_redirects="safe",
        )
        self.client: Any | None = None

    def __enter__(self) -> "PublicCatalogCrawler":
        # FetcherSession is a factory-like context manager in Scrapling 0.4.x;
        # its __enter__ return value is the object that owns get()/post().
        self.client = self.session.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        try:
            self.session.__exit__(exc_type, exc, traceback)
        finally:
            self.client = None

    def _wait(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if self._last_request_at and elapsed < self.delay:
            time.sleep(self.delay - elapsed)

    def _get(self, path: str, params: dict[str, str] | None = None):
        if self.client is None:
            raise CrawlError("Scrapling 会话尚未启动")
        self._wait()
        query = f"?{urlencode(params)}" if params else ""
        response = self.client.get(f"{self.base_url}{path}{query}")
        self._last_request_at = time.monotonic()
        return response

    def check_robots(self) -> int:
        response = self._get("/robots.txt")
        status = int(response.status)
        if status == 404:
            return status
        if status != 200:
            raise CrawlError(f"无法可靠读取 robots.txt（HTTP {status}），已保守停止")

        robots = RobotFileParser()
        robots.set_url(f"{self.base_url}/robots.txt")
        robots.parse(response.body.decode("utf-8", "replace").splitlines())
        for endpoint in PUBLIC_ENDPOINTS:
            if not robots.can_fetch(USER_AGENT, endpoint):
                raise CrawlError(f"robots.txt 不允许抓取：{endpoint}")
        return status

    def get_json(self, path: str, params: dict[str, str] | None = None) -> Any:
        if path == GATED_ENDPOINT or path.startswith(GATED_ENDPOINT + "/"):
            raise CrawlError("拒绝调用受前端登录/邀请码保护的单题接口")
        if path not in PUBLIC_ENDPOINTS:
            raise CrawlError(f"端点不在公开目录白名单中：{path}")

        response = self._get(path, params)
        if int(response.status) != 200:
            raise CrawlError(f"{path} 返回 HTTP {response.status}")
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CrawlError(f"{path} 未返回有效 JSON") from exc
        if payload.get("code") != 0:
            raise CrawlError(f"{path} 返回业务错误：{payload.get('msg') or payload.get('code')}")
        return payload.get("data")

    def crawl(self, group_id: str | None = None) -> dict[str, Any]:
        robots_status = self.check_robots()
        groups = self.get_json("/zhenti/front/paper/groups") or []
        if not groups:
            raise CrawlError("公开接口没有返回题库分组")

        group = next((item for item in groups if str(item.get("id")) == group_id), None)
        if group_id and not group:
            raise CrawlError(f"未找到题库分组：{group_id}")
        group = group or groups[0]
        selected_id = str(group.get("id", ""))

        tree = self.get_json("/zhenti/front/tree", {"tiku1Id": selected_id}) or []
        wall = self.get_json("/zhenti/front/wall", {"tiku1Id": selected_id}) or {}
        return make_catalog(
            base_url=self.base_url,
            group=group,
            tree=tree,
            wall=wall,
            robots_status=robots_status,
        )


def write_catalog(catalog: dict[str, Any], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(output)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="抓取匿名可见的 408 真题墙公共目录")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--group-id", help="指定公开题库分组 ID；默认取第一个")
    parser.add_argument("--delay", type=float, default=1.25, help="两次请求间隔秒数（最小 0.5）")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with PublicCatalogCrawler(args.base_url, args.delay) as crawler:
            catalog = crawler.crawl(args.group_id)
        write_catalog(catalog, args.output.resolve())
    except (CrawlError, OSError, ValueError) as exc:
        print(f"抓取失败：{exc}")
        return 1

    stats = catalog["stats"]
    print(
        f"已写入 {args.output.resolve()}：{stats['question_count']} 条公开预览，"
        f"{stats['year_count']} 个年份，{stats['topic_leaf_count']} 个细分考点。"
    )
    print("权限边界：未调用单题接口，未抓取选项、答案、解析、笔记或用户数据。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
