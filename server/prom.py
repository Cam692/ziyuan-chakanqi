"""Prometheus HTTP API 轻量客户端。"""
from __future__ import annotations

import os
from typing import Any, Dict, List

import httpx

PROM_URL = os.getenv("PROM_URL", "http://127.0.0.1:9090").rstrip("/")


class PromError(Exception):
    """Prometheus 不可用或查询失败。"""


async def _get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(f"{PROM_URL}{path}", params=params)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:  # 网络错误 / 超时 / 非法 JSON
        raise PromError(f"{type(exc).__name__}: {exc}") from exc
    if payload.get("status") != "success":
        raise PromError(payload.get("error") or "Prometheus 查询失败")
    return payload.get("data", {})


async def instant(expr: str) -> List[Dict[str, Any]]:
    data = await _get("/api/v1/query", {"query": expr})
    return data.get("result", [])


async def query_range(expr: str, start: int, end: int, step: int) -> List[Dict[str, Any]]:
    data = await _get(
        "/api/v1/query_range",
        {"query": expr, "start": start, "end": end, "step": max(1, step)},
    )
    return data.get("result", [])


async def active_alerts() -> List[Dict[str, Any]]:
    data = await _get("/api/v1/alerts", {})
    return data.get("alerts", [])


def by_instance(result: List[Dict[str, Any]]) -> Dict[str, float]:
    """instant 结果 -> {instance: value}，同主机多序列取最大值。"""
    values: Dict[str, float] = {}
    for item in result:
        inst = item.get("metric", {}).get("instance")
        raw = item.get("value")
        if not inst or not raw:
            continue
        try:
            value = float(raw[1])
        except (TypeError, ValueError):
            continue
        if inst not in values or value > values[inst]:
            values[inst] = value
    return values


def series_to_points(series: Dict[str, Any], precision: int = 2) -> List[List[float]]:
    points: List[List[float]] = []
    for ts, val in series.get("values", []):
        try:
            points.append([int(float(ts) * 1000), round(float(val), precision)])
        except (TypeError, ValueError):
            continue
    return points
