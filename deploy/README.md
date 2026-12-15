# 部署手册（阿里云 ECS · 3 Mbps）

## 0. 先算清带宽账

| 项目 | 数值 |
|---|---|
| 3 Mbps 理论下行 | ≈ 375 KB/s |
| 首页首次访问（HTML+CSS+JS，未压缩） | 32 KB |
| 首页首次访问（gzip 后） | ≈ 10 KB |
| ai.quye.com 落地页（gzip 后） | ≈ 12 KB |
| 单页理论最快 | 30+ 页/秒（受 TCP 与 RTT 限制，实际远低于此） |
| 现实可承载 | 20~30 并发在线 / 日均 2000~5000 PV |

结论：**这个站的瓶颈不是带宽，是内容更新频率。** 但要守住一条纪律——不引入任何位图、视频、在线 Demo、第三方统计脚本。一旦加进去，上面所有数字立刻作废。

## 1. 服务器初始化

```bash
# 以 Ubuntu 22.04 / Alibaba Cloud Linux 3 为例
sudo mkdir -p /srv/quyecom /etc/nginx/ssl /etc/nginx/snippets
sudo chown -R $USER:$USER /srv/quyecom

# 构建（仓库根目录），门禁通过再上传
python3 工具/构建.py && python3 工具/自检.py
# 只上传构建产物 出/；源码、README、deploy/ 都不进 web root
rsync -avz --delete ./出/ user@<ECS-IP>:/srv/quyecom/
```

> `deploy/` 里有 nginx 配置与证书路径说明，属于运维物料，不要放进 web root。
> 站点发布目录永远只有 `出/`：`README.md`、`docs/`、`工具/`、`config.ini` 不在其中。
> 仓库根目录执行 `rsync ./` 会把源码和说明文档一起传上去——不要那样做。

## 2. 域名与证书

| 记录 | 类型 | 值 |
|---|---|---|
| `quye.com` | A | ECS 公网 IP |
| `www.quye.com` | A | ECS 公网 IP（或 CNAME 到 quye.com） |
| `ai.quye.com` | A | ECS 公网 IP |

证书两条路：

1. **阿里云免费 DV 证书**（单域名各申请一张，控制台一键部署到 ECS）。
2. **Let's Encrypt**（推荐用 `*.quye.com` 通配符，一张证书覆盖两个站）：

```bash
sudo apt install certbot
sudo certbot certonly --manual --preferred-challenges dns \
  -d '*.quye.com' -d 'quye.com'
# 按提示在 DNS 加 TXT 记录；续期需重跑（或用 aliyun CLI 钩子自动化）
```

证书路径与 `deploy/nginx-quye.conf` 中的 `ssl_certificate` 保持一致，或改配置指向实际路径。

## 3. 配置 Nginx

```bash
sudo cp deploy/quye-headers.conf /etc/nginx/snippets/quye-headers.conf
sudo cp deploy/nginx-quye.conf  /etc/nginx/conf.d/quye.conf
sudo nginx -t          # 必须看到 syntax is ok / test is successful
sudo systemctl reload nginx
```

两个易错点：

- **`add_header` 不继承**：location 里只要写了一条 `add_header`，server 级的全部失效。所以配置里每个自建头的 location 都重新 `include` 了安全头片段。
- **`http2 on;` 的版本差异**：nginx < 1.25.1 会报 unknown directive，改成 `listen 443 ssl http2;`。

## 3.5 上传前先过门禁（别跳）

```bash
python3 工具/构建.py && python3 工具/自检.py   # 构建 + 门禁（含硬编码检查）
python3 工具/自检.py --上线        # 死链 / SEO / 体积 / 位图 / 占位符（备案号）
```

两条都必须 `exit 0` 才 `rsync`。`--上线` 就是用来卡「备案号还没换」这种事的：现在跑必然红，换完备案号才绿——这是设计好的。

**改了导航或页脚怎么办**：只改 `模板/片段-*.html`，然后

```bash
python3 工具/同步片段.py          # 注入到所有页面
python3 工具/同步片段.py --check  # 确认已一致
```

**改了内容怎么办**：顺手把 `数据/版本.json` 的 `内容快照` 改成今天，页脚与自检都读它。超过 120 天没动，自检会提醒你复核项目档案。

---

## 3.7 测试环境：跑在 wwwjail 里（aitest.quye.com）

测试机是 FreeBSD 14.3（阿里云 39.97.8.60），`quye` 用户 + 免密 sudo。**站点跑在 jail 里，不在 host 上。**

### 拓扑

```
公网 :80
   │
   ▼
host 上的 Caddy（pid 常驻）
   ├─ Host: aitest.quye.com  → reverse_proxy → 192.168.1.5:8080
   └─ 其他 Host            → file_server /usr/local/www/quyecom（旧位置，仅内网可达）
                                   │
                        192.168.1.5:8080 是 wwwjail 的地址
                                   ▼
                        wwwjail 内的 Caddy（静态二进制）
                                   │
                                   ▼
                        /usr/local/www/quyecom（jail 内视角）
```

jail 与 host **共享网络栈**，所以 jail 内监听 `192.168.1.5:8080`，host 可以直接反代过去。

### 为什么 jail 里没有 nginx

jail 是 `nullfs 只读模板 + skeleton 可写` 的空壳，`/usr/local` 里什么都没有，也**出不了网**：

- 源地址是别名 `192.168.1.5`，而这台 ECS 的公网 NAT 绑的是主 IP `172.17.117.60`，从别名发出去的包没有回程
- 所以 `pkg` 拉不到索引、`fetch` 超时，`pkg install nginx` 无从谈起

过去的做法是 **把 host 上的静态二进制拷进 jail**。Caddy 是 Go 写的单文件，无动态依赖，拷进去就能跑：

```bash
sudo cp /usr/local/bin/caddy /usr/local/jails/containers/wwwjail/usr/local/bin/caddy
```

### jail 内的 Caddyfile（jail 内 /usr/local/etc/caddy/Caddyfile）

jail 内路径 `/usr/local/etc/caddy/Caddyfile`，host 上对应
`/usr/local/jails/containers/wwwjail/usr/local/etc/caddy/Caddyfile`：

```caddyfile
{
	admin off
	auto_https off
	persist_config off
}

:8080 {
	root * /usr/local/www/quyecom
	encode gzip
	try_files {path} {path}.html {path}/index.html

	header {
		X-Content-Type-Options nosniff
		X-Frame-Options SAMEORIGIN
		Referrer-Policy strict-origin-when-cross-origin
		# 测试域名，绝不能被搜索引擎收录
		X-Robots-Tag "noindex, nofollow, noarchive"
		-Server
	}
	header /assets/* Cache-Control "public, max-age=2592000"

	file_server

	handle_errors {
		rewrite * /404.html
		file_server
	}
}
```

### host 上只加一个反向代理块

```caddyfile
aitest.quye.com:80 {
	encode gzip zstd
	reverse_proxy 192.168.1.5:8080
}
```

`aitest.quye.com:80` 是具名站点，`:80` 是 catch-all，Caddy 按 Host 精确匹配，两者共存不冲突。

### 开机自启（/usr/local/etc/rc.d/quyejail_web）

jail 内没有 rc 启动链（`/etc` 来自只读模板），所以由 host 的 rc 脚本 `jexec` 进去拉起：

```bash
sudo sysrc quyejail_web_enable=YES
sudo service quyejail_web start|stop|status
```

脚本要点，两个都踩过：

1. **`</dev/null` 必须加**——否则 `daemon` 继承 ssh 的 stdin，远程 `service start` 会一直挂住不返回。
2. **要给可写 `HOME`**——jail 的 `/` 是只读模板，Caddy 想写 `/.local/share/caddy` 会报错。用
   `/usr/bin/env HOME=/usr/local/var caddy ...` 解决。

`PROVIDE: quyejail_web` / `REQUIRE: jail NETWORKING`，保证开机时 jail 先起来。

### 一条命令部署到 jail

```bash
python3 工具/部署.py --jail
```

做的事：构建 → 自检 → tar 打包 → ssh 上传到
`/usr/local/jails/containers/wwwjail/usr/local/www/quyecom` → `sudo service quyejail_web start` → http 校验。

目录在 host 上属 root，**必须走 sudo**，否则 tar 报 `Can't restore time: Operation not permitted`。

### ⚠️ 域名：必须用已备案的子域

| 域名 | 结果 |
|---|---|
| `aitest.quye.com` | **200** —— `quye.com` 已备案 |
| `ai.airoot.org` | **403**，`Server: Beaver` + `Non-compliance ICP Filing` |

`ai.airoot.org` 被阿里云按域名拦了（未备案），从服务器内部或同源 IP 访问才是 200。**这不是配置问题，是备案问题**——测试域名一律用 `*.quye.com`。

### 实测结果（2026-11-01）

| 项 | 结果 |
|---|---|
| 23 个 URL 全站 | 全部 200，0 例外 |
| `/` | 18,857 B → gzip **6,671 B**（省 65%） |
| `/assets/site.css` | gzip + `Cache-Control: max-age=2592000` |
| `/nope` | 404，返回自定义 404 页 |
| `X-Robots-Tag` | `noindex, nofollow, noarchive`（测试站不收录） |
| `Server` | 已隐藏 |
| jail 重启后 | 二进制与站点存活，`service quyejail_web start` 一键恢复 |
| 另一站点 | 全程 200，未受影响 |

> **生产仍按第 1–3 节走 nginx + HTTPS**。这里用 Caddy 是因为 FreeBSD 上 nginx 被 pcre2 版本卡住（见下）。

### 附：host 直跑 nginx 为什么不行

`pkg install nginx` 能装上，但一跑就报：

```
ld-elf.so.1: /usr/local/lib/libpcre2-8.so.0: version PCRE2_10.47 required by
/usr/local/sbin/nginx not defined
```

系统 pcre2 版本低于 nginx 编译时依赖的版本。**不要为此升级 pcre2**——这台机器还跑着 Gitea 等服务，共享库一升会牵动一串无关进程。

---

## 3.8 ai.quye.com：由 GitHub Pages 承载（2026-12-15 起）

`ai.quye.com` **不走这台 ECS**：DNS 上是 CNAME 到 `skywalk163.github.io`，页面由 GitHub Pages 提供，自定义域名绑在仓库 `skywalk163/skywalk163.github.io`。因此部署多了一步：

- 该页内容的**唯一真源仍是本仓 `ai/index.html`**，由 `工具/构建.py` 渲染成 `出/ai/index.html`；`出/` 是唯一产物。
- 每次部署 jail 后，若 ai 页有改动，必须把它同步到 Pages 仓，否则 ai.quye.com 会停在旧版：

```bash
# 前提：已跑过 工具/构建.py（出/ 是渲染产物，不含占位符）
git clone https://github.com/skywalk163/skywalk163.github.io.git /tmp/ghio
cp 出/ai/index.html 出/ai/robots.txt 出/ai/sitemap.xml /tmp/ghio/
mkdir -p /tmp/ghio/assets
cp 出/assets/site.css 出/assets/site.js /tmp/ghio/assets/
cp 出/favicon.svg 出/ghs.png /tmp/ghio/
cd /tmp/ghio && git add -A && git commit -m "sync: ai 页同步至 quyecom <站点版本>" && git push origin main
```

- 旧的 quye 门户仓 `skywalk163/quye` 已在该仓 Pages 设置里**释放 `ai.quye.com` 自定义域名**（2026-12-15），它仍按原 workflow 构建，但不再对外绑定该域名。
- 若以后想把 ai 页也搬回 ECS 托管，三件事要一起做：DNS 把 CNAME 改成 A `39.97.8.60`；证书 SAN 加上 `ai.quye.com`（现有证书只含 quye.com / www）；jail 内 nginx 增加 `server_name ai.quye.com` 且 `index ai/index.html`。

---

## 4. 阿里云控制台必做项

1. **安全组**：入方向放行 80、443（22 只放行你的固定 IP）。
2. **ICP 备案**：`.com` 域名解析到境内 ECS 必须备案，否则 80/443 会被拦截。备案通过后再把 DNS 指过来。
3. **公安联网备案**：网站上线后 30 日内，在全国互联网安全管理服务平台登记，把备案号挂到页脚。
4. **页脚替换**：把 `鲁ICP备XXXXXXXX号` 换成真实备案号，并链到 `https://beian.miit.gov.cn/`。

## 5. 上线后逐项核对

```bash
# 1) 两个域名都能通，且 80 跳 443
curl -I http://quye.com
curl -I https://quye.com
curl -I https://ai.quye.com

# 2) gzip 是否生效（应出现 Content-Encoding: gzip）
curl -sI -H 'Accept-Encoding: gzip' https://quye.com/assets/site.css | grep -i encoding

# 3) 实际传输体积
curl -so /dev/null -w 'size=%{size_download} time=%{time_total}s\n' https://quye.com/

# 4) 404 是否正确返回状态码（而不是 200 + 空白页）
curl -so /dev/null -w '%{http_code}\n' https://quye.com/not-exist

# 5) 安全头
curl -sI https://quye.com | grep -Ei 'content-security|x-frame|strict-transport'
```

浏览器侧核对：

- [ ] 手机窄屏下导航可展开、可收起，Esc 能关。
- [ ] 键盘 Tab 一遍，焦点框清晰可见，能跳过导航直达正文。
- [ ] 断网后刷新，页面结构仍在（没有依赖外部资源）。
- [ ] Lighthouse：Performance / Accessibility / Best Practices / SEO 四项均 ≥ 95。
- [ ] 页脚年份、备案号、邮箱均为真实信息。

## 6. 更新与回滚

```bash
# 发布：构建产物覆盖（想一步到位可直接用 工具/部署.py）
python3 工具/构建.py && python3 工具/自检.py
rsync -avz --delete ./出/ user@host:/srv/quyecom/

# 回滚：上线前先留一份 tar
ssh user@host 'cd /srv && tar czf quyecom-$(date +%F-%H%M).tar.gz quyecom'
```

改 HTML 后无需 reload nginx（HTML 缓存 5 分钟自动过期）；改 CSS/JS 要连带改文件名或加 `?v=`，否则 30 天缓存不会失效。

## 7. 带宽告急时的三级预案

| 级别 | 触发 | 动作 |
|---|---|---|
| 一级 | PV 破 1 万/日 | 把 `assets/` 与 `*.html` 放阿里云 OSS + CDN，回源仍指 ECS |
| 二级 | 静态资源流量占比 > 60% | 全站迁 Cloudflare Pages / 阿里云 OSS 静态托管，ECS 只留 `ai.quye.com` 的域名跳转 |
| 三级 | 出现持续攻击 | 开启阿里云 WAF 或把源站 IP 藏到 CDN 后面，ECS 只允许 CDN 回源段 |

> 一级预案建议提前准备：CSS/JS 文件名带版本号，迁 CDN 时只改一处 HTML 前缀。
