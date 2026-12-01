"""登录鉴权、用户与角色。

会话使用 HMAC 签名的 HttpOnly Cookie，服务端无状态；
用户存于 DATA_DIR/users.json，密码用 PBKDF2-SHA256 加盐保存。
角色：admin（管理员）> operator（运维）> viewer（只读）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, Response

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR.parent / "data"))
USERS_FILE = DATA_DIR / "users.json"

COOKIE = "cv_session"
TTL = 7 * 86400
AUTH_DISABLED = os.getenv("AUTH_DISABLED", "0") == "1"

ROLE_LEVEL = {"admin": 3, "operator": 2, "viewer": 1}
ROLE_LABEL = {"admin": "管理员", "operator": "运维", "viewer": "只读"}


# ---------------------------------------------------------------- 基础工具

def _secret() -> bytes:
    env = os.getenv("AUTH_SECRET")
    if env:
        return env.encode("utf-8")
    path = DATA_DIR / "auth_secret"
    if not path.exists():
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode("utf-8")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 120000)
    return f"pbkdf2_sha256$120000${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds)
        )
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(calc.hex(), digest)


# ---------------------------------------------------------------- 用户存储

def load_users() -> List[Dict[str, Any]]:
    if not USERS_FILE.exists():
        return []
    try:
        payload = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        users = payload.get("users", [])
        return users if isinstance(users, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_users(users: List[Dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = USERS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"users": users}, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(USERS_FILE)


def find_user(username: str) -> Optional[Dict[str, Any]]:
    for user in load_users():
        if user.get("username") == username:
            return user
    return None


def ensure_default_user() -> Optional[str]:
    """首次启动创建管理员账号，返回需要提示的告警文本。"""
    if load_users():
        return None
    username = os.getenv("AUTH_USER", "admin")
    password = os.getenv("AUTH_PASSWORD", "admin123")
    save_users([
        {
            "username": username,
            "password": hash_password(password),
            "role": "admin",
            "created": int(time.time() * 1000),
        }
    ])
    if password == "admin123":
        return f"安全提示：管理员 {username} 正在使用默认密码 admin123，请登录后在「设置」中修改。"
    return None


def public_user(user: Dict[str, Any]) -> Dict[str, Any]:
    role = user.get("role", "viewer")
    return {
        "username": user.get("username", ""),
        "role": role,
        "role_label": ROLE_LABEL.get(role, role),
        "created": user.get("created"),
    }


# ---------------------------------------------------------------- 会话令牌

def create_token(username: str) -> str:
    exp = int(time.time()) + TTL
    name = base64.urlsafe_b64encode(username.encode("utf-8")).decode().rstrip("=")
    payload = f"{name}.{exp}"
    sig = hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
    return f"{payload}.{sig}"


def read_token(token: str) -> Optional[str]:
    try:
        name_b64, exp, sig = token.split(".")
        payload = f"{name_b64}.{exp}"
        expect = hmac.new(_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(sig, expect):
            return None
        if int(exp) < time.time():
            return None
        padded = name_b64 + "=" * (-len(name_b64) % 4)
        return base64.urlsafe_b64decode(padded).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


def set_cookie(response: Response, username: str) -> None:
    response.set_cookie(
        COOKIE,
        create_token(username),
        max_age=TTL,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


def authenticate(username: str, password: str) -> Optional[Dict[str, Any]]:
    user = find_user(username)
    if not user:
        return None
    if not verify_password(password, user.get("password", "")):
        return None
    return user


# ---------------------------------------------------------------- 请求上下文

def user_from_request(request: Request) -> Optional[Dict[str, Any]]:
    if AUTH_DISABLED:
        return {"username": "local", "role": "admin", "role_label": "本机管理", "created": None}
    name = read_token(request.cookies.get(COOKIE, ""))
    if not name:
        return None
    user = find_user(name)
    return public_user(user) if user else None


def require_user(request: Request) -> Dict[str, Any]:
    user = getattr(request.state, "user", None) or user_from_request(request)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


def require_role(request: Request, minimum: str = "operator") -> Dict[str, Any]:
    user = require_user(request)
    if ROLE_LEVEL.get(user.get("role", ""), 0) < ROLE_LEVEL.get(minimum, 99):
        raise HTTPException(status_code=403, detail=f"需要 {ROLE_LABEL.get(minimum, minimum)} 权限")
    return user


def audit(request: Request, action: str, target: str = "", detail: str = "") -> None:
    """写操作审计，失败不影响主流程。"""
    try:
        import history

        user = getattr(request.state, "user", None) or {"username": "anonymous"}
        client = request.client.host if request.client else ""
        history.record_audit(user.get("username", ""), action, target, detail, client)
    except Exception:  # 审计异常不能阻断业务
        pass
