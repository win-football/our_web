"""RDK 主控 HTTP 客户端"""
import os, time, logging
from typing import Dict, Any
import httpx

logger = logging.getLogger(__name__)

RDK_BASE_URL = os.getenv("RDK_BASE_URL", "http://192.168.1.100:8080")
RDK_TOKEN = os.getenv("RDK_TOKEN", "")
REQUEST_TIMEOUT = float(os.getenv("RDK_TIMEOUT", "5.0"))


def _headers() -> Dict[str, str]:
    h = {"Content-Type": "application/json"}
    if RDK_TOKEN:
        h["Authorization"] = f"Bearer {RDK_TOKEN}"
    return h


async def rdk_health() -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            r = await client.get(f"{RDK_BASE_URL}/health", headers=_headers())
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def rdk_send_command(cmd: Dict[str, Any]) -> Dict[str, Any]:
    payload = {**cmd, "ts": time.time()}
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            r = await client.post(
                f"{RDK_BASE_URL}/api/cmd",
                json=payload,
                headers=_headers(),
            )
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
    except httpx.HTTPStatusError as e:
        return {"ok": False, "error": f"HTTP {e.response.status_code}: {e.response.text}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def rdk_get_status() -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            r = await client.get(f"{RDK_BASE_URL}/api/status", headers=_headers())
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def rdk_launch_nav2() -> Dict[str, Any]:
    """远程启动 Nav2 导航栈"""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(f"{RDK_BASE_URL}/api/launch_nav2", headers=_headers())
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def rdk_stop_nav2() -> Dict[str, Any]:
    """远程停止 Nav2 导航栈"""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(f"{RDK_BASE_URL}/api/stop_nav2", headers=_headers())
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}
