"""The bell in the top bar.

    GET  /alerts            what happened in my cases, newest first
    POST /alerts/seen       I have looked at them
    PUT  /alerts/settings   which kinds I do not want

``GET /map`` is here too: where the street map behind the pins comes from.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...schemas.v1 import AlertSettingsIn, AlertsOut, AlertsSeenIn, MapOut
from ...security.rbac import CurrentUser, get_current_user
from ...services import alerts
from .deps import get_db_checked

router = APIRouter(tags=["alerts"])


def _out(db: Session, current: CurrentUser) -> dict:
    items = alerts.feed(db, current.user)
    return {"items": items, "unread": sum(i["unread"] for i in items), "off": current.user.alerts_off or []}


@router.get("/alerts", response_model=AlertsOut, summary="What happened in my cases")
def list_alerts(db: Session = Depends(get_db_checked), current: CurrentUser = Depends(get_current_user)):
    return _out(db, current)


@router.post("/alerts/seen", status_code=204, summary="I have looked at them")
def mark_seen(body: AlertsSeenIn, db: Session = Depends(get_db_checked),
              current: CurrentUser = Depends(get_current_user)) -> None:
    alerts.seen(db, current, body.up_to)


@router.put("/alerts/settings", response_model=AlertsOut, summary="Which kinds I do not want")
def choose_alerts(body: AlertSettingsIn, db: Session = Depends(get_db_checked),
                  current: CurrentUser = Depends(get_current_user)):
    alerts.choose(db, current, body.off)
    return _out(db, current)


@router.get("/map", response_model=MapOut, summary="Where the street map comes from")
def street_map(current: CurrentUser = Depends(get_current_user)):
    settings = get_settings()
    return {"tile_url": settings.map_tile_url or None, "attribution": settings.map_attribution}
