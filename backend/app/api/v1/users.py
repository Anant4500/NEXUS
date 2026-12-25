"""User accounts. Supervisors can see the directory; administrators manage it.

    GET    /users                       list
    GET    /users/{id}                  one user
    POST   /users                       create an account (ADMIN)
    PATCH  /users/{id}                  approve, change role, switch off (ADMIN)
    POST   /users/{id}/reset-password   issue a temporary password (ADMIN)
    DELETE /users/{id}                  turn down a waiting request (ADMIN)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...schemas.v1 import (UserCreate, UserOut, UserUpdate,
                           UserWithPasswordOut)
from ...security.rbac import CurrentUser, require_admin, require_supervisor
from ...services import account_service
from ...services.auth_service import record_audit
from .deps import get_db_checked

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut], summary="List users (SUPERVISOR+)")
def list_users(db: Session = Depends(get_db_checked),
               current: CurrentUser = Depends(require_supervisor)) -> list[UserOut]:
    users = account_service.list_users(db)
    record_audit(db, current, "LIST_USERS", "user", str(len(users)))
    return [UserOut.model_validate(u) for u in users]


@router.get("/{user_id}", response_model=UserOut, summary="One user (SUPERVISOR+)")
def get_user(user_id: int, db: Session = Depends(get_db_checked),
             current: CurrentUser = Depends(require_supervisor)) -> UserOut:
    return UserOut.model_validate(account_service.get_user(db, user_id))


@router.post("", response_model=UserWithPasswordOut, status_code=201,
             summary="Create an account (ADMIN)")
def create_user(body: UserCreate, db: Session = Depends(get_db_checked),
                current: CurrentUser = Depends(require_admin)) -> UserWithPasswordOut:
    user, password = account_service.create_user(
        db, name=body.name, email=body.email, role=body.role, officer_id=body.officer_id)
    record_audit(db, current, "ACCOUNT_CREATED", "user", str(user.id),
                 {"email": user.email, "role": user.role})
    return UserWithPasswordOut(user=UserOut.model_validate(user), temporary_password=password)


@router.patch("/{user_id}", response_model=UserOut,
              summary="Approve, change role or switch off (ADMIN)")
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db_checked),
                current: CurrentUser = Depends(require_admin)) -> UserOut:
    user = account_service.get_user(db, user_id)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items()
               if v is not None or k == "officer_id"}
    return UserOut.model_validate(account_service.update_user(db, user, current, changes))


@router.post("/{user_id}/reset-password", response_model=UserWithPasswordOut,
             summary="Issue a temporary password (ADMIN)")
def reset_password(user_id: int, db: Session = Depends(get_db_checked),
                   current: CurrentUser = Depends(require_admin)) -> UserWithPasswordOut:
    user = account_service.get_user(db, user_id)
    password = account_service.set_password(db, user)
    record_audit(db, current, "PASSWORD_RESET", "user", str(user.id))
    return UserWithPasswordOut(user=UserOut.model_validate(user), temporary_password=password)


@router.delete("/{user_id}", status_code=204, summary="Turn down a waiting request (ADMIN)")
def reject_request(user_id: int, db: Session = Depends(get_db_checked),
                   current: CurrentUser = Depends(require_admin)) -> None:
    account_service.reject_request(db, account_service.get_user(db, user_id), current)
