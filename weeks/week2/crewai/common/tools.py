"""CrewAI tool wrappers over Week 1 lookups."""

from __future__ import annotations

import json
from typing import Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from .week1_bridge import check_customs_calendar, get_shipment_history


class ShipmentHistoryInput(BaseModel):
    shipment_id: str = Field(..., description="Shipment ID to look up")


class CustomsCalendarInput(BaseModel):
    country_code: str = Field(..., description="ISO country code, e.g. CN")
    date: str = Field(..., description="ISO date YYYY-MM-DD")


class GetShipmentHistoryTool(BaseTool):
    name: str = "get_shipment_history"
    description: str = "Fetch scan history and metadata for a shipment by ID."
    args_schema: Type[BaseModel] = ShipmentHistoryInput

    def _run(self, shipment_id: str) -> str:
        return json.dumps(get_shipment_history(shipment_id))


class CheckCustomsCalendarTool(BaseTool):
    name: str = "check_customs_calendar"
    description: str = (
        "Check whether a country/date is a customs holiday or known delay window."
    )
    args_schema: Type[BaseModel] = CustomsCalendarInput

    def _run(self, country_code: str, date: str) -> str:
        return json.dumps(check_customs_calendar(country_code, date))


def shipment_tools() -> list[BaseTool]:
    return [GetShipmentHistoryTool(), CheckCustomsCalendarTool()]
