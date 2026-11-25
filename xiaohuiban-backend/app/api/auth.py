"""认证相关接口"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.core.database import get_db
from app.models.user import User
from app.utils.auth import (
    hash_password, verify_password, get_current_user,
    create_access_token, create_refresh_token, decode_token, _extract_user_id,
)
from app.services.footprint import record_action
from app.services.membership import apply_register_referral, check_streak_reward, ensure_invite_code

router = APIRouter(prefix="/api/auth", tags=["认证"])


class RegisterRequest(BaseModel):
    username: str
    password: str
    # 好友邀请码（选填）：双方各得会员天数
    invite_code: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/register", status_code=201)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(status_code=400, detail="用户名已存在")
    user = User(username=req.username, password_hash=hash_password(req.password))
    db.add(user)
    db.commit()
    db.refresh(user)

    # 生成专属邀请码 + 处理好友邀请返利（双方各得会员天数）
    referral_message = ""
    try:
        ensure_invite_code(db, user)
        if req.invite_code:
            referral = apply_register_referral(db, user, req.invite_code)
            if referral:
                referral_message = referral["message"]
    except Exception as e:
        print(f"[Auth] 邀请处理失败（不影响注册）: {e}")

    return {"message": "注册成功", "user_id": user.id, "referral_message": referral_message}


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    # 登录即打卡，作为学习足迹的活跃事件
    streak = 0
    try:
        record_action(db, user.id, "login", detail={"source": "web"})
    except Exception:
        pass

    # 连续打卡奖励（3/7/15/30 天档位，幂等发放）
    try:
        from app.services.footprint import compute_streak
        streak = compute_streak(db, user.id)
        if streak:
            check_streak_reward(db, user, streak)
    except Exception as e:
        print(f"[Auth] 打卡奖励检查失败（不影响登录）: {e}")

    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """当前登录用户信息（前端刷新后恢复会话用）"""
    return {
        "user_id": user.id,
        "username": user.username,
        "member_level": user.member_level,
        "invite_code": user.invite_code,
    }


@router.post("/refresh", response_model=TokenResponse)
def refresh(req: RefreshRequest, db: Session = Depends(get_db)):
    payload = decode_token(req.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="无效的刷新Token")
    user_id = _extract_user_id(payload)
    if user_id is None:
        raise HTTPException(status_code=401, detail="无效的刷新Token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=create_refresh_token(user.id),
    )
