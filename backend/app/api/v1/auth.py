"""Signing in and out, and requests for an account.

    POST /auth/login      start a session (sets the session cookie)
    POST /auth/logout     end it
    GET  /auth/me         the signed-in user
    POST /auth/password   change your own password
    GET  /auth/options    what the sign-in page should offer
    POST /auth/signup     ask for an account; an administrator approves it
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.errors import ApiError
from ...schemas.v1 import AuthOptionsOut, LoginIn, PasswordChangeIn, SignupIn, UserOut
from ...security import sessions
from ...security.rbac import CurrentUser, get_signed_in_user
from ...services import account_service
from ...services.auth_service import record_audit
from .deps import get_db_checked

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=UserOut, summary="Sign in")
def login(body: LoginIn, request: Request, response: Response,
          db: Session = Depends(get_db_checked)) -> UserOut:
    user, token = account_service.sign_in(db, body.email, body.password)
    sessions.set_cookie(request, response, token)
    return UserOut.model_validate(user)


@router.post("/logout", status_code=204, summary="Sign out")
def logout(request: Request, response: Response,
           db: Session = Depends(get_db_checked)) -> None:
    """Always succeeds, so a browser can clear an already expired session."""
    session = sessions.find_session(db, sessions.token_from_request(request))
    if session is not None:
        current = CurrentUser(user=session.user, session_id=session.id)
        db.delete(session)
        db.commit()
        record_audit(db, current, "LOGOUT", "user", str(current.user.id))
    sessions.clear_cookie(request, response)


@router.get("/me", response_model=UserOut, summary="The signed-in user")
def me(current: CurrentUser = Depends(get_signed_in_user)) -> UserOut:
    return UserOut.model_validate(current.user)


@router.post("/password", status_code=204, summary="Change your own password")
def change_password(body: PasswordChangeIn,
                    db: Session = Depends(get_db_checked),
                    current: CurrentUser = Depends(get_signed_in_user)) -> None:
    account_service.change_password(db, current, body.current_password, body.new_password)


@router.get("/options", response_model=AuthOptionsOut, summary="What the sign-in page offers")
def options() -> AuthOptionsOut:
    return AuthOptionsOut(signup_enabled=get_settings().allow_signup)


@router.post("/signup", status_code=202, summary="Ask for an account")
def signup(body: SignupIn, db: Session = Depends(get_db_checked)) -> dict:
    if not get_settings().allow_signup:
        raise ApiError("SIGNUP_DISABLED",
                       "New accounts are created by an administrator.", 403)
    account_service.request_account(db, name=body.name, email=body.email,
                                    password=body.password)
    return {"status": "pending"}
