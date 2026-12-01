"""系统资源查看器 · 后端 API

统一封装 Prometheus 查询，为前端提供：总览、主机详情、连通性、告警、主机管理。
未连接 Prometheus 时可用 MOCK=1 预览完整界面。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import auth
import history
import mock
import ops
import prom
from prom import PromError

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR.parent / "data"))
TARGETS_DIR = Path(os.getenv("TARGETS_DIR", BASE_DIR.parent / "deploy" / "prometheus" / "targets"))
WEB_DIST = Path(os.getenv("WEB_DIST", BASE_DIR.parent / "web" / "dist"))
MOCK = os.getenv("MOCK", "0") == "1"
HOSTS_FILE = DATA_DIR / "hosts.json"

RANGES = {
    "15m": (900, 15),
    "1h": (3600, 30),
    "6h": (21600, 60),
    "24h": (86400, 300),
    "7d": (604800, 1800),
}

DEFAULT_HOSTS: List[Dict[str, Any]] = [
    {"id": "web-01", "name": "web-01", "address": "10.10.1.11", "os": "linux", "group": "Web 层",
     "probes": [{"type": "icmp"}, {"type": "tcp", "port": 22}, {"type": "http", "port": 80, "path": "/"}]},
    {"id": "db-01", "name": "db-01", "address": "10.10.2.21", "os": "linux", "group": "数据层",
     "probes": [{"type": "icmp"}, {"type": "tcp", "port": 3306}]},
    {"id": "win-fs-01", "name": "win-fs-01", "address": "10.10.3.31", "os": "windows", "group": "文件服务器",
     "probes": [{"type": "icmp"}, {"type": "tcp", "port": 3389}]},
]


# ---------------------------------------------------------------- 主机配置存储

def load_hosts() -> List[Dict[str, Any]]:
    if not HOSTS_FILE.exists():
        return list(DEFAULT_HOSTS)
    try:
        payload = json.loads(HOSTS_FILE.read_text(encoding="utf-8"))
        hosts = payload.get("hosts", [])
        return hosts if isinstance(hosts, list) else []
    except (OSError, json.JSONDecodeError):
        return list(DEFAULT_HOSTS)


def save_hosts(hosts: List[Dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = HOSTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"hosts": hosts}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(HOSTS_FILE)


def probe_targets(hosts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按主机配置生成 blackbox 探测目标。"""
    rows: List[Dict[str, Any]] = []
    for host in hosts:
        for probe in host.get("probes", []):
            kind = probe.get("type")
            if kind == "icmp":
                target, module = host["address"], "icmp"
            elif kind == "http":
                target = f"{probe.get('scheme', 'http')}://{host['address']}:{probe.get('port', 80)}{probe.get('path', '/')}"
                module = "http"
            else:
                target, module = f"{host['address']}:{probe.get('port', 22)}", "tcp"
            rows.append({"targets": [target], "labels": {"host": host["name"], "group": host.get("group", "默认"), "module": module, "service": ops.service_name(probe)}}) 
    return rows


def sync_targets(hosts: List[Dict[str, Any]]) -> None:
    """把主机配置写成 Prometheus file_sd 文件，Prometheus 10s 内自动加载。"""
    TARGETS_DIR.mkdir(parents=True, exist_ok=True)
    node_rows = [
        {"targets": [h["address"]], "labels": {"host": h["name"], "group": h.get("group", "默认"), "os": h.get("os", "linux")}}
        for h in hosts
    ]
    for filename, rows in (("hosts.json", node_rows), ("probe.json", probe_targets(hosts))):
        path = TARGETS_DIR / filename
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


# ---------------------------------------------------------------- Prometheus 聚合

def _alerts_from_prom(raw: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for item in raw:
        labels = item.get("labels", {})
        ann = item.get("annotations", {})
        active = item.get("activeAt")
        try:
            ts = int(datetime.fromisoformat(active.replace("Z", "+00:00")).timestamp() * 1000) if active else 0
        except ValueError:
            ts = 0
        out.append({
            "name": labels.get("alertname", "Alert"),
            "severity": labels.get("severity", "info"),
            "host": labels.get("host") or labels.get("instance", ""),
            "instance": labels.get("instance", ""),
            "summary": ann.get("summary", labels.get("alertname", "")),
            "description": ann.get("description", ""),
            "activeAt": ts,
        })
    order = {"critical": 0, "warning": 1, "info": 2}
    out.sort(key=lambda a: order.get(a["severity"], 9))
    return out


async def real_overview() -> Dict[str, Any]:
    try:
        cpu, mem, disk, rx, tx, up, uptime, load, alerts = await asyncio.gather(
            prom.instant("max by (instance) (host:cpu_usage:percent)"),
            prom.instant("max by (instance) (host:mem_usage:percent)"),
            prom.instant("max by (instance) (host:disk_usage:percent)"),
            prom.instant("max by (instance) (host:net_rx_bytes:rate)"),
            prom.instant("max by (instance) (host:net_tx_bytes:rate)"),
            prom.instant("up{job=\"node\"}"),
            prom.instant("max by (instance) (host:uptime:seconds)"),
            prom.instant("max by (instance) (host:load1:ratio)"),
            prom.active_alerts(),
        )
    except PromError as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc

    cpu_m, mem_m, disk_m = prom.by_instance(cpu), prom.by_instance(mem), prom.by_instance(disk)
    rx_m, tx_m, up_m = prom.by_instance(rx), prom.by_instance(tx), prom.by_instance(up)
    uptime_m, load_m = prom.by_instance(uptime), prom.by_instance(load)

    hosts: List[Dict[str, Any]] = []
    for cfg in load_hosts():
        inst = cfg.get("address", "")
        online = up_m.get(inst, 0) >= 1
        hosts.append({
            "instance": inst,
            "name": cfg.get("name", inst),
            "group": cfg.get("group", "默认"),
            "os": cfg.get("os", "linux"),
            "online": online,
            "cpu": round(cpu_m[inst], 1) if online and inst in cpu_m else None,
            "mem": round(mem_m[inst], 1) if online and inst in mem_m else None,
            "disk": round(disk_m[inst], 1) if online and inst in disk_m else None,
            "rx": rx_m.get(inst) if online else None,
            "tx": tx_m.get(inst) if online else None,
            "uptime": int(uptime_m[inst]) if online and inst in uptime_m else None,
            "load1": round(load_m[inst], 2) if inst in load_m else None,
            "cores": cfg.get("cores"),
            "mem_total": cfg.get("mem_total"),
            "disk_total": cfg.get("disk_total"),
        })
    hosts.sort(key=lambda h: (not h["online"], -(h["cpu"] or 0)))
    online_hosts = [h for h in hosts if h["online"]]
    alerts_out = _alerts_from_prom(alerts)
    cpu_values = [h["cpu"] for h in online_hosts if h["cpu"] is not None]
    mem_values = [h["mem"] for h in online_hosts if h["mem"] is not None]
    return {
        "hosts": hosts,
        "alerts": alerts_out,
        "summary": {
            "total": len(hosts),
            "online": len(online_hosts),
            "offline": len(hosts) - len(online_hosts),
            "avg_cpu": round(sum(cpu_values) / len(cpu_values), 1) if cpu_values else 0.0,
            "avg_mem": round(sum(mem_values) / len(mem_values), 1) if mem_values else 0.0,
            "critical": len([a for a in alerts_out if a["severity"] == "critical"]),
            "warning": len([a for a in alerts_out if a["severity"] == "warning"]),
        },
        "timestamp": int(time.time() * 1000),
        "mock": False,
    }


async def real_detail(instance: str, seconds: int, step: int) -> Dict[str, Any]:
    cfg = next((h for h in load_hosts() if h.get("address") == instance), None)
    if cfg is None:
        raise HTTPException(status_code=404, detail="主机不存在")

    end = int(time.time())
    start = end - seconds
    selector = f'{{instance="{instance}"}}'
    queries = {
        "cpu": f"max by (instance) (host:cpu_usage:percent{selector})",
        "mem": f"max by (instance) (host:mem_usage:percent{selector})",
        "disk": f"max by (instance) (host:disk_usage:percent{selector})",
        "rx": f"max by (instance) (host:net_rx_bytes:rate{selector})",
        "tx": f"max by (instance) (host:net_tx_bytes:rate{selector})",
        "dread": f"max by (instance) (host:disk_read_bytes:rate{selector})",
        "dwrite": f"max by (instance) (host:disk_write_bytes:rate{selector})",
    }
    try:
        results = await asyncio.gather(*(prom.query_range(q, start, end, step) for q in queries.values()))
        uptime_raw, load_raw = await asyncio.gather(
            prom.instant(f"max by (instance) (host:uptime:seconds{selector})"),
            prom.instant(f"max by (instance) (host:load1:ratio{selector})"),
        )
    except PromError as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc

    series: Dict[str, List[List[float]]] = {}
    for name, result in zip(queries.keys(), results):
        points = prom.series_to_points(result[0]) if result else []
        if name in ("rx", "tx", "dread", "dwrite"):
            points = [[ts, round(v / 1e6, 3)] for ts, v in points]
        series[name] = points

    uptime_m, load_m = prom.by_instance(uptime_raw), prom.by_instance(load_raw)
    return {
        "host": {
            "instance": instance,
            "name": cfg.get("name", instance),
            "group": cfg.get("group", "默认"),
            "os": cfg.get("os", "linux"),
            "online": instance in load_m or bool(series["cpu"]),
            "uptime": int(uptime_m[instance]) if instance in uptime_m else None,
            "load1": round(load_m[instance], 2) if instance in load_m else None,
            "cores": cfg.get("cores"),
            "mem_total": cfg.get("mem_total"),
            "disk_total": cfg.get("disk_total"),
        },
        "series": series,
        "unit": {"cpu": "%", "mem": "%", "disk": "%", "rx": "MB/s", "tx": "MB/s", "dread": "MB/s", "dwrite": "MB/s"},
        "mock": False,
    }


async def real_connectivity() -> Dict[str, Any]:
    try:
        success, duration, availability, http_code = await asyncio.gather(
            prom.instant('probe_success{job="blackbox"}'),
            prom.instant('probe_duration_seconds{job="blackbox"} * 1000'),
            prom.instant('avg_over_time(probe_success{job="blackbox"}[5m]) * 100'),
            prom.instant('probe_http_status_code{job="blackbox"}'),
        )
    except PromError as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc

    latency = {i["metric"].get("instance"): float(i["value"][1]) for i in duration if i.get("value")}
    avail = {i["metric"].get("instance"): float(i["value"][1]) for i in availability if i.get("value")}
    codes = {i["metric"].get("instance"): int(float(i["value"][1])) for i in http_code if i.get("value")}

    items: List[Dict[str, Any]] = []
    for item in success:
        labels = item.get("metric", {})
        inst = labels.get("instance", "")
        host, _, target = inst.partition("/")
        value = item.get("value")
        items.append({
            "id": inst,
            "host": labels.get("host", host),
            "target": target or inst,
            "type": labels.get("module", "icmp"),
            "service": labels.get("service") or labels.get("module", "icmp"),
            "group": labels.get("group", "默认"),
            "os": labels.get("os", ""),
            "up": bool(value and float(value[1]) >= 1),
            "latency_ms": round(latency[inst], 1) if inst in latency else None,
            "availability": round(avail.get(inst, 0.0), 1),
            "http_code": codes.get(inst),
        })
    items.sort(key=lambda r: (r["up"], r["host"]))
    return {"items": items, "timestamp": int(time.time() * 1000), "mock": False}


# ---------------------------------------------------------------- 派生视图

def compute_groups(hosts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按分组汇总在线率与资源水位，供总览「分组健康度」使用。"""
    buckets: Dict[str, Dict[str, Any]] = {}
    for host in hosts:
        name = host.get("group") or "默认"
        b = buckets.setdefault(name, {"total": 0, "online": 0, "cpu_sum": 0.0, "cpu_n": 0,
                                      "mem_sum": 0.0, "mem_n": 0, "warn": 0})
        b["total"] += 1
        if host.get("online"):
            b["online"] += 1
            if host.get("cpu") is not None:
                b["cpu_sum"] += float(host["cpu"])
                b["cpu_n"] += 1
            if host.get("mem") is not None:
                b["mem_sum"] += float(host["mem"])
                b["mem_n"] += 1
        if (
            not host.get("online")
            or (host.get("cpu") or 0) >= 75
            or (host.get("mem") or 0) >= 75
            or (host.get("disk") or 0) >= 90
        ):
            b["warn"] += 1
    out: List[Dict[str, Any]] = []
    for name, b in buckets.items():
        avg_cpu = round(b["cpu_sum"] / b["cpu_n"], 1) if b["cpu_n"] else 0.0
        avg_mem = round(b["mem_sum"] / b["mem_n"], 1) if b["mem_n"] else 0.0
        base = 100.0 * b["online"] / max(1, b["total"])
        penalty = min(40.0, max(0.0, avg_cpu - 70) * 0.8 + max(0.0, avg_mem - 75) * 1.0)
        health = max(0, min(100, round(base - penalty)))
        level = "ok" if health >= 90 else "warn" if health >= 70 else "danger"
        out.append({
            "name": name,
            "total": b["total"],
            "online": b["online"],
            "warn": b["warn"],
            "avg_cpu": avg_cpu,
            "avg_mem": avg_mem,
            "health": health,
            "level": level,
        })
    out.sort(key=lambda g: (g["health"], g["name"]))
    return out


def apply_silences(payload: Dict[str, Any]) -> Dict[str, Any]:
    """把静默状态打到告警上，并从汇总里剔除被静默的告警。"""
    silenced_hosts = set(history.active_silence_hosts())
    alerts = payload.get("alerts", [])
    for alert in alerts:
        alert["silenced"] = (alert.get("host") or alert.get("instance")) in silenced_hosts
    active = [a for a in alerts if not a.get("silenced")]
    summary = payload.setdefault("summary", {})
    summary["critical"] = len([a for a in active if a.get("severity") == "critical"])
    summary["warning"] = len([a for a in active if a.get("severity") == "warning"])
    summary["silenced"] = len(alerts) - len(active)
    return payload


def group_services(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for item in items:
        name = item.get("service") or item.get("type") or "未命名服务"
        b = buckets.setdefault(name, {"total": 0, "up": 0, "avail_sum": 0.0,
                                      "lat_sum": 0.0, "lat_n": 0, "targets": []})
        b["total"] += 1
        if item.get("up"):
            b["up"] += 1
        b["avail_sum"] += float(item.get("availability") or 0)
        if item.get("up") and item.get("latency_ms") is not None:
            b["lat_sum"] += float(item["latency_ms"])
            b["lat_n"] += 1
        b["targets"].append({
            "host": item.get("host"),
            "target": item.get("target"),
            "group": item.get("group"),
            "up": bool(item.get("up")),
            "latency_ms": item.get("latency_ms"),
            "availability": item.get("availability", 0),
        })
    out: List[Dict[str, Any]] = []
    for name, b in buckets.items():
        out.append({
            "name": name,
            "total": b["total"],
            "up": b["up"],
            "down": b["total"] - b["up"],
            "availability": round(b["avail_sum"] / max(1, b["total"]), 1),
            "avg_latency": round(b["lat_sum"] / b["lat_n"], 1) if b["lat_n"] else None,
            "targets": sorted(b["targets"], key=lambda t: (t["up"], t["host"] or "")),
        })
    out.sort(key=lambda s: (-s["down"], s["name"]))
    return out


def _partition_rows(avail: List[Dict[str, Any]], size: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """把文件系统可用/总量两段查询拼成分区列表。"""
    rows: Dict[str, Dict[str, float]] = {}
    for result, key in ((avail, "avail"), (size, "size")):
        for item in result:
            if not item.get("value"):
                continue
            mount = item.get("metric", {}).get("mountpoint") or item.get("metric", {}).get("volume")
            if not mount:
                continue
            try:
                rows.setdefault(mount, {})[key] = float(item["value"][1])
            except (TypeError, ValueError):
                continue
    out: List[Dict[str, Any]] = []
    for mount, data in rows.items():
        total = data.get("size", 0.0)
        if total <= 0:
            continue
        used = 100 * (1 - data.get("avail", 0.0) / total)
        out.append({
            "mount": mount,
            "used_pct": round(max(0.0, min(100.0, used)), 1),
            "total": int(total),
            "avail": int(data.get("avail", 0.0)),
        })
    out.sort(key=lambda r: r["mount"])
    return out


def _first_value(result: List[Dict[str, Any]]) -> Optional[float]:
    for item in result:
        if item.get("value"):
            try:
                return float(item["value"][1])
            except (TypeError, ValueError):
                continue
    return None


# ---------------------------------------------------------------- 真实数据扩展查询

async def real_host_disk(instance: str) -> Dict[str, Any]:
    if not any(h.get("address") == instance for h in load_hosts()):
        raise HTTPException(status_code=404, detail="主机不存在")
    linux_filter = 'fstype!~"tmpfs|devtmpfs|overlay|squashfs|ramfs|autofs",mountpoint!=""'
    try:
        lav, lsz, wav, wsz, read, write = await asyncio.gather(
            prom.instant(f'node_filesystem_avail_bytes{{instance="{instance}",{linux_filter}}}'),
            prom.instant(f'node_filesystem_size_bytes{{instance="{instance}",{linux_filter}}}'),
            prom.instant(f'windows_logical_disk_free_bytes{{instance="{instance}"}}'),
            prom.instant(f'windows_logical_disk_size_bytes{{instance="{instance}"}}'),
            prom.instant(f'max by (instance) (host:disk_read_bytes:rate{{instance="{instance}"}})'),
            prom.instant(f'max by (instance) (host:disk_write_bytes:rate{{instance="{instance}"}})'),
        )
    except PromError as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc
    partitions = _partition_rows(lav, lsz) or _partition_rows(wav, wsz)
    read_v, write_v = prom.by_instance(read), prom.by_instance(write)
    return {
        "instance": instance,
        "partitions": partitions,
        "io": {
            "read": round(read_v.get(instance, 0.0) / 1e6, 2),
            "write": round(write_v.get(instance, 0.0) / 1e6, 2),
        },
        "mock": False,
    }


async def real_forecast(instance: str) -> Dict[str, Any]:
    if not any(h.get("address") == instance for h in load_hosts()):
        raise HTTPException(status_code=404, detail="主机不存在")
    end = int(time.time())
    start = end - 7 * 86400
    try:
        disk, mem = await asyncio.gather(
            prom.query_range(f'max by (instance) (host:disk_usage:percent{{instance="{instance}"}})', start, end, 1800),
            prom.query_range(f'max by (instance) (host:mem_usage:percent{{instance="{instance}"}})', start, end, 1800),
        )
    except PromError as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc
    disk_points = prom.series_to_points(disk[0]) if disk else []
    mem_points = prom.series_to_points(mem[0]) if mem else []
    return {
        "instance": instance,
        "disk": ops.forecast_from_points(disk_points),
        "mem": ops.forecast_from_points(mem_points),
        "mock": False,
    }


async def real_diagnose(instance: str) -> Dict[str, Any]:
    cfg = next((h for h in load_hosts() if h.get("address") == instance), None)
    if cfg is None:
        raise HTTPException(status_code=404, detail="主机不存在")
    name = cfg.get("name", instance)

    async def safe(expr: str):
        try:
            return await prom.instant(expr)
        except PromError:
            return None

    icmp, exporter, cpu = await asyncio.gather(
        safe(f'probe_success{{job="blackbox",host="{name}",module="icmp"}}'),
        safe(f'up{{job="node",instance="{instance}"}}'),
        safe(f'max by (instance) (host:cpu_usage:percent{{instance="{instance}"}})'),
    )

    steps: List[Dict[str, Any]] = [
        {"key": "config", "label": "主机配置", "status": "ok",
         "detail": f"已登记 {instance}，分组 {cfg.get('group', '默认')}"},
    ]
    icmp_v = _first_value(icmp) if icmp is not None else None
    up_v = _first_value(exporter) if exporter is not None else None
    cpu_v = _first_value(cpu) if cpu is not None else None

    if icmp is None:
        steps.append({"key": "icmp", "label": "ICMP 连通", "status": "warn", "detail": "未配置 ICMP 探测或 Prometheus 不可用"})
    else:
        steps.append({"key": "icmp", "label": "ICMP 连通",
                      "status": "ok" if (icmp_v or 0) >= 1 else "fail",
                      "detail": "Ping 正常" if (icmp_v or 0) >= 1 else "Ping 无响应，主机可能关机或网络不通"})

    if exporter is None:
        steps.append({"key": "exporter", "label": "采集器状态", "status": "warn", "detail": "无法查询采集器抓取状态"})
    else:
        ok_exporter = (up_v or 0) >= 1
        steps.append({"key": "exporter", "label": "采集器状态",
                      "status": "ok" if ok_exporter else "fail",
                      "detail": "采集器抓取正常" if ok_exporter else "抓取失败：进程未运行、端口被防火墙拦截或地址不通"})

    if cpu is None:
        steps.append({"key": "metric", "label": "指标数据", "status": "warn", "detail": "无法查询指标"})
    else:
        has_metric = cpu_v is not None
        steps.append({"key": "metric", "label": "指标数据",
                      "status": "ok" if has_metric else "fail",
                      "detail": "最近有 CPU 数据" if has_metric else "没有 CPU 指标，采集器可能版本不匹配"})

    if (icmp_v or 0) < 1 and (up_v or 0) < 1 and icmp is not None and exporter is not None:
        conclusion = "主机整体不可达：请先确认电源与网络，再检查采集器是否安装。"
    elif (icmp_v or 0) >= 1 and (up_v or 0) < 1:
        conclusion = "网络可达但采集器异常：请登录主机检查 exporter 服务与防火墙端口。"
    elif (up_v or 0) >= 1 and cpu_v is None:
        conclusion = "采集器在线但缺少指标：请核对 exporter 版本与采集规则。"
    else:
        conclusion = "采集链路正常。"
    return {"instance": instance, "steps": steps, "conclusion": conclusion, "mock": False}


async def real_report(seconds: int) -> Dict[str, Any]:
    window = "24h" if seconds <= 86400 else "7d"
    try:
        avg_cpu, max_cpu, avg_mem, max_mem, disk, uptime, avail = await asyncio.gather(
            prom.instant(f"avg_over_time(host:cpu_usage:percent[{window}])"),
            prom.instant(f"max_over_time(host:cpu_usage:percent[{window}])"),
            prom.instant(f"avg_over_time(host:mem_usage:percent[{window}])"),
            prom.instant(f"max_over_time(host:mem_usage:percent[{window}])"),
            prom.instant("max by (instance) (host:disk_usage:percent)"),
            prom.instant("max by (instance) (host:uptime:seconds)"),
            prom.instant(f'avg by (host) (avg_over_time(probe_success{{job="blackbox"}}[{window}])) * 100'),
        )
    except PromError as exc:
        raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc

    avg_cpu_m = prom.by_instance(avg_cpu)
    max_cpu_m = prom.by_instance(max_cpu)
    avg_mem_m = prom.by_instance(avg_mem)
    max_mem_m = prom.by_instance(max_mem)
    disk_m = prom.by_instance(disk)
    uptime_m = prom.by_instance(uptime)
    avail_m: Dict[str, float] = {}
    for item in avail:
        host = item.get("metric", {}).get("host")
        if host and item.get("value"):
            try:
                avail_m[host] = float(item["value"][1])
            except (TypeError, ValueError):
                continue
    alert_counts = history.alert_counts_by_host(seconds)

    rows: List[Dict[str, Any]] = []
    for cfg in load_hosts():
        inst = cfg.get("address", "")
        name = cfg.get("name", inst)
        has_data = inst in avg_cpu_m
        rows.append({
            "name": name,
            "address": inst,
            "group": cfg.get("group", "默认"),
            "os": cfg.get("os", "linux"),
            "online": has_data,
            "avg_cpu": round(avg_cpu_m[inst], 1) if inst in avg_cpu_m else None,
            "max_cpu": round(max_cpu_m[inst], 1) if inst in max_cpu_m else None,
            "avg_mem": round(avg_mem_m[inst], 1) if inst in avg_mem_m else None,
            "max_mem": round(max_mem_m[inst], 1) if inst in max_mem_m else None,
            "disk": round(disk_m[inst], 1) if inst in disk_m else None,
            "uptime": int(uptime_m[inst]) if inst in uptime_m else None,
            "alerts": alert_counts.get(name, 0),
            "availability": round(avail_m.get(name, 0.0), 1),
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
            "alerts": sum(r["alerts"] for r in rows),
            "availability": round(sum(r["availability"] for r in rows) / max(1, len(rows)), 1),
        },
        "mock": False,
    }


# ---------------------------------------------------------------- 告警巡检

ACTIVE_ALERTS: Dict[str, Dict[str, Any]] = {}


async def current_alerts() -> List[Dict[str, Any]]:
    if MOCK:
        return mock.overview()["alerts"]
    return _alerts_from_prom(await prom.active_alerts())


async def watch_loop() -> None:
    """每 15 秒对齐活跃告警：记录起止、推送通知。"""
    tick = 0
    while True:
        try:
            alerts = await current_alerts()
            silenced = set(history.active_silence_hosts())
            current = set()
            for alert in alerts:
                fp = history.fingerprint(alert)
                current.add(fp)
                if fp not in ACTIVE_ALERTS:
                    alert_id = history.open_alert(alert)
                    ACTIVE_ALERTS[fp] = {"id": alert_id, "alert": alert}
                    if (alert.get("host") or alert.get("instance")) not in silenced:
                        asyncio.create_task(ops.push_notification(alert, "alert"))
            for fp in list(ACTIVE_ALERTS):
                if fp in current:
                    continue
                last = ACTIVE_ALERTS.pop(fp)
                history.close_alert(fp)
                recovery = dict(last["alert"])
                recovery.update({
                    "name": recovery.get("name", ""),
                    "severity": "info",
                    "summary": f"{recovery.get('summary', '')}（已恢复）",
                })
                asyncio.create_task(ops.push_notification(recovery, "recovered"))
            tick += 1
            if tick % 240 == 0:
                history.prune_silences()
        except Exception as exc:  # 后台巡检失败不应中断服务
            print(f"[watch] 告警巡检失败：{type(exc).__name__}: {exc}")
        await asyncio.sleep(15)


# ---------------------------------------------------------------- FastAPI

@asynccontextmanager
async def lifespan(_: FastAPI):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not HOSTS_FILE.exists():
        save_hosts(DEFAULT_HOSTS)
    if not MOCK:
        sync_targets(load_hosts())
    history.init()
    warning = auth.ensure_default_user()
    if warning:
        print(warning)
    task = asyncio.create_task(watch_loop())
    yield
    task.cancel()


app = FastAPI(title="系统资源查看器", version="1.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PUBLIC_API = {"/api/health", "/api/login", "/api/logout", "/api/session"}


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and request.method != "OPTIONS":
        user = auth.user_from_request(request)
        request.state.user = user
        if path not in PUBLIC_API and not user:
            return JSONResponse({"detail": "请先登录"}, status_code=401)
    return await call_next(request)


class ProbeIn(BaseModel):
    type: str = Field(pattern="^(icmp|tcp|http)$")
    port: Optional[int] = Field(default=None, ge=1, le=65535)
    path: Optional[str] = None
    scheme: Optional[str] = None
    service: Optional[str] = Field(default=None, max_length=32)


class HostIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    address: str = Field(min_length=1, max_length=128)
    os: str = Field(default="linux", pattern="^(linux|windows)$")
    group: str = Field(default="默认", max_length=32)
    probes: List[ProbeIn] = Field(default_factory=lambda: [ProbeIn(type="icmp")])


class BulkIn(BaseModel):
    hosts: List[HostIn] = Field(default_factory=list)


class DiscoverIn(BaseModel):
    cidr: str = Field(min_length=3, max_length=32)


class SilenceIn(BaseModel):
    host: str = Field(min_length=1, max_length=64)
    minutes: int = Field(default=60, ge=1, le=10080)
    note: str = Field(default="", max_length=200)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class RuleIn(BaseModel):
    cpu_percent: int = Field(ge=1, le=100)
    mem_percent: int = Field(ge=1, le=100)
    disk_percent: int = Field(ge=1, le=100)
    probe_fail_seconds: int = Field(ge=10, le=3600)
    latency_ms: int = Field(ge=50, le=60000)


class NotifyIn(BaseModel):
    enabled: bool = False
    webhook_url: str = Field(default="", max_length=512)
    min_severity: str = Field(default="warning", pattern="^(critical|warning|info)$")
    include_recovered: bool = True
    email: Dict[str, Any] = Field(default_factory=dict)


class UserIn(BaseModel):
    username: str = Field(min_length=2, max_length=32, pattern="^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=64)
    role: str = Field(default="viewer", pattern="^(admin|operator|viewer)$")


class UserUpdateIn(BaseModel):
    password: Optional[str] = Field(default=None, min_length=6, max_length=64)
    role: Optional[str] = Field(default=None, pattern="^(admin|operator|viewer)$")


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "mock": MOCK,
        "prom_url": prom.PROM_URL,
        "version": "1.1.0",
        "auth": "disabled" if auth.AUTH_DISABLED else "enabled",
    }


# ---------------------------------------------------------------- 登录 / 会话

@app.get("/api/session")
async def session_info(request: Request):
    user = getattr(request.state, "user", None) or auth.user_from_request(request)
    return {"user": user, "auth_disabled": auth.AUTH_DISABLED}


@app.post("/api/login")
async def login(payload: LoginIn, request: Request, response: Response):
    user = auth.authenticate(payload.username, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    auth.set_cookie(response, user["username"])
    request.state.user = auth.public_user(user)
    auth.audit(request, "login", user["username"], "登录成功")
    return {"user": auth.public_user(user), "mock": MOCK}


@app.post("/api/logout")
async def logout(request: Request, response: Response):
    auth.audit(request, "logout", "", "退出登录")
    auth.clear_cookie(response)
    return {"ok": True}


# ---------------------------------------------------------------- 总览 / 详情

@app.get("/api/overview")
async def overview(request: Request):
    auth.require_user(request)
    payload = mock.overview() if MOCK else await real_overview()
    apply_silences(payload)
    payload["groups"] = compute_groups(payload.get("hosts", []))
    return payload


@app.get("/api/host-detail")
async def host_detail(request: Request, instance: str, range: str = "1h"):
    auth.require_user(request)
    seconds, step = RANGES.get(range, RANGES["1h"])
    if MOCK:
        try:
            return mock.host_detail(instance, seconds, step)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="主机不存在") from exc
    return await real_detail(instance, seconds, step)


@app.get("/api/host-disk")
async def host_disk(request: Request, instance: str):
    auth.require_user(request)
    if MOCK:
        try:
            return mock.host_disk(instance)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="主机不存在") from exc
    return await real_host_disk(instance)


@app.get("/api/host-forecast")
async def host_forecast(request: Request, instance: str):
    auth.require_user(request)
    if MOCK:
        try:
            return mock.forecast(instance)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="主机不存在") from exc
    return await real_forecast(instance)


@app.get("/api/host-diagnose")
async def host_diagnose(request: Request, instance: str):
    auth.require_user(request)
    if MOCK:
        try:
            return mock.diagnose(instance)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="主机不存在") from exc
    return await real_diagnose(instance)


# ---------------------------------------------------------------- 连通性 / 服务

@app.get("/api/connectivity")
async def connectivity(request: Request):
    auth.require_user(request)
    return mock.connectivity() if MOCK else await real_connectivity()


@app.get("/api/services")
async def services(request: Request):
    auth.require_user(request)
    payload = mock.connectivity() if MOCK else await real_connectivity()
    return {
        "services": group_services(payload.get("items", [])),
        "timestamp": payload.get("timestamp"),
        "mock": payload.get("mock", MOCK),
    }


# ---------------------------------------------------------------- 告警 / 历史 / 静默

@app.get("/api/alerts")
async def alerts(request: Request):
    auth.require_user(request)
    if MOCK:
        alerts_list = mock.overview()["alerts"]
    else:
        try:
            alerts_list = _alerts_from_prom(await prom.active_alerts())
        except PromError as exc:
            raise HTTPException(status_code=503, detail=f"Prometheus 不可用：{exc}") from exc
    silenced = set(history.active_silence_hosts())
    for alert in alerts_list:
        alert["silenced"] = (alert.get("host") or alert.get("instance")) in silenced
    return {"alerts": alerts_list, "mock": MOCK}


@app.get("/api/alert-history")
async def alert_history(request: Request, range: str = "24h"):
    auth.require_user(request)
    seconds = RANGES.get(range, (86400, 300))[0]
    return {"items": history.list_history(seconds), "mock": MOCK}


@app.get("/api/silences")
async def list_silences(request: Request):
    auth.require_user(request)
    return {"items": history.list_silences(), "mock": MOCK}


@app.post("/api/silences", status_code=201)
async def create_silence(payload: SilenceIn, request: Request):
    user = auth.require_role(request, "operator")
    item = history.add_silence(payload.host.strip(), payload.minutes, payload.note.strip(), user["username"])
    auth.audit(request, "silence.create", payload.host, f"{payload.minutes} 分钟 {payload.note}".strip())
    return {"silence": item, "mock": MOCK}


@app.delete("/api/silences/{silence_id}")
async def delete_silence(silence_id: int, request: Request):
    auth.require_role(request, "operator")
    if not history.delete_silence(silence_id):
        raise HTTPException(status_code=404, detail="静默记录不存在")
    auth.audit(request, "silence.delete", str(silence_id), "")
    return {"deleted": silence_id, "mock": MOCK}


# ---------------------------------------------------------------- 主机管理

@app.get("/api/hosts")
async def list_hosts(request: Request):
    auth.require_user(request)
    if MOCK:
        return mock.list_hosts()
    return {"hosts": load_hosts(), "mock": False}


@app.post("/api/hosts", status_code=201)
async def create_host(payload: HostIn, request: Request):
    auth.require_role(request, "operator")
    if MOCK:
        if any(h["name"] == payload.name for h in mock.HOSTS):
            raise HTTPException(status_code=409, detail="主机名称已存在")
        result = mock.add_host(payload.model_dump())
        auth.audit(request, "host.create", payload.name, payload.address)
        return result
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", payload.address):
        raise HTTPException(status_code=400, detail="地址格式不合法，示例：10.10.1.11")
    hosts = load_hosts()
    if any(h.get("name") == payload.name for h in hosts):
        raise HTTPException(status_code=409, detail="主机名称已存在")
    if any(h.get("address") == payload.address for h in hosts):
        raise HTTPException(status_code=409, detail="该地址已添加")
    host = {"id": payload.name, **payload.model_dump(exclude_none=True)}
    hosts.append(host)
    save_hosts(hosts)
    sync_targets(hosts)
    auth.audit(request, "host.create", payload.name, payload.address)
    return {"host": host, "mock": False}


@app.post("/api/hosts/bulk", status_code=201)
async def bulk_import(payload: BulkIn, request: Request):
    auth.require_role(request, "operator")
    if not payload.hosts:
        raise HTTPException(status_code=400, detail="没有可导入的主机")
    if MOCK:
        result = mock.bulk_add([h.model_dump(exclude_none=True) for h in payload.hosts])
        auth.audit(request, "host.bulk", f"{len(result['created'])} 台", "批量导入")
        return result

    hosts = load_hosts()
    names = {h.get("name") for h in hosts}
    addresses = {h.get("address") for h in hosts}
    created: List[str] = []
    skipped: List[Dict[str, str]] = []
    errors: List[Dict[str, str]] = []
    for item in payload.hosts:
        name = item.name.strip()
        address = item.address.strip()
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", address):
            errors.append({"name": name, "address": address, "reason": "地址格式不合法"})
            continue
        if name in names:
            skipped.append({"name": name, "reason": "名称已存在"})
            continue
        if address in addresses:
            skipped.append({"name": name, "reason": "地址已存在"})
            continue
        probes = [p.model_dump(exclude_none=True) for p in item.probes] or [{"type": "icmp"}]
        hosts.append({
            "id": name,
            "name": name,
            "address": address,
            "os": item.os,
            "group": item.group or "默认",
            "probes": probes,
        })
        names.add(name)
        addresses.add(address)
        created.append(name)
    if created:
        save_hosts(hosts)
        sync_targets(hosts)
    auth.audit(request, "host.bulk", f"{len(created)} 台", "批量导入")
    return {"created": created, "skipped": skipped, "errors": errors, "mock": False}


@app.post("/api/discover")
async def discover(payload: DiscoverIn, request: Request):
    auth.require_role(request, "operator")
    if MOCK:
        try:
            return mock.discover(payload.cidr)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        return await ops.scan_cidr(payload.cidr)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/hosts/{host_id}")
async def delete_host(host_id: str, request: Request):
    auth.require_role(request, "operator")
    if MOCK:
        result = mock.remove_host(host_id)
        auth.audit(request, "host.delete", host_id, "")
        return result
    hosts = load_hosts()
    remain = [h for h in hosts if h.get("id") != host_id and h.get("name") != host_id]
    if len(remain) == len(hosts):
        raise HTTPException(status_code=404, detail="主机不存在")
    save_hosts(remain)
    sync_targets(remain)
    auth.audit(request, "host.delete", host_id, "")
    return {"deleted": host_id, "mock": False}


# ---------------------------------------------------------------- 报表

@app.get("/api/report")
async def report(request: Request, range: str = "24h"):
    auth.require_user(request)
    seconds = 604800 if range == "7d" else 86400
    return mock.report(seconds) if MOCK else await real_report(seconds)


# ---------------------------------------------------------------- 告警规则 / 通知

def _masked_notify(cfg: Dict[str, Any]) -> Dict[str, Any]:
    email = dict(cfg.get("email") or {})
    email["has_password"] = bool(email.get("password"))
    email["password"] = ""
    out = dict(cfg)
    out["email"] = email
    return out


@app.get("/api/alert-rules")
async def get_alert_rules(request: Request):
    auth.require_role(request, "admin")
    return {"config": ops.load_rules(), "file": str(ops.RULES_FILE), "mock": MOCK}


@app.put("/api/alert-rules")
async def put_alert_rules(payload: RuleIn, request: Request):
    auth.require_role(request, "admin")
    cfg = ops.save_rules(payload.model_dump())
    path = ops.write_alerts(cfg)
    reloaded, error = await ops.reload_prometheus()
    auth.audit(request, "rules.update", str(path), f"CPU>{cfg['cpu_percent']}% 内存>{cfg['mem_percent']}% 磁盘>{cfg['disk_percent']}%")
    return {"config": cfg, "file": str(path), "reloaded": reloaded, "reload_error": error, "mock": MOCK}


@app.get("/api/notify-settings")
async def get_notify_settings(request: Request):
    auth.require_role(request, "admin")
    return {"config": _masked_notify(ops.load_notify()), "mock": MOCK}


@app.put("/api/notify-settings")
async def put_notify_settings(payload: NotifyIn, request: Request):
    auth.require_role(request, "admin")
    data = payload.model_dump()
    email = dict(data.get("email") or {})
    if not email.get("password"):
        email.pop("password", None)
    data["email"] = email
    cfg = ops.save_notify(data)
    auth.audit(request, "notify.update", cfg.get("webhook_url", ""), "开启" if cfg.get("enabled") else "关闭")
    return {"config": _masked_notify(cfg), "mock": MOCK}


@app.post("/api/notify-test")
async def notify_test(payload: NotifyIn, request: Request):
    auth.require_role(request, "admin")
    data = payload.model_dump()
    email = dict(data.get("email") or {})
    if not email.get("password"):
        email["password"] = (ops.load_notify().get("email") or {}).get("password", "")
    data["email"] = email
    result = await ops.test_notification(data)
    auth.audit(request, "notify.test", data.get("webhook_url", ""), "测试推送")
    return {"result": result, "mock": MOCK}


# ---------------------------------------------------------------- 用户 / 审计

@app.get("/api/users")
async def list_users(request: Request):
    auth.require_role(request, "admin")
    return {"users": [auth.public_user(u) for u in auth.load_users()], "mock": MOCK}


@app.post("/api/users", status_code=201)
async def create_user(payload: UserIn, request: Request):
    auth.require_role(request, "admin")
    if auth.find_user(payload.username):
        raise HTTPException(status_code=409, detail="用户名已存在")
    users = auth.load_users()
    users.append({
        "username": payload.username,
        "password": auth.hash_password(payload.password),
        "role": payload.role,
        "created": int(time.time() * 1000),
    })
    auth.save_users(users)
    auth.audit(request, "user.create", payload.username, payload.role)
    return {"user": {"username": payload.username, "role": payload.role, "role_label": auth.ROLE_LABEL.get(payload.role, payload.role)}, "mock": MOCK}


@app.put("/api/users/{username}")
async def update_user(username: str, payload: UserUpdateIn, request: Request):
    auth.require_role(request, "admin")
    users = auth.load_users()
    target = next((u for u in users if u.get("username") == username), None)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if payload.role and target.get("role") == "admin" and payload.role != "admin":
        admins = [u for u in users if u.get("role") == "admin"]
        if len(admins) <= 1:
            raise HTTPException(status_code=400, detail="必须保留至少一个管理员")
        target["role"] = payload.role
    if payload.password:
        target["password"] = auth.hash_password(payload.password)
    auth.save_users(users)
    auth.audit(request, "user.update", username, payload.role or ("重置密码" if payload.password else ""))
    return {"user": auth.public_user(target), "mock": MOCK}


@app.delete("/api/users/{username}")
async def delete_user(username: str, request: Request):
    user = auth.require_role(request, "admin")
    if user["username"] == username:
        raise HTTPException(status_code=400, detail="不能删除当前登录账号")
    users = auth.load_users()
    target = next((u for u in users if u.get("username") == username), None)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    remain = [u for u in users if u.get("username") != username]
    if not any(u.get("role") == "admin" for u in remain):
        raise HTTPException(status_code=400, detail="必须保留至少一个管理员")
    auth.save_users(remain)
    auth.audit(request, "user.delete", username, "")
    return {"deleted": username, "mock": MOCK}


@app.get("/api/audit")
async def audit_log(request: Request, limit: int = 200):
    auth.require_role(request, "admin")
    return {"items": history.list_audit(min(max(limit, 1), 500)), "mock": MOCK}


# ---------------------------------------------------------------- 静态前端

if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
async def serve_frontend(full_path: str):
    if WEB_DIST.exists() and full_path:
        candidate = (WEB_DIST / full_path).resolve()
        if candidate.is_file() and str(candidate).startswith(str(WEB_DIST.resolve())):
            return FileResponse(candidate)
    index = WEB_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "前端尚未构建，请在 web 目录执行 npm run build"}, status_code=404)
