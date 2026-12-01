"""运维增强能力：告警规则在线管理、通知推送、容量预测、网段发现。

规则与通知配置保存在 DATA_DIR 下的 JSON 文件；保存规则时同步生成
Prometheus 的 alerts.yml，并尝试热加载。
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import math
import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

import prom

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR.parent / "data"))
RULES_FILE = Path(os.getenv("ALERTS_FILE", BASE_DIR.parent / "deploy" / "prometheus" / "alerts.yml"))
RULES_CFG = DATA_DIR / "alert_rules.json"
NOTIFY_CFG = DATA_DIR / "notify.json"

RULE_DEFAULTS: Dict[str, Any] = {
    "cpu_percent": 85,
    "mem_percent": 90,
    "disk_percent": 90,
    "probe_fail_seconds": 120,
    "latency_ms": 2000,
}

NOTIFY_DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "webhook_url": "",
    "min_severity": "warning",
    "include_recovered": True,
    "email": {
        "enabled": False,
        "host": "",
        "port": 465,
        "user": "",
        "password": "",
        "sender": "",
        "receivers": "",
    },
}

SEVERITY_LEVEL = {"critical": 3, "warning": 2, "info": 1}

SERVICE_NAMES = {
    ("icmp", 0): "ICMP 存活",
    ("tcp", 22): "SSH 远程登录",
    ("tcp", 3389): "RDP 远程桌面",
    ("tcp", 3306): "MySQL 数据库",
    ("tcp", 6379): "Redis 缓存",
    ("http", 80): "HTTP Web 服务",
}


def service_name(probe: Dict[str, Any]) -> str:
    """给探测项起一个可读的服务名，供「服务可用性」聚合展示。"""
    if probe.get("service"):
        return str(probe["service"])
    kind = probe.get("type")
    port = int(probe.get("port") or 0)
    hit = SERVICE_NAMES.get((kind, port))
    if hit:
        return hit
    if kind == "tcp":
        return f"TCP {port}"
    if kind == "http":
        return f"HTTP {port} 服务"
    return "ICMP 存活"


# ---------------------------------------------------------------- JSON 读写

def _read_json(path: Path, defaults: Dict[str, Any]) -> Dict[str, Any]:
    base = json.loads(json.dumps(defaults))
    if not path.exists():
        return base
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return base
    if not isinstance(payload, dict):
        return base
    base.update(payload)
    if isinstance(base.get("email"), dict):
        email_defaults = json.loads(json.dumps(defaults.get("email", {})))
        email_defaults.update(base["email"])
        base["email"] = email_defaults
    return base


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_rules() -> Dict[str, Any]:
    return _read_json(RULES_CFG, RULE_DEFAULTS)


def save_rules(cfg: Dict[str, Any]) -> Dict[str, Any]:
    merged = load_rules()
    merged.update(cfg)
    _write_json(RULES_CFG, merged)
    return merged


def load_notify() -> Dict[str, Any]:
    return _read_json(NOTIFY_CFG, NOTIFY_DEFAULTS)


def save_notify(cfg: Dict[str, Any]) -> Dict[str, Any]:
    merged = load_notify()
    merged.update(cfg)
    if isinstance(cfg.get("email"), dict):
        email = json.loads(json.dumps(merged.get("email") or {}))
        email.update(cfg["email"])
        merged["email"] = email
    _write_json(NOTIFY_CFG, merged)
    return merged


# ---------------------------------------------------------------- 告警规则

ALERTS_TEMPLATE = """# 由「系统资源查看器 · 设置」自动生成，修改阈值请回到页面操作。
groups:
  - name: host-alerts
    rules:
      - alert: HostDown
        expr: up{job="node"} == 0
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "主机 {{ $labels.host }} 离线"
          description: "{{ $labels.instance }} 已连续 2 分钟无法抓取指标。"

      - alert: HostHighCPU
        expr: host:cpu_usage:percent > __CPU__
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "主机 {{ $labels.host }} CPU 使用率过高"
          description: "当前 {{ $value | printf \\"%.1f\\" }}%，阈值 __CPU__%，已持续 10 分钟。"

      - alert: HostHighMemory
        expr: host:mem_usage:percent > __MEM__
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "主机 {{ $labels.host }} 内存使用率过高"
          description: "当前 {{ $value | printf \\"%.1f\\" }}%，阈值 __MEM__%，已持续 10 分钟。"

      - alert: HostDiskFull
        expr: host:disk_usage:percent > __DISK__
        for: 15m
        labels:
          severity: warning
        annotations:
          summary: "主机 {{ $labels.host }} 磁盘空间不足"
          description: "当前 {{ $value | printf \\"%.1f\\" }}%，阈值 __DISK__%，请及时清理。"

      - alert: ProbeFailed
        expr: probe_success{job="blackbox"} == 0
        for: __FAIL__s
        labels:
          severity: critical
        annotations:
          summary: "探测失败 {{ $labels.host }}"
          description: "目标 {{ $labels.instance }} 连续 __FAIL__ 秒探测失败。"

      - alert: ProbeHighLatency
        expr: probe_duration_seconds{job="blackbox"} > __LATENCY_S__
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "探测延迟偏高 {{ $labels.host }}"
          description: "目标 {{ $labels.instance }} 延迟超过 __LATENCY__ ms，持续 5 分钟。"
"""


def render_alerts(cfg: Dict[str, Any]) -> str:
    cpu = int(cfg.get("cpu_percent", 85))
    mem = int(cfg.get("mem_percent", 90))
    disk = int(cfg.get("disk_percent", 90))
    fail = int(cfg.get("probe_fail_seconds", 120))
    latency = int(cfg.get("latency_ms", 2000))
    return (
        ALERTS_TEMPLATE.replace("__CPU__", str(cpu))
        .replace("__MEM__", str(mem))
        .replace("__DISK__", str(disk))
        .replace("__FAIL__", str(fail))
        .replace("__LATENCY_S__", str(round(latency / 1000, 3)))
        .replace("__LATENCY__", str(latency))
    )


def write_alerts(cfg: Dict[str, Any]) -> Path:
    """覆盖写入规则文件。

    用直接覆盖而不是「临时文件 + 原子替换」，是为了让 Docker 的单文件
    绑定挂载能在容器内看到最新内容（替换 inode 时容器看不到变化）。
    """
    RULES_FILE.parent.mkdir(parents=True, exist_ok=True)
    RULES_FILE.write_text(render_alerts(cfg), encoding="utf-8")
    return RULES_FILE


async def reload_prometheus() -> Tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(f"{prom.PROM_URL}/-/reload")
        if resp.status_code < 300:
            return True, ""
        return False, f"HTTP {resp.status_code}"
    except Exception as exc:  # 网络错误直接告知前端
        return False, f"{type(exc).__name__}: {exc}"


# ---------------------------------------------------------------- 通知推送

def _payload_for(url: str, text: str, alert: Dict[str, Any]) -> Dict[str, Any]:
    if "open.feishu.cn" in url:
        return {"msg_type": "text", "content": {"text": text}}
    if "oapi.dingtalk.com" in url:
        return {"msgtype": "text", "text": {"content": text}}
    return {
        "event": "alert",
        "text": text,
        "alert": alert,
        "timestamp": int(time.time() * 1000),
    }


async def send_webhook(url: str, text: str, alert: Dict[str, Any]) -> Tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(url, json=_payload_for(url, text, alert))
        if resp.status_code >= 300:
            return False, f"HTTP {resp.status_code}"
        return True, ""
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def _send_email_sync(email: Dict[str, Any], subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = email.get("sender") or email.get("user", "")
    msg["To"] = email.get("receivers", "")
    msg.set_content(body)
    host = email.get("host", "")
    port = int(email.get("port", 465))
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=8) as smtp:
            smtp.login(email.get("user", ""), email.get("password", ""))
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=8) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(email.get("user", ""), email.get("password", ""))
            smtp.send_message(msg)


async def push_notification(alert: Dict[str, Any], event: str = "alert") -> Dict[str, Any]:
    """按配置推送一条告警，返回每个通道的执行结果。"""
    cfg = load_notify()
    if not cfg.get("enabled"):
        return {"skipped": "通知未启用"}
    severity = alert.get("severity", "info")
    if SEVERITY_LEVEL.get(severity, 0) < SEVERITY_LEVEL.get(cfg.get("min_severity", "warning"), 2):
        return {"skipped": "低于推送级别"}
    if event == "recovered" and not cfg.get("include_recovered", True):
        return {"skipped": "不推送恢复通知"}

    prefix = "恢复" if event == "recovered" else "告警"
    text = f"【{prefix}】{alert.get('summary', '')}｜主机 {alert.get('host', '')}｜{severity}"
    result: Dict[str, Any] = {}
    if cfg.get("webhook_url"):
        ok, err = await send_webhook(cfg["webhook_url"], text, alert)
        result["webhook"] = {"ok": ok, "error": err}
    email = cfg.get("email") or {}
    if email.get("enabled") and email.get("host") and email.get("receivers"):
        try:
            await asyncio.to_thread(_send_email_sync, email, text, text)
            result["email"] = {"ok": True, "error": ""}
        except Exception as exc:
            result["email"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if not result:
        result["skipped"] = "没有可用的推送通道"
    return result


async def test_notification(cfg: Dict[str, Any]) -> Dict[str, Any]:
    sample = {
        "name": "TestNotification",
        "severity": "warning",
        "host": "demo-host",
        "instance": "10.0.0.1",
        "summary": "这是一条测试通知",
        "description": "来自系统资源查看器的连通性测试。",
    }
    out: Dict[str, Any] = {}
    if cfg.get("webhook_url"):
        ok, err = await send_webhook(cfg["webhook_url"], "【测试】系统资源查看器通知连通性正常", sample)
        out["webhook"] = {"ok": ok, "error": err}
    email = cfg.get("email") or {}
    if email.get("enabled") and email.get("host") and email.get("receivers"):
        try:
            await asyncio.to_thread(_send_email_sync, email, "系统资源查看器测试邮件", "通知通道测试成功。")
            out["email"] = {"ok": True, "error": ""}
        except Exception as exc:
            out["email"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if not out:
        out["skipped"] = "未配置任何推送通道"
    return out


# ---------------------------------------------------------------- 容量预测

def forecast_from_points(points: List[List[float]]) -> Dict[str, Any]:
    """对使用率时序做最小二乘拟合，估算写满剩余天数。"""
    clean = [(float(p[0]), float(p[1])) for p in points if len(p) >= 2 and p[1] is not None]
    if len(clean) < 2:
        return {"current": None, "slope_per_day": None, "days_left": None, "level": "muted"}
    current = clean[-1][1]
    t0 = clean[0][0]
    xs = [(p[0] - t0) / 86400000.0 for p in clean]
    ys = [p[1] for p in clean]
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom <= 1e-9:
        slope = 0.0
    else:
        slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    slope = round(slope, 3)
    days_left = None
    if slope > 0.01 and current < 100:
        days_left = int(math.ceil((100 - current) / slope))
        days_left = min(days_left, 3650)
    if current >= 90 or (days_left is not None and days_left <= 7):
        level = "danger"
    elif current >= 75 or (days_left is not None and days_left <= 30):
        level = "warn"
    else:
        level = "ok"
    return {"current": round(current, 1), "slope_per_day": slope, "days_left": days_left, "level": level}


# ---------------------------------------------------------------- 网段发现

def parse_cidr(cidr: str) -> List[str]:
    """解析网段并限制规模，只允许私有地址。"""
    network = ipaddress.ip_network(cidr.strip(), strict=False)
    if not network.is_private:
        raise ValueError("只允许扫描内网私有网段")
    if network.prefixlen < 22:
        raise ValueError("网段过大，请使用 /22 或更小的范围（最多 1024 个地址）")
    return [str(ip) for ip in network.hosts()]


async def _probe_address(address: str, ports: List[int], timeout: float = 0.5) -> Optional[Dict[str, Any]]:
    open_ports: List[int] = []
    for port in ports:
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(address, port), timeout=timeout
            )
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            open_ports.append(port)
        except (OSError, asyncio.TimeoutError):
            continue
    if not open_ports:
        return None
    if 9182 in open_ports:
        os_guess = "windows"
    elif 9100 in open_ports:
        os_guess = "linux"
    else:
        os_guess = "unknown"
    return {"address": address, "ports": open_ports, "os_guess": os_guess}


async def scan_cidr(cidr: str) -> Dict[str, Any]:
    addresses = parse_cidr(cidr)
    ports = [9100, 9182]
    semaphore = asyncio.Semaphore(100)

    async def worker(addr: str):
        async with semaphore:
            return await _probe_address(addr, ports)

    started = time.time()
    results = await asyncio.gather(*(worker(addr) for addr in addresses))
    found = [item for item in results if item]
    found.sort(key=lambda r: ipaddress.ip_address(r["address"]))
    return {
        "cidr": cidr,
        "scanned": len(addresses),
        "found": found,
        "elapsed": round(time.time() - started, 1),
    }
