#!/usr/bin/env python3
"""片段同步：把 模板/片段-*.html 注入各页面的标记区间。

背景：站点只有 9 页，但页头页脚在每个文件里各抄一份——改一次导航要改 9 处，
漏一处就出现「这一页没有关于」的死角。这里用极小的代价换回单点维护：
模板仍是纯 HTML 字符串替换，产物仍是纯静态文件，不引入任何构建依赖。

用法：
    python3 工具/同步片段.py --插入标记   # 一次性：给还没有标记的页面补上
    python3 工具/同步片段.py              # 用模板覆盖页面里的标记区间
    python3 工具/同步片段.py --check      # 只检查是否需要更新，有差异退出码 1（CI 用）

标记格式：
    <!-- 片段:头 当前=about -->
    <header class="top">…</header>
    <!-- /片段:头 -->

「当前」决定哪一项带 aria-current="page"。取值：projects / start / solutions / case / updates / about / contact / ai / fde / -
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
模板目录 = ROOT / "模板"
数据目录 = ROOT / "数据"

片段名 = ["头-ai", "头", "脚-ai", "脚"]

当前映射 = {
    "/shandong.html": "shandong",
    "/data.html": "data",
    "/projects.html": "projects",
    "/solutions.html": "solutions",
    "/solutions/live.html": "solutions",
    "/solutions/video.html": "solutions",
    "/solutions/dev.html": "solutions",
    "/case.html": "case",
    "/updates.html": "updates",
    "/about.html": "about",
    "/contact.html": "contact",
    "/ai/": "ai",
}


def 读快照() -> str:
    版本文件 = 数据目录 / "版本.json"
    if not 版本文件.exists():
        return "未标注"
    return json.loads(版本文件.read_text(encoding="utf-8")).get("内容快照", "未标注")


def 渲染片段(名: str, 当前: str) -> str:
    模板 = (模板目录 / f"片段-{名}.html").read_text(encoding="utf-8")
    模板 = re.sub(
        r"\{\{当前:(\w+)\}\}",
        lambda m: ' aria-current="page"' if m.group(1) == 当前 else "",
        模板,
    )
    return 模板.rstrip("\n")


def 标记正则(名: str) -> re.Pattern:
    return re.compile(
        r"<!-- 片段:" + re.escape(名) + r"(?: 当前=([\w-]+))? -->\n(.*?)\n<!-- /片段:"
        + re.escape(名) + r" -->",
        re.S,
    )


def 插入标记(文本: str, 页: Path) -> str:
    """给尚无标记的页面补标记（就地包住现有 <header>/<footer>）。"""
    是否ai = 页.as_posix().startswith("ai/")

    if "<!-- 片段:头" not in 文本:
        模式 = re.compile(r"(<header class=\"top\">\n.*?\n</header>)", re.S)
        m = 模式.search(文本)
        if m:
            块 = m.group(1)
            当前 = "-"
            当前命中 = re.search(r'href="([^"]+)" aria-current="page"', 块)
            if 当前命中:
                当前 = 当前映射.get(当前命中.group(1), "-")
            名 = "头-ai" if 是否ai else "头"
            文本 = 文本[: m.start()] + f"<!-- 片段:{名} 当前={当前} -->\n" + 块 + f"\n<!-- /片段:{名} -->" + 文本[m.end():]

    if "<!-- 片段:脚" not in 文本:
        模式 = re.compile(r"(<footer class=\"foot\">\n.*?\n</footer>)", re.S)
        m = 模式.search(文本)
        if m:
            名 = "脚-ai" if 是否ai else "脚"
            文本 = 文本[: m.start()] + f"<!-- 片段:{名} -->\n" + m.group(1) + f"\n<!-- /片段:{名} -->" + 文本[m.end():]

    return 文本


def 同步一页(路径: Path) -> tuple[str, bool, list[str]]:
    """返回（新文本、是否有变更、声明了但没匹配上的片段名）。

    第三项是防呆：页面里写了 <!-- 片段:头 … --> 却匹配不上，说明标记被改坏了
    （例如 当前=- 这种值曾让正则失配），此时必须报错，不能静默跳过。
    """
    文本 = 路径.read_text(encoding="utf-8")
    原 = 文本
    失配: list[str] = []
    for 名 in 片段名:
        模式 = 标记正则(名)
        命中 = 模式.search(文本)
        if not 命中:
            if re.search(r"<!-- 片段:" + re.escape(名) + r"(?=[ >])", 文本):
                失配.append(名)
            continue
        当前 = 命中.group(1) or "-"
        新块 = f"<!-- 片段:{名}" + (f" 当前={当前}" if 当前 != "-" else "") + " -->\n" + 渲染片段(名, 当前) + f"\n<!-- /片段:{名} -->"
        文本 = 文本[: 命中.start()] + 新块 + 文本[命中.end():]
    return 文本, 文本 != 原, 失配


def 主(argv: list[str]) -> int:
    写入 = "--check" not in argv
    插标记 = "--插入标记" in argv

    页列表 = sorted(
        p for p in ROOT.rglob("*.html")
        if not {"出", "deploy", "模板"} & set(p.parts)
    )
    if not 页列表:
        print("没有找到页面")
        return 1

    改动, 无标记, 失配页 = [], [], []
    for 路径 in 页列表:
        相对 = 路径.relative_to(ROOT)
        文本 = 路径.read_text(encoding="utf-8")
        if 插标记:
            文本 = 插入标记(文本, 相对)
            路径.write_text(文本, encoding="utf-8")
        if "<!-- 片段:" not in 文本:
            无标记.append(相对.as_posix())
            continue
        新文本, 变更, 失配 = 同步一页(路径)
        if 失配:
            失配页.append(f"{相对.as_posix()}（{'、'.join(失配)}）")
        if 变更:
            改动.append(相对.as_posix())
            if 写入:
                路径.write_text(新文本, encoding="utf-8")

    print(f"扫描 {len(页列表)} 页，标记覆盖率 {len(页列表) - len(无标记)}/{len(页列表)}")
    if 失配页:
        print("  ✗ 标记无法解析（格式被改坏，不会静默跳过）：" + "；".join(失配页))
        return 1
    if 无标记:
        print("  无标记（跳过）：" + "、".join(无标记))
    if 改动:
        标记 = "已更新" if 写入 else "待更新"
        print(f"  {标记} {len(改动)} 页：{'、'.join(改动)}")
        return 0 if 写入 else 1
    print("  全部与模板一致")
    return 0


if __name__ == "__main__":
    sys.exit(主(sys.argv[1:]))
