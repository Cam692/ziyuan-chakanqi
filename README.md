# 系统资源查看器

基于 Prometheus 的轻量级服务器资源与可用性监控面板。后端 FastAPI 统一查询 Prometheus，前端 Vue 3 + ECharts 提供总览、主机详情、连通性、服务可用性、告警、报表与大屏；支持登录鉴权与角色权限、告警规则在线管理、Webhook / 邮件通知、网段扫描与批量导入。未部署 Prometheus 时可用 `MOCK=1` 直接预览完整界面。

## 功能清单

- **总览**：在线主机数、平均 CPU / 内存 / 磁盘水位、活跃告警、分组健康度、指标排行
- **主机详情**：CPU / 内存 / 磁盘 / 网络 IO 趋势、分区使用率、容量预测（预计写满天数）、故障自诊断
- **网络连通性**：ICMP / TCP 端口 / HTTP 探测结果与延迟趋势（blackbox_exporter）
- **服务可用性**：按业务分组的端口与 HTTP 服务可用状态
- **告警中心**：活跃告警、历史告警、静默规则（按主机定时静默）
- **主机管理**：新增 / 删除主机、批量导入、网段扫描发现、连通性探测配置
- **报表**：日报 / 周报数据导出
- **监控大屏**：`/wall` 免导航全屏展示
- **设置**（管理员）：告警规则在线编辑并热加载、Webhook / 邮件通知、用户与角色、操作审计日志
- **鉴权**：HMAC 签名 Cookie 会话，角色 `admin` > `operator` > `viewer`

## 架构

```
浏览器
  │  HTTP
  ▼
Vue 3 SPA（web/dist，由 FastAPI 静态托管）
  │  /api/*
  ▼
FastAPI 面板（server/）
  ├── Prometheus HTTP API ──────► Prometheus（TSDB，默认保留 30 天）
  ├── file_sd 目标文件 ─────────► /etc/prometheus/targets/{hosts,probe}.json
  └── SQLite / JSON ────────────► DATA_DIR（用户、告警历史、静默、审计）
                                        │
blackbox_exporter（ICMP / TCP / HTTP）◄─┘
被监控主机：node_exporter:9100（Linux）/ windows_exporter:9182（Windows）
```

## 目录结构

```
.
├── docker-compose.yml          # Prometheus + blackbox + 面板
├── deploy/
│   ├── agent/                  # 被监控主机采集器安装脚本
│   │   ├── install-linux.sh
│   │   └── install-windows.ps1
│   ├── native/
│   │   └── install-center.sh   # 非 Docker 一键部署（systemd）
│   └── prometheus/
│       ├── prometheus.yml
│       ├── rules.yml
│       ├── alerts.yml          # 面板可在线改写并热加载
│       ├── blackbox.yml
│       └── targets/            # file_sd 目标文件（运行时生成，不提交）
├── server/                     # FastAPI 后端
│   ├── main.py                 # 路由、聚合、鉴权中间件
│   ├── prom.py                 # Prometheus HTTP 客户端
│   ├── auth.py                 # 会话、用户、角色
│   ├── history.py              # 告警历史 / 静默 / 审计（SQLite）
│   ├── ops.py                  # 规则、通知、容量预测、网段扫描
│   ├── mock.py                 # 模拟数据（MOCK=1）
│   ├── requirements.txt
│   └── Dockerfile
└── web/                        # Vue 3 前端
    ├── src/{views,components}/
    ├── src/{router,api,store,session}.js
    ├── vite.config.js
    └── package.json
```

## 快速开始

### 1. 演示模式（不需要 Prometheus）

```bash
# 后端
cd server
python -m pip install -r requirements.txt
MOCK=1 uvicorn main:app --host 0.0.0.0 --port 8000
```

```powershell
# Windows PowerShell
cd server
python -m pip install -r requirements.txt
$env:MOCK="1"; uvicorn main:app --host 0.0.0.0 --port 8000
```

访问 `http://127.0.0.1:8000`，默认账号 `admin` / 密码 `admin123`（首次启动自动创建，请尽快修改）。

### 2. 前端开发模式

```bash
cd web
npm install
npm run dev        # http://127.0.0.1:5173，/api 自动代理到 127.0.0.1:8000
```

### 3. 构建前端并由后端托管

```bash
cd web
npm install
npm run build      # 产物 web/dist，由 FastAPI 直接托管
```

### 4. 生产模式（接入 Prometheus）

```bash
cd server
PROM_URL=http://127.0.0.1:9090 \
TARGETS_DIR=/etc/prometheus/targets \
DATA_DIR=/var/lib/cloud-viewer \
WEB_DIST=/opt/cloud-viewer/web/dist \
MOCK=0 \
uvicorn main:app --host 0.0.0.0 --port 8000
```

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `MOCK` | `0` | `1` 使用内置模拟数据，无需 Prometheus |
| `PROM_URL` | `http://127.0.0.1:9090` | Prometheus 地址 |
| `TARGETS_DIR` | `deploy/prometheus/targets` | file_sd 目标目录，主机增删时自动重写 |
| `DATA_DIR` | `../data`（相对 `server/`） | 运行数据：users.json、auth_secret、history.db、notify.json 等 |
| `WEB_DIST` | `../web/dist` | 前端构建产物目录 |
| `ALERTS_FILE` | `deploy/prometheus/alerts.yml` | 面板在线改写告警规则的目标文件 |
| `AUTH_USER` | `admin` | 首次启动创建的管理员用户名 |
| `AUTH_PASSWORD` | `admin123` | 首次启动创建的管理员密码 |
| `AUTH_SECRET` | 自动生成至 `DATA_DIR/auth_secret` | 会话签名密钥；多实例部署必须固定同一值 |
| `AUTH_DISABLED` | `0` | `1` 关闭鉴权（仅限内网调试，勿用于公网） |

> `DATA_DIR` 与 `deploy/prometheus/targets/*.json` 属于运行时数据，已在 `.gitignore` 中排除，请勿提交。

## 子路径部署与构建

面板可部署在 `/sysmon/` 这类子路径下，构建时通过两个环境变量指定：

```powershell
# Windows PowerShell
cd web
$env:VITE_BASE='/sysmon/'
$env:VITE_API_BASE='/sysmon'
npm run build
```

```bash
# Linux / macOS
cd web
VITE_BASE='/sysmon/' VITE_API_BASE='/sysmon' npm run build
```

`VITE_BASE` 决定静态资源与前端路由前缀，`VITE_API_BASE` 决定接口前缀。Nginx 参考：

```nginx
location /sysmon/ {
    alias /opt/sysmon/web/dist/;
    try_files $uri $uri/ /sysmon/index.html;
}

location /sysmon/api/ {
    proxy_pass http://127.0.0.1:9687/api/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

## Linux 原生部署（systemd）

在项目根目录以 root 执行，脚本会安装 Prometheus、blackbox_exporter、Python 虚拟环境并生成 systemd 服务：

```bash
sudo bash deploy/native/install-center.sh
```

可选环境变量：`PROM_VERSION`、`BLACKBOX_VERSION`、`GH_PROXY`（GitHub 加速前缀）、`PIP_INDEX_URL`、`NPM_REGISTRY`、`VIEWER_PORT`。部署目录：`/opt/cloud-viewer`（程序）、`/etc/cloud-viewer`（配置与 targets）、`/var/lib/cloud-viewer`（TSDB 与运行数据）。

## Docker 部署

```bash
docker compose up -d --build
```

- 面板：`http://<服务器IP>:8080`
- Prometheus：`http://<服务器IP>:9090`
- 配置：`deploy/prometheus/`（`targets/` 由面板自动生成）
- 运行数据：`./data`（用户、历史库、审计等）
- 告警规则在线修改会写回 `deploy/prometheus/alerts.yml`，Prometheus 通过 `--web.enable-lifecycle` 热加载

## 接入被监控主机

1. 在被监控主机安装采集器：
   - Linux：`sudo bash deploy/agent/install-linux.sh`（node_exporter，默认 9100）
   - Windows：管理员 PowerShell 执行 `deploy/agent/install-windows.ps1`（windows_exporter，默认 9182）
2. 在面板「主机管理」新增主机，或批量导入（名称、地址、系统类型、分组、探测项），面板会自动更新 `targets/hosts.json` 与 `probe.json`。
3. 也可以用「网段扫描」发现同网段主机后一键录入。
4. 30 秒内 Prometheus 完成抓取，总览与详情页出现数据。

## 告警、通知与权限

- **告警规则**：设置页可在线调整 CPU / 内存 / 磁盘阈值、探测失败时长、延迟阈值，保存后写入 `ALERTS_FILE` 并触发热加载。
- **告警历史与静默**：历史告警落库 SQLite；可按主机静默 1 分钟 ~ 7 天。
- **通知**：支持 Webhook 与 SMTP 邮件，可设置最低级别、是否推送恢复消息，并可发送测试通知。
- **角色权限**：
  - `viewer`：只读查看
  - `operator`：新增 / 删除主机、批量导入、网段扫描、静默告警
  - `admin`：设置、告警规则、通知、用户管理、查看审计日志

## API 摘要

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 健康检查（含 mock、prom_url、鉴权状态） |
| GET | `/api/session` | 当前登录用户 |
| POST | `/api/login`、`/api/logout` | 登录 / 退出 |
| GET | `/api/overview` | 总览指标与分组健康度 |
| GET | `/api/host-detail?instance=&range=` | 主机趋势指标 |
| GET | `/api/host-disk?instance=` | 分区使用率 |
| GET | `/api/host-forecast?instance=` | 容量预测 |
| GET | `/api/host-diagnose?instance=` | 故障自诊断 |
| GET | `/api/connectivity` | 连通性探测结果 |
| GET | `/api/services` | 服务可用性 |
| GET | `/api/alerts` | 活跃告警 |
| GET | `/api/alert-history?range=` | 历史告警 |
| GET / POST / DELETE | `/api/silences`、`/api/silences/{id}` | 静默规则 |
| GET / POST / DELETE | `/api/hosts`、`/api/hosts/{id}` | 主机管理 |
| POST | `/api/hosts/bulk` | 批量导入 |
| POST | `/api/discover` | 网段扫描（CIDR） |
| GET | `/api/report?range=` | 日报 / 周报数据 |
| GET / PUT | `/api/alert-rules` | 告警规则 |
| GET / PUT | `/api/notify-settings` | 通知配置 |
| POST | `/api/notify-test` | 通知测试 |
| GET / POST / PUT / DELETE | `/api/users`、`/api/users/{username}` | 用户管理（管理员） |
| GET | `/api/audit?limit=` | 操作审计（管理员） |

除 `/api/health`、`/api/login`、`/api/logout`、`/api/session` 外，接口均需登录。

## 安全建议

- 首次登录后立即在「设置 → 用户权限」修改默认密码 `admin123`。
- 生产环境固定 `AUTH_SECRET`，避免重启后会话失效；不要把它写入代码或提交仓库。
- Prometheus（9090）、node_exporter（9100）、windows_exporter（9182）、blackbox（9115）只在内网或本机监听，用防火墙限制来源。
- 面板建议置于 Nginx / HTTPS 反向代理之后，不要直接暴露到公网。
- 不要提交 `data/`、`.env`、`deploy/prometheus/targets/*.json`，其中可能包含账号、密钥与真实主机清单。

## 常见问题

- **页面提示「前端尚未构建」**：在 `web` 目录执行 `npm install && npm run build`，或使用 `npm run dev` 开发模式。
- **访问子路径刷新 404**：Nginx 需要 `try_files $uri $uri/ /<前缀>/index.html` 回退。
- **总览没有数据**：确认 `MOCK=0` 时 Prometheus 可访问，且被监控主机 exporter 端口放通；检查 `deploy/prometheus/targets/` 是否已生成。
- **Windows 主机无数据**：确认 windows_exporter 运行在 9182 端口，主机 `os` 标签为 `windows`。
- **规则保存后不生效**：Prometheus 需启用 `--web.enable-lifecycle`，并确保运行用户可读 `ALERTS_FILE`。
- **登录后频繁掉线**：多实例或容器重建时 `AUTH_SECRET` 不一致，固定该环境变量即可。
