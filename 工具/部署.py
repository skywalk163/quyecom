#!/usr/bin/env python3
"""部署：构建 → 自检 → 打包上传 → 远程校验。纯标准库。

凭据不写进仓库：从 ~/dswork/quye/.env 读 SSH_USER_AI / SSH_PASS_AI，
也支持环境变量 Q_SSH_USER / Q_SSH_PASS 覆盖。密码只经过临时 askpass 文件，不落盘、不打印。

用法：
    python3 工具/部署.py            # 部署到 [部署] 测试主机（host 静态站）
    python3 工具/部署.py --jail     # 部署到 [部署] jail 主机（aitest.quye.com，跑在 wwwjail 里）
    python3 工具/部署.py --生产      # 部署到 [部署] 生产主机（填好才可用）
    python3 工具/部署.py --跳过自检   # 只上传（调试用，别在生产用）
"""
from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "出"
凭据文件 = Path.home() / "dswork" / "quye" / ".env"


def 读凭据() -> tuple[str, str]:
    用户 = os.environ.get("Q_SSH_USER", "")
    密码 = os.environ.get("Q_SSH_PASS", "")
    if 用户 and 密码:
        return 用户, 密码
    if not 凭据文件.exists():
        raise SystemExit(f"✗ 找不到凭据文件 {凭据文件}，也无法从环境变量取")
    值 = {}
    for line in 凭据文件.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        值[k.strip()] = v.strip().strip('"').strip("'")
    用户 = 用户 or 值.get("SSH_USER_AI", "")
    密码 = 密码 or 值.get("SSH_PASS_AI", "")
    if not 用户 or not 密码:
        raise SystemExit("✗ .env 里缺 SSH_USER_AI / SSH_PASS_AI")
    return 用户, 密码


def 跑(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, check=False, **kw)


def 主(argv: list[str]) -> int:
    生产 = "--生产" in argv
    到jail = "--jail" in argv
    跳过自检 = "--跳过自检" in argv

    配置 = configparser.ConfigParser(interpolation=None)
    配置.read(ROOT / "config.ini", encoding="utf-8")
    段 = "jail" if 到jail else ("生产" if 生产 else "测试")
    主机 = 配置.get("部署", f"{段}主机", fallback="").strip()
    目录 = 配置.get("部署", f"{段}目录", fallback="").strip()
    域名 = 配置.get("部署", f"{段}域名", fallback="").strip()
    if not 主机 or not 目录:
        print(f"✗ config.ini [部署] {段}主机 / {段}目录 未填")
        return 1
    if not 目录.startswith("/") or 目录.rstrip("/") in ("", "/usr", "/usr/local", "/home", "/var", "/usr/local/www"):
        print(f"✗ 拒绝部署到不安全的目录：{目录!r}")
        return 1

    # 1. 构建 + 门禁
    if not 跳过自检:
        for 命令, 名 in [(["python3", "工具/构建.py"], "构建"), (["python3", "工具/自检.py"], "自检")]:
            结果 = 跑(命令, capture_output=True, text=True)
            print(结果.stdout.rstrip())
            if 结果.returncode != 0:
                print(f"✗ {名}失败，已中止部署")
                return 1

    if not (OUT / "index.html").exists():
        print("✗ 出/ 没有产物")
        return 1

    用户, 密码 = 读凭据()
    计数 = sum(1 for _ in OUT.rglob("*") if _.is_file())

    # 2. 临时 askpass（600，退出即删）
    with tempfile.TemporaryDirectory() as 临时:
        askpass = Path(临时) / "askpass"
        askpass.write_text('#!/bin/sh\nprintf "%s" "$Q_SSH_PASS"\n', encoding="utf-8")
        askpass.chmod(0o700)
        环境 = dict(os.environ, SSH_ASKPASS=str(askpass), SSH_ASKPASS_REQUIRE="force", Q_SSH_PASS=密码)

        远端 = f"{用户}@{主机}"
        # jail 的站点目录在 host 上属 root（skeleton 挂载点），quye 写不进去，
        # 必须走免密 sudo；否则 tar 会报 "Can't restore time: Operation not permitted"。
        前缀 = "sudo " if 到jail else ""
        # setsid 是 Linux util-linux 的工具，FreeBSD 本机没有；它只为让 ssh 脱离 TTY
        # 走 askpass。这里 ssh 的 stdin 是 tar 管道（非 TTY）且已强制 SSH_ASKPASS_REQUIRE，
        # 不需要 setsid。有就用，没有就直连，保持脚本跨平台可用。
        会话前缀 = ["setsid", "-w"] if shutil.which("setsid") else []
        打包 = subprocess.Popen(["tar", "czf", "-", "-C", str(OUT), "."], stdout=subprocess.PIPE)
        # 静态文件解压到 docroot 即生效，无需重启 nginx（部署记录已核实）。
        # 之前硬编码的 `service quyejail_web start` 在 jail 主机上服务名不存在，
        # 会让整条命令链返回非 0、误判上传失败——去掉。
        上传 = subprocess.run(
            会话前缀 + ["ssh", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new",
             远端, f"{前缀}mkdir -p {目录} && {前缀}find {目录} -mindepth 1 -delete"
                   f" && {前缀}tar xzf - -C {目录}"],
            stdin=打包.stdout, env=环境, capture_output=True, text=True,
        )
        打包.stdout.close()
        打包.wait()
        if 上传.returncode != 0:
            print(f"✗ 上传失败：{上传.stderr.strip()[:300]}")
            return 1

    位置 = f"{远端}:{目录}" + ("（jail 内 /usr/local/www/quyecom）" if 到jail else "")
    print(f"[部署] {计数} 个文件 → {位置}")

    # 3. 远程校验：直接读远端 docroot 的 index.html，验证文件确实落地。
    # 不再用 urllib 访问域名——测试机的 aitest.quye.com 被 host nginx 的
    # catch-all(444) 断开，会让成功的部署误报失败；读文件才是部署该验的事。
    站点名 = 配置.get("站点", "名称", fallback="")
    备案号 = 配置.get("公司", "备案号", fallback="")
    if 站点名 or 备案号:
        检查 = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new",
             远端, f"{前缀}cat {目录}/index.html"],
            env=环境, capture_output=True, text=True,
        )
        if 检查.returncode != 0:
            print(f"  ! 远程校验失败：{检查.stderr.strip()[:200]}")
            return 1
        命中 = [x for x in (站点名, 备案号) if x and x in 检查.stdout]
        print(f"  远端 {目录}/index.html · 页面命中：{'、'.join(命中) or '（未命中品牌字，检查渲染）'}")
    return 0


if __name__ == "__main__":
    sys.exit(主(sys.argv[1:]))
