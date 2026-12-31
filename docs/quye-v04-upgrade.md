# quye.com 站点 0.4.0 升级说明（quye-v04 系列 · 2026-12-31）

> 内部文档，不进入构建产物（`工具/构建.py` 排除 `docs/` 与全部 `.md`）。
> 本文件记录 0.4.0 升级的背景、页面改动、四仓版本真源、FDE 内容摘要、诚实边界与验证/部署命令。

## 1. 升级背景

0.3.0 的官网叙事仍是「六个开源组件」。FDE 十轮收官（工具/SDK/OpenAPI `0.2.1` 等交付工程能力落地）后，
站点需要把这条主线讲清楚：**从「六个开源组件」推进到「可执行、有记忆、能协作、可验收、可治理、可外接」的 AI 工程交付流水线**，
并新增 `fde.html` 交付工程页。因此启动 `quye-v04` 系列任务卡（T-1728 ~ T-1742），把站点升级到 **0.4.0**，
快照与 sitemap lastmod 统一为 `2026-12-31`，同时把自检门禁升级到 0.4.0 口径。

## 2. 页面与文件改动清单

| 任务卡 | 改动 | 落点 |
|---|---|---|
| T-1728 | 站点版本 `0.4.0`、快照 `2026-12-31`、四仓版本串核对日期更新、README 顶部摘要 | `config.ini`、`数据/版本.json`、`README.md` |
| T-1729 | 新增 FDE 交付工程页（TechArticle JSON-LD） | `fde.html` |
| T-1730 | 导航/页脚 4 个模板加入 FDE 入口（ai 侧用绝对地址），同步片段脚本注释补 fde | `模板/片段-*.html`、`工具/同步片段.py`、全站 23 页同步 |
| T-1731 | 首页 meta / lead / 新增「从六个工具，到一条可验收的交付流水线」段、卡片与表格版本口径、快照 caption | `index.html` |
| T-1732 | ai 落地页新增 `#delivery` 段、hero-note 改「本页 ≈ 33 KB（gzip 后 ≈ 12 KB）」 | `ai/index.html` |
| T-1733 | 项目总览卡片口径 + 新增「可验收的交付流水线」段 | `projects.html` |
| T-1734 | hive 页版本 `0.17.01`、新增「FDE 十轮带来的治理闭环」小节、边界补外部 agent 未投产 | `projects/hive.html` |
| T-1735 | hiveteam 页 `0.8.1` 外网 Agent 网关小节、spec「版本 / 阶段」、真实外部 agent 联调/试用待执行 | `projects/hiveteam.html` |
| T-1736 | lightmem 页 `v2.4.1` + FDE 工具/SDK/OpenAPI `0.2.1` 业务记忆闭环小节 | `projects/lightmem.html` |
| T-1737 | lightharness 页 `v0.7.1-rc1` + Demo 工具链 v0.6 段 | `projects/lightharness.html` |
| T-1738 | 更新日志追加 0.4.0 记录与十轮收官条目 | `updates.html` |
| T-1739 | sitemap 收录 `fde.html`、全站 lastmod `2026-12-31`；start/super/compare 三页补 FDE 口径与入口 | `sitemap.xml`、`ai/sitemap.xml`、`start.html`、`super.html`、`compare.html` |
| T-1740 | 自检规则 14 升级为 0.4.0 关键数字一致性守卫、`产物必需` 增加 `fde.html` | `工具/自检.py` |
| T-1741 | 收口文档（本文件 + README 摘要/链接） | `README.md`、`docs/quye-v04-upgrade.md` |
| T-1742 | 终验：构建 + 自检 + 同步片段 + 关键页面/口径核对 | 验证记录 |

模板同步：改完 `模板/片段-*.html` 后执行 `python3 工具/同步片段.py`，再用 `python3 工具/同步片段.py --check` 确认 0 差异。

## 3. 四仓版本真源表

页面与 `数据/版本.json` 中的版本口径以对应仓库为准，核对日期均为 `2026-12-31`：

| 项目 | 口径 | 关键真源/交付 | 待办与边界 |
|---|---|---|---|
| hive | `0.17.01` | FDE v0.5~v0.8 十轮交付工程闭环（治理/签字/业务视图）、干净分发 `init --fresh`/`make_seed`/`clone-fresh` + seed 审计、外网 Agent 接入 hive 侧 external pull/import/trial、`OpenI` 中转（大文件不进 git） | 大文件/签名等按仓库记录为准 |
| hiveteam | `0.8.1` | 外网 Agent 网关（token 哈希鉴权/限流、任务 feed、TTL 预约、zip/git bundle 提交、admin 审核、artifact 指针、`agent_gateway_cli`/`agent_demo_client`）、Demo Agent 零配置上线 | 真实外部 agent 联调/试用待执行 |
| lightharness | `0.7.1-rc1` | 批A原生 `30/30` · 四平台独立产物 built；Demo 工具链 v0.6：`demo_manifest` v2 strict/migrate、lint、smoke jobs/retry/shard/fail-fast、report compare | 签名/公证/真实 LLM API 验收待办 |
| lightmem | `v2.4.1` + FDE 工具/SDK/OpenAPI `0.2.1` | 轻量升级合入、安全升级 0.88 有条件 GO；蓝绿 60 分钟 soak 复验 GO（`31658 请求` / `120-120 切换`）；业务记忆十轮闭环（历史/发布/合并/规则库/diff/签名验证/离线包/scan） | 生产未启用 |
| beacon（保留口径） | 1255 passed / 2 skipped / 0 failed | 知识注入影子期 `85.09h/336h`（`4/14 夜`）未到期；连续 6 夜真产物达标（12-22~12-27） | 真人外部试测待执行 |
| liang（保留口径） | v0.5 | 真实数据底座 `459 只 × 1934 交易日` | 仅虚拟资金模拟、不接真钱、不荐股 |
| light（保留口径） | `v0.4.6` | 0.4.5 REPL 修复 + `python -m light` 模块入口 | `PyPI 上传待办` |

## 4. 新增 FDE 内容摘要

- `fde.html` 讲述 FDE 交付工程：十轮闭环（v0.2~v0.8 合计 **250** 张卡）、四层能力（可执行 / 有记忆 / 能协作 / 可验收 / 可治理 / 可外接）、版本矩阵与诚实边界。
- 版本矩阵引用四仓口径：hive `0.17.01`、hiveteam `0.8.1`、lightharness `0.7.1-rc1`、lightmem `v2.4.1`（FDE 工具 `0.2.1`）。
- 导航与页脚模板统一加入「FDE 交付工程」入口；ai.quye.com 侧使用绝对地址 `https://quye.com/fde.html`。
- 首页 / ai / projects / 四个项目页 / updates / start / super / compare 均补齐 0.4.0 交付流水线口径，sitemap 收录 `fde.html`。

## 5. 诚实边界清单

- **未上线部署**：本系列只改源码与门禁，不改线上服务器；部署步骤仅写在本文档与 `deploy/README.md`，需另行执行。
- **待办保持待办**：hiveteam 真实外部 agent 联调/试用待执行；lightharness 签名/公证/真实 LLM API 验收待办；light `PyPI 上传待办`；beacon 真人外部试测待执行；lightmem 生产未启用。
- **beacon / liang / light**：沿用 0.3.0 已核对口径，不新增未核对指标。
- **不编造指标**：所有版本号与数字来自 `数据/版本.json` 及对应仓库 `CHANGELOG`/`STATUS`/任务卡验收记录。
- **门禁阈值不变**：`data/门禁.json` 阈值（16KB/20KB/40KB/120 天）未改；既有死链/体积/外链/位图/sitemap 页数/JSON-LD 检查均保留，未删弱。
- 页面源不硬编码公司名/备案号/邮箱/所在地，统一用 `config.ini` 占位符。

## 6. 验证命令与预期输出

```bash
python3 工具/构建.py
python3 工具/自检.py
python3 工具/同步片段.py --check
```

预期输出（本机 2026-12-31 实测）：

- `构建.py`：`静态资源版本：site.css?v=ac522201  site.js?v=ffa4f4a6`，产物 24 页写入 `出/`。
- `自检.py`：`[quyecom 自检] 源 24 页 · 产物 24 页 · 首页首访 15.4KB(gzip)` / `站点 去也 / quye.com · 备案号 鲁ICP备15006540号 · 快照 2026-12-31` / `自检通过`（exit 0）。
- `同步片段.py --check`：无差异（exit 0）。

0.4.0 关键数字核对（自检规则 14）：站点版本 `0.4.0`、快照 `2026-12-31`、updates 含 `当前站点版本 0.4.0` 与 `<span class="n">0.4.0</span>`、两个 sitemap lastmod 均为 `2026-12-31`、`fde.html` 在 `产物必需` 中且含 `FDE`/`250`/`OpenI`/`0.17.01`/`0.8.1`/`0.7.1-rc1`/`v2.4.1`。

## 7. 部署步骤（仅文档说明，不实际部署）

```bash
# 1) 构建 + 门禁
python3 工具/构建.py
python3 工具/自检.py
python3 工具/同步片段.py --check
# 2) 上线前门槛（可选但建议）
python3 工具/自检.py --上线
# 3) 只上传构建产物 出/，不传源码/README/docs/config.ini
rsync -avz --delete ./出/ user@<ECS-IP>:/srv/quyecom/
# 或使用仓库自带脚本（构建 → 自检 → 打包上传 → 远程校验）
python3 工具/部署.py --jail
```

上线后核对：`https://quye.com/fde.html` 可达、首页与 ai 落地页 FDE 入口可见、`sitemap.xml` 含 `fde.html`、缓存命中与 gzip 体积正常。发布与回滚细节见 `deploy/README.md`。
