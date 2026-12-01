#!/usr/bin/env bash
# 在每台 Linux 服务器上安装 node_exporter（默认监听 9100）
# 用法: sudo bash install-linux.sh
set -euo pipefail

VERSION="${NODE_EXPORTER_VERSION:-1.8.2}"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64) ARCH="amd64" ;;
  aarch64|arm64) ARCH="arm64" ;;
  *) echo "不支持的架构: $ARCH" >&2; exit 1 ;;
esac

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

URL="https://github.com/prometheus/node_exporter/releases/download/v${VERSION}/node_exporter-${VERSION}.linux-${ARCH}.tar.gz"
echo "==> 下载 node_exporter v${VERSION} (${ARCH})"
if ! curl -fsSL "$URL" -o "$TMP/node_exporter.tar.gz"; then
  echo "下载失败：可手动下载后把 node_exporter 二进制放到 /usr/local/bin/node_exporter" >&2
  exit 1
fi
tar -xzf "$TMP/node_exporter.tar.gz" -C "$TMP"
install -m 0755 "$TMP/node_exporter-${VERSION}.linux-${ARCH}/node_exporter" /usr/local/bin/node_exporter

id -u node_exporter >/dev/null 2>&1 || \
  useradd --no-create-home --shell /usr/sbin/nologin node_exporter

cat >/etc/systemd/system/node_exporter.service <<'EOF'
[Unit]
Description=Node Exporter
After=network.target

[Service]
User=node_exporter
Group=node_exporter
Type=simple
ExecStart=/usr/local/bin/node_exporter
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now node_exporter

# 可选：放行 9100（仅在启用防火墙时需要）
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow 9100/tcp >/dev/null && echo "==> ufw 已放行 9100/tcp"
elif command -v firewall-cmd >/dev/null 2>&1 && systemctl is-active --quiet firewalld; then
  firewall-cmd --permanent --add-port=9100/tcp >/dev/null
  firewall-cmd --reload >/dev/null
  echo "==> firewalld 已放行 9100/tcp"
fi

sleep 1
if curl -fsS http://127.0.0.1:9100/metrics >/dev/null; then
  echo "==> 安装完成，node_exporter 正常监听 :9100"
else
  echo "==> 已安装，但自检失败，请执行 systemctl status node_exporter 排查" >&2
  exit 1
fi
