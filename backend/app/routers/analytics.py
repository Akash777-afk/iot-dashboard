from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..filters import DeviceFilters
from ..models import Device
from ..schemas import IssueBreakdown, IssueCategory, Summary

router = APIRouter(prefix="/api/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)])

Db = Annotated[Session, Depends(get_db)]


def _counts_by(db: Session, column, filters: DeviceFilters | None = None, where=None) -> dict[str, int]:
    stmt = select(column, func.count()).group_by(column).order_by(func.count().desc())
    if filters is not None:
        stmt = filters.apply(stmt)
    if where is not None:
        stmt = stmt.where(where)
    return {key: count for key, count in db.execute(stmt).all()}


@router.get("/summary", response_model=Summary)
def summary(db: Db, filters: Annotated[DeviceFilters, Depends()]):
    """All the KPI-card / chart counts in one call, honouring the same filters as /api/devices."""
    by_status = _counts_by(db, Device.status, filters)
    return Summary(
        total_devices=sum(by_status.values()),
        by_status=by_status,
        by_security=_counts_by(db, Device.security, filters),
        by_issue_category=_counts_by(db, Device.issue_category, filters),
        by_device_type=_counts_by(db, Device.device_type, filters),
        by_city=_counts_by(db, Device.city, filters),
        by_customer=_counts_by(db, Device.customer, filters),
        by_applet_action=_counts_by(db, Device.applet_action, filters),
    )


@router.get("/issues", response_model=IssueBreakdown)
def issue_breakdown(
    db: Db,
    categories: Annotated[list[IssueCategory] | None, Query(alias="category")] = None,
):
    """Devices per city and per customer, limited to the given issue categories
    (e.g. ?category=Critical&category=Devices at Risk). Omit to count everything."""
    where = Device.issue_category.in_(categories) if categories else None
    by_city = _counts_by(db, Device.city, where=where)
    return IssueBreakdown(
        total=sum(by_city.values()),
        by_city=by_city,
        by_customer=_counts_by(db, Device.customer, where=where),
    )
