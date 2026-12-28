from fastapi import APIRouter, Depends, HTTPException

from app import features
from app.auth import Cashier, CurrentUser, log_activity, require
from app.db import get_session_factory
from app.models import Setting

router = APIRouter()


@router.get("/features", dependencies=[Cashier])
def get_features() -> dict:
    return features.states()


@router.put("/features")
def put_features(body: dict[str, bool], user: CurrentUser = Depends(require("owner"))) -> dict:
    """Owner switches modules on or off. A deployment block or a missing source field still wins."""
    unknown = sorted(set(body) - set(features.MODULES))
    if unknown:
        raise HTTPException(422, f"unknown feature: {', '.join(unknown)}")
    with get_session_factory()() as s:
        row = s.get(Setting, features.SETTING_KEY)
        if row is None:
            s.add(Setting(key=features.SETTING_KEY, value=dict(body)))
        else:
            row.value = {**row.value, **body}
        s.commit()
    log_activity(user, "features_changed", None, body)
    return features.states()
