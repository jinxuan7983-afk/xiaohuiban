"""JWT 认证工具"""
import secrets
from datetime import datetime, timedelta
from typing import Optional
import jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User

settings = get_settings()
security = HTTPBearer()


def _resolve_jwt_secret() -> str:
    """JWT 密钥解析：优先使用配置值，未配置时生成进程级随机密钥。

    源码中不再硬编码默认密钥——若未配置 JWT_SECRET，
    每次进程启动都会生成新密钥（重启后旧 Token 失效），
    并打印告警提醒生产环境配置固定密钥。
    """
    secret = settings.JWT_SECRET
    if not secret:
        print("[WARN] JWT_SECRET 未配置，已生成进程级随机密钥（进程重启后旧 Token 将失效）；生产环境请配置固定 JWT_SECRET")
        return secrets.token_urlsafe(48)
    return secret


_JWT_SECRET = _resolve_jwt_secret()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(user_id: int) -> str:
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {"sub": str(user_id), "exp": expire, "type": "access"},
        _JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_refresh_token(user_id: int) -> str:
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return jwt.encode(
        {"sub": str(user_id), "exp": expire, "type": "refresh"},
        _JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, _JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def _extract_user_id(payload: Optional[dict]) -> Optional[int]:
    """安全解析 payload 中的 sub（缺失/非法返回 None，不抛异常）"""
    if not payload:
        return None
    try:
        return int(payload.get("sub", ""))
    except (TypeError, ValueError):
        return None


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency: 从 token 解析当前用户

    仅接受 type == "access" 的令牌（refresh token 不能当 access token 使用）。
    """
    payload = decode_token(credentials.credentials)
    # 走查修复：校验令牌类型，拒绝 refresh token 用于受保护接口
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的Token")
    user_id = _extract_user_id(payload)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的Token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    return user
