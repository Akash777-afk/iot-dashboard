from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from ..database import SessionLocal, get_db
from ..deps import Writer, get_current_user
from ..filters import DeviceFilters
from ..models import Device, DeviceStatusHistory
from ..schemas import (
    AppletUpgrade,
    BulkAppletUpgrade,
    BulkAppletUpgradeResult,
    DeviceOut,
    DevicePage,
    DeviceUpdate,
    HistoryOut,
)

# Every endpoint here needs a signed-in user; the write endpoints also need a write role.
router = APIRouter(prefix="/api/devices", tags=["devices"], dependencies=[Depends(get_current_user)])

Db = Annotated[Session, Depends(get_db)]

def _get_or_404(db: Session, device_id: str) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail=f"Device {device_id} not found")
    return device


# ---- Bulk export ---------------------------------------------------------------------------
# Same columns, order and formatting as public/master-dataset-100114.csv, so the frontend's
# existing parser reads the live database without any changes. Declared before /{device_id}
# so "export.csv" isn't mistaken for a device ID.

EXPORT_COLUMNS = [
    ("meter", Device.device_type),
    ("deviceId", Device.device_id),
    ("customer", Device.customer),
    ("locality", Device.locality),
    ("city", Device.city),
    ("firmware", Device.firmware),
    ("applet", Device.applet),
    ("status", Device.status),
    ("security", Device.security),
    ("issueCategory", Device.issue_category),
    ("bts", Device.bts),
    ("problem", Device.problem),
    ("severity", Device.severity),
    ("affectedMeters", Device.affected_meters),
    ("sinr", Device.sinr),
    ("rsrp", Device.rsrp),
    ("rssi", Device.rssi),
    ("rsrq", Device.rsrq),
    ("transport", Device.transport),
    ("appletUpdateStatus", Device.applet_update_status),
    ("appletAction", Device.applet_action),
    ("lastReported", Device.last_reported),
]


def _csv_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        text = repr(value)
        return text[:-2] if text.endswith(".0") else text
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    # The frontend splits on bare commas; every stored value comes from validated enums or the
    # comma-free source CSV, but guard anyway so one bad value can't shift every column after it.
    return str(value).replace(",", " ")


def _export_rows(filters: DeviceFilters) -> Iterator[str]:
    yield ",".join(name for name, _ in EXPORT_COLUMNS) + "\n"
    stmt = filters.apply(select(*(col for _, col in EXPORT_COLUMNS))).order_by(Device.seq)
    # Own session: a streaming body outlives the request-scoped dependency.
    with SessionLocal() as db:
        result = db.execute(stmt.execution_options(yield_per=5000))
        for chunk in result.partitions():
            yield "".join(",".join(_csv_cell(v) for v in row) + "\n" for row in chunk)


@router.get("/export.csv", response_class=StreamingResponse)
def export_csv(filters: Annotated[DeviceFilters, Depends()]):
    """Every (matching) device as CSV — this is what the dashboard loads on startup."""
    return StreamingResponse(
        _export_rows(filters),
        media_type="text/csv; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


# ---- Applet upgrades -----------------------------------------------------------------------


def _upgrade_values(target_version: str) -> dict:
    return {
        "applet": target_version,
        "applet_action": "Check",
        "applet_update_status": "Updated",
    }


@router.post("/applet-upgrade/bulk", response_model=BulkAppletUpgradeResult)
def bulk_applet_upgrade(payload: BulkAppletUpgrade, db: Db, user: Writer):
    """Upgrade the first `count` devices still waiting for an applet update (in dataset order)."""
    pending = db.execute(
        select(Device.device_id, Device.applet)
        .where(Device.applet_action == "Update")
        .order_by(Device.seq)
        .limit(payload.count)
    ).all()

    for start in range(0, len(pending), 5000):
        chunk = pending[start : start + 5000]
        ids = [device_id for device_id, _ in chunk]
        db.execute(
            update(Device)
            .where(Device.device_id.in_(ids))
            .values(**_upgrade_values(payload.target_version), updated_at=func.now()),
            execution_options={"synchronize_session": False},
        )
        db.execute(
            insert(DeviceStatusHistory),
            [
                {
                    "device_id": device_id,
                    "field": "applet",
                    "old_value": old_applet,
                    "new_value": payload.target_version,
                    "changed_by": user.username,
                    "note": "Bulk applet upgrade",
                }
                for device_id, old_applet in chunk
            ],
        )
    db.commit()

    return BulkAppletUpgradeResult(
        updated=len(pending),
        target_version=payload.target_version,
        device_ids=[device_id for device_id, _ in pending],
    )


@router.post("/{device_id}/applet-upgrade", response_model=DeviceOut)
def applet_upgrade(device_id: str, payload: AppletUpgrade, db: Db, user: Writer):
    """Upgrade one device's SIM applet; recorded in its history."""
    device = _get_or_404(db, device_id)
    if device.applet_action != "Update":
        raise HTTPException(status_code=409, detail=f"Device {device_id} does not need an applet update")

    old_applet = device.applet
    for field, value in _upgrade_values(payload.target_version).items():
        setattr(device, field, value)
    db.add(
        DeviceStatusHistory(
            device_id=device_id,
            field="applet",
            old_value=old_applet,
            new_value=payload.target_version,
            changed_by=user.username,
            note=payload.note or "Applet upgrade",
        )
    )
    db.commit()
    db.refresh(device)
    return device


# ---- List / detail / status changes -------------------------------------------------------


@router.get("", response_model=DevicePage)
def list_devices(
    db: Db,
    filters: Annotated[DeviceFilters, Depends()],
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500, alias="pageSize"),
):
    """Filtered, paginated device list. Filtering happens in SQL, not in the browser."""
    stmt = filters.apply(select(Device))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Device.seq).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return DevicePage(total=total, page=page, page_size=page_size, rows=rows)


@router.get("/{device_id}", response_model=DeviceOut)
def get_device(device_id: str, db: Db):
    return _get_or_404(db, device_id)


@router.get("/{device_id}/history", response_model=list[HistoryOut])
def get_device_history(device_id: str, db: Db, limit: int = Query(100, ge=1, le=1000)):
    _get_or_404(db, device_id)
    return db.scalars(
        select(DeviceStatusHistory)
        .where(DeviceStatusHistory.device_id == device_id)
        .order_by(DeviceStatusHistory.changed_at.desc(), DeviceStatusHistory.id.desc())
        .limit(limit)
    ).all()


@router.patch("/{device_id}", response_model=DeviceOut)
def update_device(device_id: str, payload: DeviceUpdate, db: Db, user: Writer):
    """Change a device's status and/or security. Every real change is written to history."""
    device = _get_or_404(db, device_id)
    changes = payload.model_dump(exclude_none=True, exclude={"note"})
    if not changes:
        raise HTTPException(status_code=400, detail="Provide at least one of: status, security")

    changed = False
    for field, new_value in changes.items():
        old_value = getattr(device, field)
        if old_value == new_value:
            continue
        setattr(device, field, new_value)
        db.add(
            DeviceStatusHistory(
                device_id=device_id,
                field=field,
                old_value=old_value,
                new_value=new_value,
                changed_by=user.username,
                note=payload.note,
            )
        )
        changed = True

    if changed:
        db.commit()
        db.refresh(device)
    return device
