from dataclasses import dataclass

from fastapi import Query
from sqlalchemy import Select

from .models import Device
from .schemas import AppletAction, DeviceStatus, IssueCategory, SecurityStatus


@dataclass
class DeviceFilters:
    """Shared query-string filters — the same ones the dashboard's filter bar offers."""

    search: str | None = Query(None, description="Substring match on device ID")
    customer: str | None = None
    device_type: str | None = Query(None, alias="deviceType")
    city: str | None = None
    issue_category: IssueCategory | None = Query(None, alias="issueCategory")
    status: DeviceStatus | None = None
    security: SecurityStatus | None = None
    applet_action: AppletAction | None = Query(None, alias="appletAction")

    def apply(self, stmt: Select) -> Select:
        if self.search and self.search.strip():
            stmt = stmt.where(Device.device_id.icontains(self.search.strip(), autoescape=True))
        for column, value in (
            (Device.customer, self.customer),
            (Device.device_type, self.device_type),
            (Device.city, self.city),
            (Device.issue_category, self.issue_category),
            (Device.status, self.status),
            (Device.security, self.security),
            (Device.applet_action, self.applet_action),
        ):
            if value:
                stmt = stmt.where(column == value)
        return stmt
