#!/usr/bin/env python3
"""站点自检：构建期 / 上线前门禁。纯标准库，无依赖。

分两段：
  【源】config 完整性、片段接入、**不得硬编码公司信息**（这是"模块化"的保证）
  【产物】死链、SEO、体积、位图、外链资源、sitemap、JSON-LD、残留占位

用法：
    python3 工具/构建.py && python3 工具/自检.py
    python3 工具/自检.py --上线      # 上线前：备案号仍是示例值即失败
退出码：0 通过；1 有阻断项。

检查项：
    01 源文件与 config.ini 必填项
    02 源里不得硬编码 公司名/备案号/邮箱/所在地（必须走占位符）
    03 源页面接入片段标记
    04 产物存在且关键文件齐全
    05 页面基础（lang / viewport / title / description / canonical / h1 / skip link）
    06 站内死链
    07 零外部请求
    08 位图禁令
    08b 源码/文档禁令（产物不得含 .md/.py/.ini/点文件）
    09 体积预算（单页 gzip / 单文件 / 首页首访）
    10 sitemap 与页面数一致
    11 结构化数据（JSON-LD）可解析
    12 产物无残留 {{占位}}
    13 上线检查（备案号示例值）+ 快照新鲜度
    14 0.5.0 关键数字一致性（版本/快照/关键口径在 数据/版本.json 与页面一致）
    15 首屏锚点（规则 15：山东|济宁、验收|结果|交付、场景|30天 必须同时命中）
"""
from __future__ import annotations

import configparser
import gzip
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "出"

阻断: list[str] = []
提醒: list[str] = []

位图后缀 = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp", ".ico", ".tiff"}

源必需 = [
    "config.ini",
    "工具/构建.py",
    "工具/同步片段.py",
    "工具/部署.py",
    "模板/片段-头.html",
    "模板/片段-头-ai.html",
    "模板/片段-脚.html",
    "模板/片段-脚-ai.html",
    "数据/版本.json",
    "deploy/nginx-quye.conf",
    "deploy/quye-headers.conf",
]
产物必需 = [
    "index.html",
    "projects.html",
    "fde.html",
"projects/hive.html",
    "projects/hiveteam.html",
    "projects/light.html",
    "projects/lightharness.html",
    "projects/lightmem.html",
    "case.html",
    "updates.html",
    "solutions.html",
    "solutions/live.html",
    "solutions/video.html",
    "solutions/drama.html",
    "solutions/dev.html",
    "about.html",
    "contact.html",
    "404.html",
    "ai/index.html",
    "assets/site.css",
    "assets/site.js",
    "favicon.svg",
    "robots.txt",
    "sitemap.xml",
    "ai/robots.txt",
    "ai/sitemap.xml",
    "shandong.html",
    "data.html",
    "sd/index.html",
    "sd/partner.html",
    "sd/contact.html",
    "sd/sitemap.xml",
    "sd/robots.txt",
    "sd/404.html",
]

# 源里不该出现的硬编码：这些值都该来自 config.ini
硬编码规则 = [
    (re.compile(r"鲁ICP备[0-9]+号"), "备案号"),
    (re.compile(r"hello@[a-z0-9.-]+"), "邮箱"),
    (re.compile(r"济宁市?极快软件科技"), "公司全称"),
    (re.compile(r"山东 · 济宁"), "所在地"),
]


def 读配置() -> configparser.ConfigParser:
    配置 = configparser.ConfigParser(interpolation=None)
    配置.read(ROOT / "config.ini", encoding="utf-8")
    return 配置


def 载入门禁() -> dict:
    默认 = {"页面gzip上限KB": 16, "首页首访gzip上限KB": 20, "单文件上限KB": 40, "快照最长天数": 120}
    文件 = ROOT / "数据" / "版本.json"
    if not 文件.exists():
        阻断.append("缺 数据/版本.json（门禁阈值与项目版本）")
        return 默认
    try:
        限制 = dict(默认)
        限制.update(json.loads(文件.read_text(encoding="utf-8")).get("门禁", {}))
        return 限制
    except json.JSONDecodeError as e:
        阻断.append(f"数据/版本.json 不是合法 JSON：{e}")
        return 默认


def 源页面列表() -> list[Path]:
    return sorted(
        p for p in ROOT.rglob("*.html")
        if not ({"出", "deploy", "模板"} & set(p.parts))
    )


def 产物页面列表() -> list[Path]:
    return sorted(OUT.rglob("*.html")) if OUT.exists() else []


def 解析链接(url: str, 当前文件: Path) -> Path | None:
    url = url.strip()
    if not url or url.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url) or url.startswith("//"):
        return None
    路径 = url.split("#")[0].split("?")[0]
    if not 路径:
        return None
    基准 = OUT / 路径.lstrip("/") if 路径.startswith("/") else (当前文件.parent / 路径).resolve()
    if 路径.endswith("/"):
        return 基准 / "index.html"
    if 基准.suffix:
        return 基准
    for 候选 in (基准, 基准.with_suffix(".html"), 基准 / "index.html"):
        if 候选.exists():
            return 候选
    return 基准.with_suffix(".html")


def gzip大小(路径: Path) -> int:
    return len(gzip.compress(路径.read_bytes()))


def 关键数字一致性检查(配置: configparser.ConfigParser) -> None:
    """0.5.0 关键数字一致性守卫：版本、快照与关键口径在真源与页面之间必须一致。

    只增一致性检查，不改 数据/版本.json 里的门禁阈值；发现不一致记入 阻断。
    """
    版本文件 = ROOT / "数据" / "版本.json"
    if not 版本文件.exists():
        return
    try:
        数据 = json.loads(版本文件.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    问题: list[str] = []

    def 读(相对: str) -> str:
        路径 = ROOT / 相对
        return 路径.read_text(encoding="utf-8") if 路径.exists() else ""

    期望版本 = "0.5.0"
    期望快照 = "2026-12-31"
    站点版本 = 配置.get("站点", "版本", fallback="").strip()
    数据版本 = str(数据.get("站点版本", "")).strip()
    if 站点版本 != 期望版本:
        问题.append(f"config.ini [站点]版本={站点版本!r}，0.5.0 站点应保持 {期望版本}")
    if 数据版本 != 站点版本:
        问题.append(f"数据/版本.json 站点版本={数据版本!r} 与 config.ini [站点]版本={站点版本!r} 不一致")

    更新页 = 读("updates.html")
    if f"当前站点版本 {站点版本}" not in 更新页:
        问题.append(f"updates.html meta 描述未写当前站点版本 {站点版本}")
    if f'<span class="n">{站点版本}</span>' not in 更新页:
        问题.append(f"updates.html 版本记录缺 {站点版本} 条目")

    快照 = 配置.get("站点", "快照", fallback="").strip()
    数据快照 = str(数据.get("内容快照", "")).strip()
    if 快照 != 期望快照:
        问题.append(f"config.ini [站点]快照={快照!r}，0.5.0 快照应为 {期望快照}")
    if 数据快照 != 快照:
        问题.append(f"数据/版本.json 内容快照={数据快照!r} 与 config.ini [站点]快照={快照!r} 不一致")
    if 快照 and 快照 not in 更新页:
        问题.append(f"updates.html 未体现快照日期 {快照}")
    for 图 in ("sitemap.xml", "ai/sitemap.xml"):
        文本 = 读(图)
        lastmods = re.findall(r"<lastmod>([^<]+)</lastmod>", 文本)
        if not lastmods:
            问题.append(f"{图} 缺 <lastmod>（应与快照 {快照} 一致）")
        elif any(x.strip() != 快照 for x in lastmods):
            问题.append(f"{图} lastmod 与 config.ini 快照 {快照} 不一致：{'、'.join(sorted(set(lastmods)))}")

    项目 = 数据.get("项目", {})
    必需 = {
        "light": ["v0.4.6", "PyPI 上传待办"],
        "lightharness": ["0.7.1-rc1", "30/30", "built", "待办"],
        "hive": ["0.17.01", "init --fresh", "seed", "OpenI"],
        "hiveteam": ["0.8.1", "Demo Agent", "真实外部 agent"],
        "lightmem": ["v2.4.1", "0.2.1", "生产未启用", "31658 请求", "120-120 切换"],
        "beacon": ["1255 passed / 2 skipped / 0 failed", "85.09h/336h", "4/14 夜", "连续 6 夜", "真人外部试测待执行"],
        "liang": ["仅虚拟资金模拟", "不接真钱", "不荐股", "459 只 × 1934 交易日"],
    }
    for 项目名, 片段表 in 必需.items():
        条目 = 项目.get(项目名)
        if not isinstance(条目, dict):
            问题.append(f"数据/版本.json 缺项目 {项目名}")
            continue
        版本串 = str(条目.get("版本", ""))
        for 片段 in 片段表:
            if 片段 not in 版本串:
                问题.append(f"数据/版本.json 项目 {项目名} 版本串缺关键口径「{片段}」")

    页面口径 = [
        ("index.html", ["1255 passed", "85.09h/336h", "4/14 夜", "真人外部试测待执行", "生产未启用",
                        "Demo Agent", "真实外部 agent", "30/30", "built", "v0.4.6", "0.17.01",
                        "0.8.1", "0.7.1-rc1", "v2.4.1", "0.2.1", "OpenI", "250", "FDE", "fde.html"]),
        ("projects.html", ["1255 passed / 2 skipped / 0 failed", "85.09h/336h", "4/14 夜", "连续 6 夜",
                           "真人外部试测待执行", "生产未启用", "Demo Agent", "真实外部 agent", "30/30",
                           "built", "v0.4.6", "0.17.01", "0.8.1", "0.7.1-rc1", "v2.4.1", "0.2.1",
                           "OpenI", "fde.html", "仅虚拟资金模拟", "不接真钱", "不荐股", "459 只 × 1934 交易日"]),
        ("ai/index.html", ["1255 passed", "85.09h/336h", "4/14 夜", "真人外部试测待执行", "生产未启用",
                           "Demo Agent", "真实外部 agent", "30/30", "built", "v0.4.6", "0.17.01",
                           "0.8.1", "0.7.1-rc1", "v2.4.1", "0.2.1", "OpenI", "250", "FDE", "fde.html",
                           "init --fresh", "seed"]),
        ("projects/beacon.html", ["1255 passed / 2 skipped / 0 failed", "85.09h/336h", "4/14 夜",
                                  "连续 6 夜", "真人外部试测待执行"]),
        ("projects/lightmem.html", ["v2.4.1", "0.2.1", "生产未启用", "31658 请求", "120-120 切换",
                                    "FDE 记忆工具", "业务记忆", "fde.html"]),
        ("projects/hiveteam.html", ["0.8.1", "Demo Agent", "真实外部 agent", "799 张卡", "fde.html"]),
        ("projects/lightharness.html", ["0.7.1-rc1", "30/30", "built", "待办", "manifest", "fde.html"]),
        ("projects/light.html", ["v0.4.6", "PyPI 上传待办"]),
        ("projects/hive.html", ["0.17.01", "init --fresh", "seed", "OpenI", "fde.html"]),
        ("projects/liang.html", ["仅虚拟资金模拟", "不接真钱", "不荐股", "459 只 × 1934 交易日"]),
        ("fde.html", ["FDE", "250", "OpenI", "0.17.01", "0.8.1", "0.7.1-rc1", "v2.4.1"]),
    ]
    for 相对, 片段表 in 页面口径:
        文本 = 读(相对)
        if not 文本:
            问题.append(f"缺页面 {相对}（关键数字一致性检查）")
            continue
        for 片段 in 片段表:
            if 片段 not in 文本:
                问题.append(f"{相对} 缺关键口径「{片段}」（与 数据/版本.json 不一致或未同步）")

    if 问题:
        阻断.append("0.5.0 关键数字不一致：\n    " + "\n    ".join(问题[:20]))


def 主(argv: list[str]) -> bool:
    上线 = "--上线" in argv
    限制 = 载入门禁()
    配置 = 读配置()

    # ---------- 01 源必需 ----------
    缺源 = [f for f in 源必需 if not (ROOT / f).exists()]
    if 缺源:
        阻断.append(f"源文件缺失：{'、'.join(缺源)}")

    缺键 = [
        f"[{节}] {键}"
        for 节, 键 in [("站点", "名称"), ("站点", "域名"), ("站点", "快照"), ("公司", "全称"),
                       ("公司", "备案号"), ("联系", "邮箱")]
        if not 配置.get(节, 键, fallback="").strip()
    ]
    if 缺键:
        阻断.append(f"config.ini 缺少必填项：{'、'.join(缺键)}")

    # ---------- 02 源不得硬编码 ----------
    源页 = 源页面列表()
    硬编码 = []
    for 文件 in 源页:
        相对 = 文件.relative_to(ROOT).as_posix()
        文本 = 文件.read_text(encoding="utf-8")
        for 模式, 名 in 硬编码规则:
            命中 = 模式.search(文本)
            if 命中:
                硬编码.append(f"{相对} 写死了{名}（{命中.group(0)}）→ 改走 {{{{…}}}} 占位")
    if 硬编码:
        阻断.append("公司信息未模块化（应放 config.ini）：\n    " + "\n    ".join(硬编码[:10]))

    # ---------- 03 片段接入 ----------
    未接片段 = [
        p.relative_to(ROOT).as_posix()
        for p in 源页
        if p.name != "404.html" and "<!-- 片段:头" not in p.read_text(encoding="utf-8")
    ]
    if 未接片段:
        阻断.append(f"页面未接入片段模板：{'、'.join(未接片段)}")

    # ---------- 04~12 产物 ----------
    页 = 产物页面列表()
    首访KB = 0.0
    if not 页:
        阻断.append("没有产物：先跑 python3 工具/构建.py")
    else:
        缺物 = [f for f in 产物必需 if not (OUT / f).exists()]
        if 缺物:
            阻断.append(f"产物缺失：{'、'.join(缺物)}")

        基础问题 = []
        for 文件 in 页:
            相对 = 文件.relative_to(OUT).as_posix()
            文本 = 文件.read_text(encoding="utf-8")
            if 'lang="zh-CN"' not in 文本:
                基础问题.append(f"{相对} 缺 lang")
            if 'name="viewport"' not in 文本:
                基础问题.append(f"{相对} 缺 viewport")
            if not re.search(r"<title>[^<]{4,}</title>", 文本):
                基础问题.append(f"{相对} title 缺失或过短")
            描述 = re.search(r'<meta name="description" content="([^"]*)"', 文本)
            if not 相对.endswith("404.html") and (not 描述 or len(描述.group(1).strip()) < 20):
                基础问题.append(f"{相对} meta description 缺失或过短")
            if not 相对.endswith("404.html"):
                期望主机 = ("https://sd.quye.com/" if 相对.startswith("sd/")
                            else "https://ai.quye.com/" if 相对.startswith("ai/")
                            else "https://quye.com/")
                规范 = re.search(r'<link rel="canonical" href="(https://[^"]+)"', 文本)
                if not 规范:
                    基础问题.append(f"{相对} 缺 canonical")
                elif not 规范.group(1).startswith(期望主机):
                    基础问题.append(f"{相对} canonical 主机应为 {期望主机}")
            h1数 = len(re.findall(r"<h1[\s>]", 文本))
            if h1数 != 1:
                基础问题.append(f"{相对} h1 数量 {h1数}")
            if not 相对.endswith("404.html") and 'class="skip"' not in 文本:
                基础问题.append(f"{相对} 缺 skip link")
        if 基础问题:
            阻断.append("页面基础问题：\n    " + "\n    ".join(基础问题[:12]))

        死链, 外链资源, 链接数 = [], [], 0
        for 文件 in 页:
            相对 = 文件.relative_to(OUT).as_posix()
            文本 = 文件.read_text(encoding="utf-8")
            for _, 值 in re.findall(r'(href|src)=["\']([^"\']+)["\']', 文本):
                目标 = 解析链接(值, 文件)
                if 目标 is None:
                    continue
                链接数 += 1
                if not 目标.exists():
                    死链.append(f"{相对} -> {值}")
            for 标签 in re.findall(r"<(?:script|img|iframe)\b[^>]*>", 文本):
                for 值 in re.findall(r'src=["\'](https?://[^"\']+)["\']', 标签):
                    外链资源.append(f"{相对} -> {值}")
            for 标签 in re.findall(r"<link\b[^>]*>", 文本):
                rel = re.search(r'rel=["\']([^"\']+)["\']', 标签)
                if not rel or not re.search(r"stylesheet|preload|prefetch|dns-prefetch|manifest|icon", rel.group(1)):
                    continue
                for 值 in re.findall(r'href=["\'](https?://[^"\']+)["\']', 标签):
                    外链资源.append(f"{相对} -> {值}")
        if 死链:
            阻断.append(f"站内死链 {len(死链)} 条：\n    " + "\n    ".join(死链[:15]))
        if 外链资源:
            阻断.append(f"出现外部资源请求 {len(外链资源)} 处：\n    " + "\n    ".join(外链资源[:8]))

        位图 = [p.relative_to(OUT).as_posix() for p in OUT.rglob("*")
                if p.is_file() and p.suffix.lower() in 位图后缀
                # 豁免：公安联网备案徽标（法规要求在页脚展示官方图片，全站仅此一张）
                and p.relative_to(OUT).as_posix() != "ghs.png"]
        if 位图:
            阻断.append(f"产物出现位图 {len(位图)} 个：{'、'.join(位图[:6])}")

        # 源码/文档不得混进 web 根：README、docs、脚本、配置一律不该被访问到
        源码泄漏 = [
            p.relative_to(OUT).as_posix()
            for p in OUT.rglob("*")
            if p.is_file() and (p.suffix.lower() in {".md", ".py", ".pyc", ".ini"} or p.name.startswith("."))
        ]
        if 源码泄漏:
            阻断.append(f"产物混入源码/文档文件：{'、'.join(源码泄漏[:8])}")

        体积问题 = []
        最大页 = None
        for 文件 in 页:
            相对 = 文件.relative_to(OUT).as_posix()
            kb = gzip大小(文件) / 1024
            if 最大页 is None or kb > 最大页[1]:
                最大页 = (相对, kb)
            if kb > 限制["页面gzip上限KB"]:
                体积问题.append(f"{相对} {kb:.1f}KB > {限制['页面gzip上限KB']}KB")
        for 资源 in sorted((OUT / "assets").glob("*")):
            if 资源.is_file() and 资源.stat().st_size / 1024 > 限制["单文件上限KB"]:
                体积问题.append(f"assets/{资源.name} 超过 {限制['单文件上限KB']}KB")
        首访KB = sum(gzip大小(OUT / f) for f in ["index.html", "assets/site.css", "assets/site.js"]) / 1024
        if 首访KB > 限制["首页首访gzip上限KB"]:
            体积问题.append(f"首页首访 {首访KB:.1f}KB > {限制['首页首访gzip上限KB']}KB")
        if 体积问题:
            阻断.append("体积超预算：\n    " + "\n    ".join(体积问题))

        地图 = OUT / "sitemap.xml"
        if 地图.exists():
            收录 = re.findall(r"<loc>https://quye\.com([^<]*)</loc>", 地图.read_text(encoding="utf-8"))
            应有 = [p for p in 页
                    if p.name != "404.html"
                    and not p.relative_to(OUT).as_posix().startswith("ai/")
                    and not p.relative_to(OUT).as_posix().startswith("sd/")]
            if len(收录) != len(应有):
                阻断.append(f"sitemap 收录 {len(收录)} 条，实际页面 {len(应有)} 个")
            if "sd.quye.com" in 地图.read_text(encoding="utf-8"):
                阻断.append("主域 sitemap.xml 不得出现 sd.quye.com（子域页不进主域 sitemap）")
        ai地图 = OUT / "ai" / "sitemap.xml"
        if ai地图.exists() and "<loc>https://ai.quye.com/</loc>" not in ai地图.read_text(encoding="utf-8"):
            阻断.append("ai/sitemap.xml 未收录 ai.quye.com 首页")
        sd地图 = OUT / "sd" / "sitemap.xml"
        if not sd地图.exists():
            阻断.append("缺 sd/sitemap.xml（sd.quye.com 子域 sitemap）")
        else:
            sd文 = sd地图.read_text(encoding="utf-8")
            if "<loc>https://sd.quye.com/</loc>" not in sd文:
                阻断.append("sd/sitemap.xml 未收录 sd.quye.com 首页")
            sd条 = len(re.findall(r"<loc>", sd文))
            if sd条 != 3:
                阻断.append(f"sd/sitemap.xml <loc> 数应为 3，实际 {sd条}")

        # ---------- 15 首屏锚点（规则 15） ----------
        锚点组 = [
            ("山东|济宁", re.compile(r"山东|济宁")),
            ("验收|结果|交付", re.compile(r"验收|结果|交付")),
            ("场景|30天", re.compile(r"场景|30天")),
        ]
        首屏页 = [OUT / "shandong.html"]
        if (OUT / "sd").exists():
            首屏页 += sorted((OUT / "sd").glob("*.html"))
        for 文件 in 首屏页:
            相对 = 文件.relative_to(OUT).as_posix()
            if 相对.endswith("404.html") or not 文件.exists():
                continue
            文本 = 文件.read_text(encoding="utf-8")
            起 = re.search(r"<h1[\s>]", 文本)
            if not 起:
                阻断.append(f"规则 15 首屏锚点：{相对} 缺 <h1>")
                continue
            片段 = 文本[起.start(): 起.start() + 800]
            for 名, 模式 in 锚点组:
                if not 模式.search(片段):
                    阻断.append(f"规则 15 首屏锚点：{相对} 缺 {名}")

        坏数据 = []
        for 文件 in 页:
            相对 = 文件.relative_to(OUT).as_posix()
            文本 = 文件.read_text(encoding="utf-8")
            for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', 文本, re.S):
                try:
                    json.loads(m.group(1))
                except json.JSONDecodeError as e:
                    坏数据.append(f"{相对}：{e}")
        if 坏数据:
            阻断.append("结构化数据无法解析：\n    " + "\n    ".join(坏数据))

        残留 = []
        for 文件 in 页:
            剩 = re.findall(r"\{\{[^{}]+\}\}", 文件.read_text(encoding="utf-8"))
            if 剩:
                残留.append(f"{文件.relative_to(OUT).as_posix()}：{'、'.join(sorted(set(剩))[:4])}")
        if 残留:
            阻断.append("产物仍有未替换占位（先跑 工具/构建.py）：\n    " + "\n    ".join(残留[:8]))

    # ---------- 13 上线检查 + 快照 ----------
    快照 = 配置.get("站点", "快照", fallback="").strip()
    备案号 = 配置.get("公司", "备案号", fallback="").strip()
    if "XXXX" in 备案号:
        (阻断 if 上线 else 提醒).append(f"上线前必须替换：备案号仍是示例值（{备案号}）")

    if 快照:
        try:
            天数 = (date.today() - datetime.strptime(快照, "%Y-%m-%d").date()).days
            if 天数 > 限制["快照最长天数"]:
                提醒.append(f"内容快照 {快照} 已 {天数} 天未复核（上限 {限制['快照最长天数']} 天）")
        except ValueError:
            提醒.append(f"快照日期无法解析：{快照!r}")

    # ---------- 14 0.5.0 关键数字一致性 ----------
    关键数字一致性检查(配置)

    # ---------- 输出 ----------
    print(f"[quyecom 自检] 源 {len(源页)} 页 · 产物 {len(页)} 页 · 首页首访 {首访KB:.1f}KB(gzip)")
    print(f"  站点 {配置.get('站点','名称',fallback='?')} / {配置.get('站点','域名',fallback='?')}"
          f" · 备案号 {备案号 or '?'} · 快照 {快照 or '未标注'}")

    for x in 提醒:
        print(f"  ! {x}")
    if 阻断:
        for x in 阻断:
            print(f"  ✗ {x}")
        print(f"自检未通过：{len(阻断)} 项阻断")
        return False
    print("自检通过")
    return True


if __name__ == "__main__":
    sys.exit(0 if 主(sys.argv[1:]) else 1)
