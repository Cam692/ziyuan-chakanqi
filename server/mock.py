"""演示数据源：无需 Prometheus 即可完整预览面板。

MOCK=1 启用。数据带随机游走，足够真实地呈现页面效果。
"""
from __future__ import annotations

import ipaddress
import math
import random
import time
from typing import Any, Dict, List

import ops

# name, address, os, group, 基线 CPU/内存/磁盘, 是否模拟离线
HOSTS: List[Dict[str, Any]] = [
    {"name": "web-01", "address": "10.10.1.11", "os": "linux", "group": "Web 层", "cpu": 32, "mem": 46, "disk": 41, "mem_gb": 16, "disk_gb": 200, "cores": 8},
    {"name": "web-02", "address": "10.10.1.12", "os": "linux", "group": "Web 层", "cpu": 44, "mem": 55, "disk": 47, "mem_gb": 16, "disk_gb": 200, "cores": 8},
    {"name": "web-03", "address": "10.10.1.13", "os": "linux", "group": "Web 层", "cpu": 28, "mem": 39, "disk": 52, "mem_gb": 16, "disk_gb": 200, "cores": 8},
    {"name": "web-04", "address": "10.10.1.14", "os": "linux", "group": "Web 层", "cpu": 51, "mem": 61, "disk": 58, "mem_gb": 32, "disk_gb": 500, "cores": 16},
    {"name": "web-05", "address": "10.10.1.15", "os": "linux", "group": "Web 层", "cpu": 0, "mem": 0, "disk": 0, "mem_gb": 16, "disk_gb": 200, "cores": 8, "down": True},
    {"name": "web-06", "address": "10.10.1.16", "os": "linux", "group": "Web 层", "cpu": 37, "mem": 44, "disk": 45, "mem_gb": 16, "disk_gb": 200, "cores": 8},
    {"name": "api-01", "address": "10.10.2.11", "os": "linux", "group": "应用层", "cpu": 58, "mem": 63, "disk": 36, "mem_gb": 32, "disk_gb": 200, "cores": 16},
    {"name": "api-02", "address": "10.10.2.12", "os": "linux", "group": "应用层", "cpu": 47, "mem": 57, "disk": 33, "mem_gb": 32, "disk_gb": 200, "cores": 16},
    {"name": "api-03", "address": "10.10.2.13", "os": "linux", "group": "应用层", "cpu": 39, "mem": 50, "disk": 31, "mem_gb": 32, "disk_gb": 200, "cores": 16},
    {"name": "api-04", "address": "10.10.2.14", "os": "linux", "group": "应用层", "cpu": 0, "mem": 0, "disk": 0, "mem_gb": 32, "disk_gb": 200, "cores": 16, "down": True},
    {"name": "api-05", "address": "10.10.2.15", "os": "windows", "group": "应用层", "cpu": 41, "mem": 66, "disk": 62, "mem_gb": 64, "disk_gb": 500, "cores": 16},
    {"name": "db-01", "address": "10.10.3.11", "os": "linux", "group": "数据层", "cpu": 62, "mem": 71, "disk": 68, "mem_gb": 128, "disk_gb": 2000, "cores": 32},
    {"name": "db-02", "address": "10.10.3.12", "os": "linux", "group": "数据层", "cpu": 55, "mem": 74, "disk": 71, "mem_gb": 128, "disk_gb": 2000, "cores": 32},
    {"name": "db-03", "address": "10.10.3.13", "os": "linux", "group": "数据层", "cpu": 91, "mem": 78, "disk": 66, "mem_gb": 128, "disk_gb": 2000, "cores": 32},
    {"name": "db-04", "address": "10.10.3.14", "os": "linux", "group": "数据层", "cpu": 34, "mem": 58, "disk": 54, "mem_gb": 64, "disk_gb": 1000, "cores": 16},
    {"name": "redis-01", "address": "10.10.3.21", "os": "linux", "group": "数据层", "cpu": 22, "mem": 94, "disk": 28, "mem_gb": 64, "disk_gb": 200, "cores": 8},
    {"name": "redis-02", "address": "10.10.3.22", "os": "linux", "group": "数据层", "cpu": 19, "mem": 62, "disk": 26, "mem_gb": 64, "disk_gb": 200, "cores": 8},
    {"name": "gw-01", "address": "10.10.0.11", "os": "linux", "group": "网关层", "cpu": 26, "mem": 35, "disk": 30, "mem_gb": 8, "disk_gb": 100, "cores": 4},
    {"name": "gw-02", "address": "10.10.0.12", "os": "linux", "group": "网关层", "cpu": 31, "mem": 38, "disk": 32, "mem_gb": 8, "disk_gb": 100, "cores": 4},
    {"name": "gw-03", "address": "10.10.0.13", "os": "linux", "group": "网关层", "cpu": 24, "mem": 33, "disk": 29, "mem_gb": 8, "disk_gb": 100, "cores": 4},
    {"name": "ops-01", "address": "10.10.9.11", "os": "linux", "group": "运维层", "cpu": 18, "mem": 42, "disk": 63, "mem_gb": 16, "disk_gb": 500, "cores": 8},
    {"name": "ops-02", "address": "10.10.9.12", "os": "linux", "group": "运维层", "cpu": 14, "mem": 37, "disk": 48, "mem_gb": 16, "disk_gb": 500, "cores": 8},
    {"name": "win-ad-01", "address": "10.10.8.11", "os": "windows", "group": "域控", "cpu": 21, "mem": 47, "disk": 39, "mem_gb": 16, "disk_gb": 200, "cores": 8},
    {"name": "win-fs-01", "address": "10.10.8.12", "os": "windows", "group": "文件服务器", "cpu": 33, "mem": 59, "disk": 92, "mem_gb": 32, "disk_gb": 4000, "cores": 8},
]

STATE: Dict[str, Dict[str, Any]] = {}
_START = time.time()


def _make_state(host: Dict[str, Any]) -> Dict[str, Any]:
    rnd = random.Random(host["name"])
    online = not host.get("down")
    return {
        "cpu": host.get("cpu", 25) if online else 0.0,
        "mem": host.get("mem", 40) if online else 0.0,
        "disk": host.get("disk", 35) if online else 0.0,
        "rx": rnd.uniform(0.4e6, 9e6) if online else 0.0,
        "tx": rnd.uniform(0.2e6, 4e6) if online else 0.0,
        "online": online,
        "t": time.time(),
        "uptime": rnd.randint(3, 210) * 86400.0,
        "latency": rnd.uniform(0.4, 22),
    }


def _init_state() -> None:
    if STATE:
        return
    for host in HOSTS:
        STATE[host["name"]] = _make_state(host)


def _advance(host: Dict[str, Any], now: float) -> Dict[str, Any]:
    _init_state()
    if host["name"] not in STATE:
        STATE[host["name"]] = _make_state(host)
    st = STATE[host["name"]]
    dt = min(120.0, max(0.0, now - st["t"]))
    st["t"] = now
    online = not host.get("down")
    st["online"] = online
    if not online:
        st.update(cpu=0.0, mem=0.0, disk=0.0, rx=0.0, tx=0.0)
        return st
    for key in ("cpu", "mem"):
        target = host[key]
        st[key] += (target - st[key]) * min(1.0, dt / 20.0) + random.uniform(-1.8, 1.8)
        st[key] = min(99.0, max(1.0, st[key]))
    # 磁盘变化很慢
    st["disk"] += (host["disk"] - st["disk"]) * 0.02 + random.uniform(-0.05, 0.05)
    st["disk"] = min(99.0, max(1.0, st["disk"]))
    load = st["cpu"] / 100.0
    st["rx"] = max(0.0, st["rx"] + (load * 6e6 - st["rx"]) * 0.1 + random.uniform(-4e5, 4e5))
    st["tx"] = max(0.0, st["tx"] + (load * 2.5e6 - st["tx"]) * 0.1 + random.uniform(-2e5, 2e5))
    st["uptime"] += dt
    st["latency"] = min(60.0, max(0.2, st["latency"] + random.uniform(-1.5, 1.5)))
    return st


def _alerts(now: float) -> List[Dict[str, Any]]:
    alerts: List[Dict[str, Any]] = []
    for host in HOSTS:
        st = STATE[host["name"]]
        if not st["online"]:
            alerts.append({
                "name": "HostDown",
                "severity": "critical",
                "host": host["name"],
                "instance": host["address"],
                "summary": f"主机 {host['name']} 离线",
                "description": f"{host['address']} 已持续 3 分钟无法抓取指标。",
                "activeAt": (now - 180) * 1000,
            })
            continue
        if st["cpu"] > 85:
            alerts.append({
                "name": "HostHighCPU", "severity": "warning", "host": host["name"],
                "instance": host["address"], "summary": f"主机 {host['name']} CPU 使用率过高",
                "description": f"{host['address']} CPU 使用率 {st['cpu']:.1f}%，已持续 6 分钟。",
                "activeAt": (now - 360) * 1000,
            })
        if st["mem"] > 90:
            alerts.append({
                "name": "HostHighMemory", "severity": "warning", "host": host["name"],
                "instance": host["address"], "summary": f"主机 {host['name']} 内存使用率过高",
                "description": f"{host['address']} 内存使用率 {st['mem']:.1f}%，已持续 9 分钟。",
                "activeAt": (now - 540) * 1000,
            })
        if st["disk"] > 90:
            alerts.append({
                "name": "HostDiskFull", "severity": "warning", "host": host["name"],
                "instance": host["address"], "summary": f"主机 {host['name']} 磁盘空间不足",
                "description": f"{host['address']} 根分区使用率 {st['disk']:.1f}%，请及时清理。",
                "activeAt": (now - 1500) * 1000,
            })
    order = {"critical": 0, "warning": 1, "info": 2}
    alerts.sort(key=lambda a: order.get(a["severity"], 9))
    return alerts


def overview() -> Dict[str, Any]:
    now = time.time()
    hosts: List[Dict[str, Any]] = []
    for host in HOSTS:
        st = _advance(host, now)
        online = st["online"]
        hosts.append({
            "instance": host["address"],
            "name": host["name"],
            "group": host["group"],
            "os": host["os"],
            "online": online,
            "cpu": round(st["cpu"], 1) if online else None,
            "mem": round(st["mem"], 1) if online else None,
            "disk": round(st["disk"], 1) if online else None,
            "rx": round(st["rx"], 0) if online else None,
            "tx": round(st["tx"], 0) if online else None,
            "uptime": int(st["uptime"]) if online else None,
            "load1": round(st["cpu"] / 100.0 * host["cores"] * 0.7, 2) if online else None,
            "cores": host["cores"],
            "mem_total": host["mem_gb"] * 1024 ** 3,
            "disk_total": host["disk_gb"] * 1024 ** 3,
        })
    hosts.sort(key=lambda h: (not h["online"], -(h["cpu"] or 0)))
    alerts = _alerts(now)
    online_hosts = [h for h in hosts if h["online"]]
    avg_cpu = sum(h["cpu"] for h in online_hosts) / max(1, len(online_hosts))
    avg_mem = sum(h["mem"] for h in online_hosts) / max(1, len(online_hosts))
    return {
        "hosts": hosts,
        "alerts": alerts,
        "summary": {
            "total": len(hosts),
            "online": len(online_hosts),
            "offline": len(hosts) - len(online_hosts),
            "avg_cpu": round(avg_cpu, 1),
            "avg_mem": round(avg_mem, 1),
            "critical": len([a for a in alerts if a["severity"] == "critical"]),
            "warning": len([a for a in alerts if a["severity"] == "warning"]),
        },
        "timestamp": int(now * 1000),
        "mock": True,
    }


def _find(instance: str) -> Dict[str, Any]:
    for host in HOSTS:
        if host["address"] == instance or host["name"] == instance:
            return host
    raise KeyError(instance)


def _points(base: float, seed: int, start: int, end: int, step: int, amp: float) -> List[List[float]]:
    rnd = random.Random(seed)
    points: List[List[float]] = []
    t = start
    i = 0
    while t <= end:
        value = base + amp * math.sin(i / 9.0 + seed % 7) + rnd.uniform(-amp * 0.25, amp * 0.25)
        points.append([t * 1000, round(max(0.0, value), 2)])
        t += step
        i += 1
    return points


def host_detail(instance: str, seconds: int, step: int) -> Dict[str, Any]:
    now = int(time.time())
    host = _find(instance)
    st = _advance(host, time.time())
    start = now - seconds
    seed = sum(ord(c) for c in host["name"])
    if not st["online"]:
        series = {"cpu": [], "mem": [], "disk": [], "rx": [], "tx": [], "dread": [], "dwrite": []}
    else:
        series = {
            "cpu": _points(st["cpu"], seed, start, now, step, 9),
            "mem": _points(st["mem"], seed + 1, start, now, step, 5),
            "disk": _points(st["disk"], seed + 2, start, now, step, 0.8),
            "rx": _points(st["rx"] / 1e6, seed + 3, start, now, step, 1.6),
            "tx": _points(st["tx"] / 1e6, seed + 4, start, now, step, 0.7),
            "dread": _points(st["rx"] * 0.35 / 1e6, seed + 5, start, now, step, 0.8),
            "dwrite": _points(st["tx"] * 0.45 / 1e6, seed + 6, start, now, step, 0.6),
        }
    return {
        "host": {
            "instance": host["address"],
            "name": host["name"],
            "group": host["group"],
            "os": host["os"],
            "online": st["online"],
            "uptime": int(st["uptime"]) if st["online"] else None,
            "load1": round(st["cpu"] / 100.0 * host["cores"] * 0.7, 2) if st["online"] else None,
            "cores": host["cores"],
            "mem_total": host["mem_gb"] * 1024 ** 3,
            "disk_total": host["disk_gb"] * 1024 ** 3,
        },
        "series": series,
        "unit": {"cpu": "%", "mem": "%", "disk": "%", "rx": "MB/s", "tx": "MB/s", "dread": "MB/s", "dwrite": "MB/s"},
        "mock": True,
    }


def _probes_for(host: Dict[str, Any]) -> List[Dict[str, Any]]:
    probes: List[Dict[str, Any]] = [{"type": "icmp", "service": "ICMP 存活"}]
    if host["os"] == "windows":
        probes.append({"type": "tcp", "port": 3389, "service": "RDP 远程桌面"})
    else:
        probes.append({"type": "tcp", "port": 22, "service": "SSH 远程登录"})
    if host["group"] in ("Web 层", "网关层", "应用层"):
        probes.append({"type": "http", "port": 80, "path": "/", "service": "HTTP Web 服务"})
    if host["group"] == "数据层":
        probes.append({"type": "tcp", "port": 3306, "service": "MySQL 数据库"})
    return probes


def connectivity() -> Dict[str, Any]:
    now = time.time()
    rows: List[Dict[str, Any]] = []
    for host in HOSTS:
        st = _advance(host, now)
        for probe in _probes_for(host):
            online = st["online"]
            if probe["type"] == "icmp":
                target = host["address"]
            elif probe["type"] == "http":
                target = f"http://{host['address']}:{probe['port']}{probe['path']}"
            else:
                target = f"{host['address']}:{probe['port']}"
            rows.append({
                "id": f"{host['name']}:{probe['type']}",
                "host": host["name"],
                "target": target,
                "type": probe["type"],
                "service": ops.service_name(probe),
                "group": host["group"],
                "os": host["os"],
                "up": online,
                "latency_ms": round(st["latency"] + (0 if probe["type"] == "icmp" else 2.5), 1) if online else None,
                "availability": 100.0 if online else 0.0,
                "http_code": 200 if (online and probe["type"] == "http") else None,
            })
    return {"items": rows, "timestamp": int(now * 1000), "mock": True}


def list_hosts() -> Dict[str, Any]:
    out = []
    for host in HOSTS:
        out.append({
            "id": host["name"],
            "name": host["name"],
            "address": host["address"],
            "os": host["os"],
            "group": host["group"],
            "probes": _probes_for(host),
        })
    return {"hosts": out, "mock": True}


def add_host(payload: Dict[str, Any]) -> Dict[str, Any]:
    host = {
        "name": payload["name"],
        "address": payload["address"],
        "os": payload.get("os", "linux"),
        "group": payload.get("group") or "默认",
        "probes": payload.get("probes") or [{"type": "icmp"}],
    }
    host.update({"cpu": 25, "mem": 40, "disk": 35, "mem_gb": 8, "disk_gb": 200, "cores": 4})
    HOSTS.append(host)
    return {"host": host, "mock": True}


def remove_host(host_id: str) -> Dict[str, Any]:
    for host in HOSTS:
        if host["name"] == host_id:
            HOSTS.remove(host)
            STATE.pop(host_id, None)
            return {"deleted": host_id, "mock": True}
    return {"deleted": None, "mock": True}


# ---------------------------------------------------------------- 演示：批量导入 / 发现

def bulk_add(payload_hosts: List[Dict[str, Any]]) -> Dict[str, Any]:
    created, skipped, errors = [], [], []
    for item in payload_hosts:
        name = (item.get("name") or "").strip()
        address = (item.get("address") or "").strip()
        if not name or not address:
            errors.append({"name": name, "address": address, "reason": "名称或地址为空"})
            continue
        if any(h["name"] == name for h in HOSTS):
            skipped.append({"name": name, "reason": "名称已存在"})
            continue
        if any(h["address"] == address for h in HOSTS):
            skipped.append({"name": name, "reason": "地址已存在"})
            continue
        host = {
            "name": name,
            "address": address,
            "os": item.get("os") or "linux",
            "group": item.get("group") or "默认",
            "probes": item.get("probes") or [{"type": "icmp", "service": "ICMP 存活"}],
        }
        host.update({"cpu": 25, "mem": 40, "disk": 35, "mem_gb": 8, "disk_gb": 200, "cores": 4})
        HOSTS.append(host)
        created.append(name)
    return {"created": created, "skipped": skipped, "errors": errors, "mock": True}


def discover(cidr: str) -> Dict[str, Any]:
    network = ipaddress.ip_network(cidr.strip(), strict=False)
    hosts = list(network.hosts())
    found = []
    for offset, address in enumerate(hosts[:4]):
        if offset == 3:
            continue
        found.append({
            "address": str(address),
            "ports": [9100] if offset % 2 == 0 else [9100, 9182],
            "os_guess": "linux" if offset % 2 == 0 else "windows",
        })
    return {
        "cidr": cidr,
        "scanned": len(hosts),
        "found": found,
        "elapsed": 0.8,
        "mock": True,
    }


# ---------------------------------------------------------------- 演示：磁盘分区 / IO

def host_disk(instance: str) -> Dict[str, Any]:
    host = _find(instance)
    st = _advance(host, time.time())
    total = host["disk_gb"] * 1024 ** 3
    online = st["online"]
    seed = sum(ord(c) for c in host["name"])
    rnd = random.Random(seed)
    if host["os"] == "windows":
        mounts = ["C:", "D:", "E:"]
    else:
        mounts = ["/", "/var", "/data"]
    parts = []
    for index, mount in enumerate(mounts):
        used = max(0.0, min(99.0, st["disk"] + (index * 7 - 4) + rnd.uniform(-2, 2))) if online else 0.0
        size = total if index == 0 else total * (0.6 if index == 1 else 0.4)
        parts.append({
            "mount": mount,
            "used_pct": round(used, 1),
            "total": int(size),
            "avail": int(size * (100 - used) / 100),
        })
    read = st["rx"] * 0.35 / 1e6 if online else 0.0
    write = st["tx"] * 0.45 / 1e6 if online else 0.0
    return {
        "instance": host["address"],
        "partitions": parts,
        "io": {"read": round(read, 2), "write": round(write, 2)},
        "mock": True,
    }


# ---------------------------------------------------------------- 演示：容量预测 / 自诊断

def forecast(instance: str) -> Dict[str, Any]:
    host = _find(instance)
    st = _advance(host, time.time())
    seed = sum(ord(c) for c in host["name"])
    rnd = random.Random(seed)
    now = int(time.time())
    if not st["online"]:
        return {"instance": host["address"], "disk": ops.forecast_from_points([]),
                "mem": ops.forecast_from_points([]), "mock": True}
    disk_slope = round(0.06 + (seed % 9) * 0.05, 2)
    mem_slope = round(0.02 + (seed % 5) * 0.03, 2)
    disk_points = [[(now - (168 - i) * 3600) * 1000, round(max(0.0, st["disk"] - disk_slope * (168 - i) / 24.0), 2)]
                   for i in range(169)]
    mem_points = [[(now - (168 - i) * 3600) * 1000, round(max(0.0, st["mem"] - mem_slope * (168 - i) / 24.0), 2)]
                  for i in range(169)]
    # 少量噪声，让拟合更真实
    disk_points = [[ts, round(max(0.0, v + rnd.uniform(-0.3, 0.3)), 2)] for ts, v in disk_points]
    return {
        "instance": host["address"],
        "disk": ops.forecast_from_points(disk_points),
        "mem": ops.forecast_from_points(mem_points),
        "mock": True,
    }


def diagnose(instance: str) -> Dict[str, Any]:
    host = _find(instance)
    st = _advance(host, time.time())
    online = st["online"]
    steps = [
        {"key": "config", "label": "主机配置", "status": "ok", "detail": f"已登记 {host['address']}，分组 {host['group']}"},
    ]
    if online:
        steps.extend([
            {"key": "icmp", "label": "ICMP 连通", "status": "ok", "detail": f"延迟 {round(st['latency'], 1)} ms"},
            {"key": "exporter", "label": "采集器端口", "status": "ok",
             "detail": "windows_exporter 9182 可访问" if host["os"] == "windows" else "node_exporter 9100 可访问"},
            {"key": "metric", "label": "指标数据", "status": "ok", "detail": "最近 1 分钟有 CPU / 内存数据"},
        ])
        conclusion = "主机在线，采集链路正常。"
    else:
        steps.extend([
            {"key": "icmp", "label": "ICMP 连通", "status": "fail", "detail": "Ping 无响应，主机可能关机或网络不通"},
            {"key": "exporter", "label": "采集器端口", "status": "fail",
             "detail": "9182 连接被拒绝" if host["os"] == "windows" else "9100 连接被拒绝"},
            {"key": "metric", "label": "指标数据", "status": "skip", "detail": "主机不可达，跳过指标检查"},
        ])
        conclusion = "主机整体不可达：请先确认电源与网络，再检查防火墙规则与采集器服务。"
    return {"instance": host["address"], "steps": steps, "conclusion": conclusion, "mock": True}


# ---------------------------------------------------------------- 演示：报表

def report(seconds: int) -> Dict[str, Any]:
    now = int(time.time())
    rows = []
    total_alerts = 0
    for host in HOSTS:
        st = _advance(host, time.time())
        online = st["online"]
        seed = sum(ord(c) for c in host["name"])
        span = max(2, min(1440, seconds // 60))
        cpu_points = _points(host["cpu"], seed, now - seconds, now, max(60, seconds // span), 8.0) if online else []
        mem_points = _points(host["mem"], seed + 1, now - seconds, now, max(60, seconds // span), 4.0) if online else []
        cpu_vals = [p[1] for p in cpu_points]
        mem_vals = [p[1] for p in mem_points]
        alert_count = 1 if not online else (1 if host["cpu"] > 85 else 0) + (1 if host["mem"] > 90 else 0) + (1 if host["disk"] > 90 else 0)
        total_alerts += alert_count
        rows.append({
            "name": host["name"],
            "address": host["address"],
            "group": host["group"],
            "os": host["os"],
            "online": online,
            "avg_cpu": round(sum(cpu_vals) / len(cpu_vals), 1) if cpu_vals else None,
            "max_cpu": round(max(cpu_vals), 1) if cpu_vals else None,
            "avg_mem": round(sum(mem_vals) / len(mem_vals), 1) if mem_vals else None,
            "max_mem": round(max(mem_vals), 1) if mem_vals else None,
            "disk": round(st["disk"], 1) if online else None,
            "uptime": int(st["uptime"]) if online else None,
            "alerts": alert_count,
            "availability": 100.0 if online else 0.0,
        })
    online_rows = [r for r in rows if r["online"]]
    return {
        "range": "24h" if seconds <= 86400 else "7d",
        "generatedAt": int(time.time() * 1000),
        "hosts": rows,
        "summary": {
            "total": len(rows),
            "online": len(online_rows),
            "avg_cpu": round(sum(r["avg_cpu"] for r in online_rows) / max(1, len(online_rows)), 1),
            "avg_mem": round(sum(r["avg_mem"] for r in online_rows) / max(1, len(online_rows)), 1),
            "alerts": total_alerts,
            "availability": round(sum(r["availability"] for r in rows) / max(1, len(rows)), 1),
        },
        "mock": True,
    }
