"""Request/response shapes. JSON uses camelCase to match the React frontend's MasterRecord."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_serializer
from pydantic.alias_generators import to_camel

DeviceStatus = Literal["Active", "Degraded", "Update Available", "Blacklisted", "Out of Reach"]
SecurityStatus = Literal["Whitelisted", "Blacklisted"]
IssueCategory = Literal["Critical", "Devices at Risk", "Healthy Devices"]
AppletAction = Literal["Update", "Check"]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class DeviceOut(CamelModel):
    device_id: str
    device_type: str
    customer: str
    locality: str
    city: str
    firmware: str
    applet: str
    status: str
    security: str
    issue_category: str
    bts: str
    problem: str
    severity: str
    affected_meters: int | None
    sinr: float | None
    rsrp: float | None
    rssi: float | None
    rsrq: float | None
    transport: str
    applet_update_status: str
    applet_action: str
    last_reported: datetime | None

    @computed_field
    @property
    def location(self) -> str:
        """Same "Locality, City" string the frontend uses today."""
        return f"{self.locality}, {self.city}"

    @field_serializer("last_reported")
    def _fmt_last_reported(self, value: datetime | None) -> str:
        # Keep the CSV's "YYYY-MM-DD HH:MM" format so the frontend needs no changes.
        return value.strftime("%Y-%m-%d %H:%M") if value else ""


class DevicePage(CamelModel):
    total: int
    page: int
    page_size: int
    rows: list[DeviceOut]


class DeviceUpdate(CamelModel):
    status: DeviceStatus | None = None
    security: SecurityStatus | None = None
    note: str | None = None


AppletVersion = Annotated[str, Field(pattern=r"^v\d+\.\d+\.\d+$", examples=["v2.1.0"])]


class AppletUpgrade(CamelModel):
    target_version: AppletVersion
    note: str | None = None


class BulkAppletUpgrade(CamelModel):
    count: int = Field(ge=1, le=200_000, description="How many pending devices to upgrade, oldest rows first")
    target_version: AppletVersion


class BulkAppletUpgradeResult(CamelModel):
    updated: int
    target_version: str
    device_ids: list[str]


class HistoryOut(CamelModel):
    id: int
    device_id: str
    field: str
    old_value: str | None
    new_value: str
    changed_at: datetime
    changed_by: str
    note: str | None


class LoginIn(CamelModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class UserOut(CamelModel):
    id: int
    username: str
    full_name: str
    role: str


class TokenOut(CamelModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut


class Summary(CamelModel):
    total_devices: int
    by_status: dict[str, int]
    by_security: dict[str, int]
    by_issue_category: dict[str, int]
    by_device_type: dict[str, int]
    by_city: dict[str, int]
    by_customer: dict[str, int]
    by_applet_action: dict[str, int]


class IssueBreakdown(CamelModel):
    total: int
    by_city: dict[str, int]
    by_customer: dict[str, int]
