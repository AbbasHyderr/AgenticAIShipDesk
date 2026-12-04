"""Carrier specialists + triage manager for hierarchical Crew."""

from __future__ import annotations

from crewai import Agent

from common.llm import make_llm
from common.tools import shipment_tools


def build_agents(*, llm=None) -> dict[str, Agent]:
    llm = llm or make_llm()
    tools = shipment_tools()

    dhl_specialist = Agent(
        role="DHL Shipment Specialist",
        goal="Triage DHL exception events using DHL-specific carrier knowledge",
        backstory=(
            "You know DHL's event-code quirks, including regional holiday patterns "
            "such as Lunar New Year customs holds that are often false positives."
        ),
        tools=tools,
        llm=llm,
        allow_delegation=False,
        verbose=False,
    )
    maersk_specialist = Agent(
        role="Maersk Shipment Specialist",
        goal="Triage Maersk exception events with ocean/reefer expertise",
        backstory=(
            "You specialize in Maersk cold-chain and ocean freight exceptions. "
            "Temperature excursions outside the required band are genuine risks."
        ),
        tools=tools,
        llm=llm,
        allow_delegation=False,
        verbose=False,
    )
    regional_specialist = Agent(
        role="Regional Ground Specialist",
        goal="Triage regional ground missed-scan and SLA exceptions",
        backstory=(
            "You handle regional ground carriers. Missed scans past SLA with no "
            "holiday explanation usually need escalation, not a silent close."
        ),
        tools=tools,
        llm=llm,
        allow_delegation=False,
        verbose=False,
    )
    manager = Agent(
        role="Triage Operations Manager",
        goal=(
            "Route each exception to the correct carrier specialist and return "
            "one structured triage recommendation. Never execute actions."
        ),
        backstory=(
            "You supervise DHL, Maersk, and regional ground specialists. "
            "You delegate by carrier field: dhl → DHL specialist, maersk → Maersk, "
            "regional_ground → Regional Ground. For recommend_reroute you note that "
            "a human must approve before any action."
        ),
        llm=llm,
        allow_delegation=True,
        verbose=False,
    )
    return {
        "manager": manager,
        "dhl": dhl_specialist,
        "maersk": maersk_specialist,
        "regional": regional_specialist,
    }
