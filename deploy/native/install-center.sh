#!/usr/bin/env bash
# 不使用 Docker 的原生部署：Prometheus + blackbox_exporter + 查看器面板
# 适用：Linux (systemd)，需 root 执行
#
# 用法（在项目根目录）：
#   sudo bash deploy/native/install-center.sh
#
# 可选环境变量：
#   PROM_VERSION=2.54.1  BLACKBOX_VERSION=0.25.0
#   GH_PROXY=https://ghfast.top/     # GitHub 加速前缀
#   PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
#   NPM_REGISTRY=https://registry.npmmirror.com
#   VIEWER_PORT=8080
set -euo pipefail

PROM_VERSION="${PROM_VERSION:-2.54.1}"
BLACKBOX_VERSION="${BLACKBOX_VERSION:-0.25.0}"
GH_PROXY="${GH_PROXY:-}"
VIEWER_PORT="${VIEWER_PORT:-8080}"

INSTALL_ROOT=/opt/cloud-viewer
CONF_DIR=/etc/cloud-viewer
DATA_DIR=/var/lib/cloud-viewer
SERVICE_USER=cloudviewer

[ "$(id -u)" -eq 0 ] || { echo "请用 root 执行：sudo bash $0" >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "缺少 curl" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "缺少 python3（需 3.9+）" >&2; exit 1; }

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[ -f "$SRC/server/main.py" ] || { echo "未找到项目文件，请在项目根目录执行" >&2; exit 1; }

ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "不支持的架构: $ARCH" >&2; exit 1 ;;
esac

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

fetch() {
  echo "==> 下载 $2"
  curl -fL --retry 3 --connect-timeout 15 "${GH_PROXY}$1" -o "$2"
}

echo "==> 创建运行用户与目录"
if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
fi
install -d "$INSTALL_ROOT/bin" "$INSTALL_ROOT/server" "$INSTALL_ROOT/web"
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$CONF_DIR/targets" "$DATA_DIR"

echo "==> 安装 Prometheus v${PROM_VERSION}"
fetch "https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/prometheus-${PROM_VERSION}.linux-${ARCH}.tar.gz" "$TMP/prom.tar.gz"
tar -xzf "$TMP/prom.tar.gz" -C "$TMP"
install -m 0755 "$TMP/prometheus-${PROM_VERSION}.linux-${ARCH}/prometheus" "$INSTALL_ROOT/bin/prometheus"
install -m 0755 "$TMP/prometheus-${PROM_VERSION}.linux-${ARCH}/promtool" "$INSTALL_ROOT/bin/promtool"

echo "==> 安装 blackbox_exporter v${BLACKBOX_VERSION}"
fetch "https://github.com/prometheus/blackbox_exporter/releases/download/v${BLACKBOX_VERSION}/blackbox_exporter-${BLACKBOX_VERSION}.linux-${ARCH}.tar.gz" "$TMP/blackbox.tar.gz"
tar -xzf "$TMP/blackbox.tar.gz" -C "$TMP"
install -m 0755 "$TMP/blackbox_exporter-${BLACKBOX_VERSION}.linux-${ARCH}/blackbox_exporter" "$INSTALL_ROOT/bin/blackbox_exporter"

echo "==> 写入配置"
sed -e "s#/etc/prometheus#${CONF_DIR}#g" \
    -e "s#blackbox-exporter:9115#127.0.0.1:9115#g" \
    "$SRC/deploy/prometheus/prometheus.yml" > "$CONF_DIR/prometheus.yml"
install -m 0644 "$SRC/deploy/prometheus/rules.yml" "$CONF_DIR/rules.yml"
install -m 0644 "$SRC/deploy/prometheus/alerts.yml" "$CONF_DIR/alerts.yml"
# 规则文件允许面板进程（cloudviewer）在线改写
chown "$SERVICE_USER:$SERVICE_USER" "$CONF_DIR/alerts.yml"
install -m 0644 "$SRC/deploy/prometheus/blackbox.yml" "$CONF_DIR/blackbox.yml"

# 目标文件属于运行时数据，仓库中不包含；面板启动时会根据主机清单自动生成
if [ ! -f "$CONF_DIR/targets/hosts.json" ] && [ -f "$SRC/deploy/prometheus/targets/hosts.json" ]; then
  install -m 0644 "$SRC/deploy/prometheus/targets/hosts.json" "$CONF_DIR/targets/hosts.json"
fi
if [ ! -f "$CONF_DIR/targets/probe.json" ] && [ -f "$SRC/deploy/prometheus/targets/probe.json" ]; then
  install -m 0644 "$SRC/deploy/prometheus/targets/probe.json" "$CONF_DIR/targets/probe.json"
fi
chown -R "$SERVICE_USER:$SERVICE_USER" "$CONF_DIR"

echo "==> 部署后端"
rm -rf "$INSTALL_ROOT/server"
cp -r "$SRC/server" "$INSTALL_ROOT/server"
rm -rf "$INSTALL_ROOT/server/__pycache__" "$INSTALL_ROOT/server/.venv"

echo "==> 部署前端"
if [ -f "$SRC/web/dist/index.html" ]; then
  rm -rf "$INSTALL_ROOT/web/dist"
  cp -r "$SRC/web/dist" "$INSTALL_ROOT/web/dist"
elif command -v npm >/dev/null 2>&1; then
  echo "    未找到构建产物，改用 Node.js 构建"
  if [ -n "${NPM_REGISTRY:-}" ]; then
    (cd "$SRC/web" && npm install --no-audit --no-fund --registry="$NPM_REGISTRY" && npm run build)
  else
    (cd "$SRC/web" && npm install --no-audit --no-fund && npm run build)
  fi
  rm -rf "$INSTALL_ROOT/web/dist"
  cp -r "$SRC/web/dist" "$INSTALL_ROOT/web/dist"
else
  echo "缺少 web/dist 且未安装 Node.js：请在本地构建后上传 web/dist 到 $INSTALL_ROOT/web/dist" >&2
  exit 1
fi

echo "==> 安装 Python 依赖"
if [ ! -x "$INSTALL_ROOT/venv/bin/python" ]; then
  python3 -m venv "$INSTALL_ROOT/venv"
fi
"$INSTALL_ROOT/venv/bin/pip" install --upgrade pip -q
if [ -n "${PIP_INDEX_URL:-}" ]; then
  "$INSTALL_ROOT/venv/bin/pip" install -q -r "$INSTALL_ROOT/server/requirements.txt" --index-url "$PIP_INDEX_URL"
else
  "$INSTALL_ROOT/venv/bin/pip" install -q -r "$INSTALL_ROOT/server/requirements.txt"
fi

echo "==> 生成 systemd 服务"
cat >/etc/systemd/system/cloud-viewer-prometheus.service <<EOF
[Unit]
Description=Cloud Viewer Prometheus
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${SERVICE_USER}
Group=${SERVICE_USER}
ExecStart=${INSTALL_ROOT}/bin/prometheus \\
  --config.file=${CONF_DIR}/prometheus.yml \\
  --storage.tsdb.path=${DATA_DIR}/prometheus \\
  --storage.tsdb.retention.time=30d \\
  --web.enable-lifecycle \\
  --web.listen-address=127.0.0.1:9090
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

cat >/etc/systemd/system/cloud-viewer-blackbox.service <<EOF
[Unit]
Description=Cloud Viewer Blackbox Exporter
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${SERVICE_USER}
Group=${SERVICE_USER}
AmbientCapabilities=CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_RAW
ExecStart=${INSTALL_ROOT}/bin/blackbox_exporter \\
  --config.file=${CONF_DIR}/blackbox.yml \\
  --web.listen-address=127.0.0.1:9115
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

cat >/etc/systemd/system/cloud-viewer.service <<EOF
[Unit]
Description=Cloud Viewer Panel
After=network-online.target cloud-viewer-prometheus.service
Wants=network-online.target

[Service]
Type=simple
User=${SERVICE_USER}
Group=${SERVICE_USER}
WorkingDirectory=${INSTALL_ROOT}/server
Environment=PYTHONUNBUFFERED=1
Environment=PROM_URL=http://127.0.0.1:9090
Environment=TARGETS_DIR=${CONF_DIR}/targets
Environment=DATA_DIR=${DATA_DIR}
Environment=WEB_DIST=${INSTALL_ROOT}/web/dist
Environment=MOCK=0
Environment=ALERTS_FILE=${CONF_DIR}/alerts.yml
ExecStart=${INSTALL_ROOT}/venv/bin/uvicorn main:app --host 0.0.0.0 --port ${VIEWER_PORT}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

"$INSTALL_ROOT/bin/promtool" check config "$CONF_DIR/prometheus.yml" >/dev/null

systemctl daemon-reload
systemctl enable cloud-viewer-blackbox cloud-viewer-prometheus cloud-viewer >/dev/null 2>&1 || true
systemctl restart cloud-viewer-blackbox cloud-viewer-prometheus cloud-viewer

if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow "${VIEWER_PORT}/tcp" >/dev/null
  echo "==> ufw 已放行 ${VIEWER_PORT}/tcp"
elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
  firewall-cmd --permanent --add-port="${VIEWER_PORT}/tcp" >/dev/null
  firewall-cmd --reload >/dev/null
  echo "==> firewalld 已放行 ${VIEWER_PORT}/tcp"
fi

echo "==> 等待面板启动"
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${VIEWER_PORT}/api/health" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 1
done

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
IP="${IP:-127.0.0.1}"

echo
if [ "${READY:-0}" -eq 1 ]; then
  echo "部署完成，打开面板：http://${IP}:${VIEWER_PORT}"
else
  echo "服务已安装，但健康检查未通过，请查看日志："
  echo "  journalctl -u cloud-viewer -n 50 --no-pager"
fi
echo
echo "下一步："
echo "  1. 在面板「主机管理」中录入服务器 IP（或编辑 ${CONF_DIR}/targets/hosts.json）"
echo "  2. 在各服务器安装采集器：Linux 用 deploy/agent/install-linux.sh（9100）"
echo "                              Windows 用 deploy/agent/install-windows.ps1（9182）"
echo "  3. 常用命令："
echo "     systemctl status cloud-viewer cloud-viewer-prometheus cloud-viewer-blackbox"
echo "     journalctl -u cloud-viewer -f"
