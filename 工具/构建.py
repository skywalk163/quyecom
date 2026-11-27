#!/usr/bin/env python3
"""构建：把源文件渲染成可部署的 出/ 目录。纯标准库。

两步渲染：
  1) 片段注入 —— 用 模板/片段-*.html 覆盖页面里 <!-- 片段:头 当前=xx --> 标记区间
  2) 占位替换 —— {{段.键}} 从 config.ini 取值；{{快照}} 取 [站点] 快照

源文件永远保留占位符（公司名/备案号/邮箱不写死），所以：
    改 config.ini → 跑本脚本 → 出/ 全站更新
用法：
    python3 工具/构建.py            # 构建到 出/
    python3 工具/构建.py --clean    # 先删 出/ 再构建（默认就会清）
退出码：0 成功；1 有占位符没替换掉（说明 config.ini 缺键）。
"""
from __future__ import annotations

import configparser
import hashlib
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "出"
工具目录 = ROOT / "工具"

# 不进产物的东西
排除目录 = {"工具", "模板", "deploy", "出", ".git", "数据", "docs", "__pycache__"}
排除文件 = {"config.ini"}
排除后缀 = {".md", ".pyc"}
# 目录复制时也要按后缀清洗一层：避免以后新增的子目录把 .md 带进 web 根
忽略 = shutil.ignore_patterns(".*", *[f"*{后缀}" for 后缀 in 排除后缀])

sys.path.insert(0, str(工具目录))
import 同步片段  # noqa: E402  复用片段渲染与标记正则


def 读配置() -> tuple[dict[str, dict[str, str]], list[str]]:
    配置 = configparser.ConfigParser(interpolation=None)
    配置.read(ROOT / "config.ini", encoding="utf-8")
    数据 = {节: dict(配置[节]) for 节 in 配置.sections()}

    值表: dict[str, str] = {}
    for 节, 项 in 数据.items():
        for 键, 值 in 项.items():
            值表[f"{节}.{键}"] = 值.strip()
    值表["快照"] = 数据.get("站点", {}).get("快照", "").strip()
    return 数据, 值表


def 复制源():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for 项 in ROOT.iterdir():
        if 项.name in 排除目录 or 项.name in 排除文件:
            continue
        if 项.suffix in 排除后缀:
            continue
        if 项.name.startswith("."):   # .gitignore / .env 之类不该进 web 根目录
            continue
        if 项.is_dir():
            shutil.copytree(项, OUT / 项.name, ignore=忽略)
        else:
            shutil.copy2(项, OUT / 项.name)


def 渲染片段(文本: str) -> str:
    for 名 in 同步片段.片段名:
        模式 = 同步片段.标记正则(名)
        命中 = 模式.search(文本)
        if not 命中:
            continue
        当前 = 命中.group(1) or "-"
        新块 = (
            f"<!-- 片段:{名}" + (f" 当前={当前}" if 当前 != "-" else "") + " -->\n"
            + 同步片段.渲染片段(名, 当前)
            + f"\n<!-- /片段:{名} -->"
        )
        文本 = 文本[: 命中.start()] + 新块 + 文本[命中.end():]
    return 文本


占位模式 = re.compile(r"\{\{([^{}]+)\}\}")


def 资源版本表() -> dict[str, str]:
    """给 assets/ 下的静态资源算内容哈希，用于构建期缓存击穿。

    nginx 对 /assets/ 发的是 30 天 immutable：改了 CSS 但 URL 不变，
    老访客会继续用旧样式，直到缓存过期。所以产物里的引用一律带 ?v=<hash>。
    源文件保持干净 URL，只有 出/ 里带版本号。
    """
    表: dict[str, str] = {}
    资源目录 = ROOT / "assets"
    if not 资源目录.is_dir():
        return 表
    for 资源 in sorted(资源目录.iterdir()):
        if 资源.is_file():
            表[f"/assets/{资源.name}"] = hashlib.sha1(资源.read_bytes()).hexdigest()[:8]
    return 表


def 打版本号(文本: str, 版本: dict[str, str]) -> str:
    for 路径, 哈希 in 版本.items():
        文本 = 文本.replace(f'"{路径}"', f'"{路径}?v={哈希}"')
    return 文本


def 渲染占位(文本: str, 值表: dict[str, str]) -> tuple[str, list[str]]:
    缺: list[str] = []

    def 替换(m: re.Match) -> str:
        键 = m.group(1).strip()
        if 键 in 值表:
            return 值表[键]
        缺.append(键)
        return m.group(0)

    return 占位模式.sub(替换, 文本), 缺


def 主(argv: list[str]) -> int:
    if not (ROOT / "config.ini").exists():
        print("✗ 缺 config.ini")
        return 1

    数据, 值表 = 读配置()
    复制源()

    页 = sorted(OUT.rglob("*.html"))
    版本 = 资源版本表()
    总缺: dict[str, list[str]] = {}
    for 文件 in 页:
        文本 = 文件.read_text(encoding="utf-8")
        文本 = 渲染片段(文本)
        文本, 缺 = 渲染占位(文本, 值表)
        文本 = 打版本号(文本, 版本)
        if 缺:
            总缺[文件.relative_to(OUT).as_posix()] = sorted(set(缺))
        文件.write_text(文本, encoding="utf-8")

    # 统一产物权限：nginx 以 www 用户读取，任何 600 的文件都会 403。
    # 新建页面若 umask 较严（如 600）会继承错误权限，这里统一拉回 644 / 755。
    for 目录 in [OUT] + [p for p in OUT.rglob("*") if p.is_dir()]:
        目录.chmod(0o755)
    for 文件 in OUT.rglob("*"):
        if 文件.is_file():
            文件.chmod(0o644)

    # 产物里不应再有 {{…}}；片段标记里的 {{当前:xx}} 已随片段渲染替换掉
    残留 = []
    for 文件 in 页:
        剩 = 占位模式.findall(文件.read_text(encoding="utf-8"))
        if 剩:
            残留.append((文件.relative_to(OUT).as_posix(), sorted(set(剩))))

    站点 = 数据.get("站点", {})
    print(f"[构建] {len(页)} 页 → {OUT}")
    print(f"  站点：{站点.get('名称','?')} / {站点.get('域名','?')} · 快照 {站点.get('快照','?')}")
    print(f"  备案号：{数据.get('公司',{}).get('备案号','?')}  邮箱：{数据.get('联系',{}).get('邮箱','?')}")
    if 总缺:
        for f, 缺 in 总缺.items():
            print(f"  ! {f} 缺少配置键：{'、'.join(缺)}")
    if 残留:
        for f, 剩 in 残留:
            print(f"  ✗ {f} 仍有未替换占位：{'、'.join(剩)}")
        return 1
    print("  占位全部替换完成")
    if 版本:
        print("  静态资源版本：" + "  ".join(f"{k.split('/')[-1]}?v={v}" for k, v in 版本.items()))
    return 0


if __name__ == "__main__":
    sys.exit(主(sys.argv[1:]))
