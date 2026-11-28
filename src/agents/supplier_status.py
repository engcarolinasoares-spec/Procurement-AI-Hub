"""Supplier Status Agent."""

from pydantic_ai import Agent, RunContext

from src.communication.schemas import (
    InvestigationRequest,
    InvestigationResult,
)
from src.mcp.server import mcp


supplier_status_agent = Agent(
    model="openai:gpt-4.1-mini",
    deps_type=InvestigationRequest,
    output_type=InvestigationResult,
    instructions=(
        "You are the Supplier Status Agent of Procurement AI Hub. "
        "Your responsibility is to investigate supplier master data "
        "and purchase order information. "
        "You must use the available MCP tools to retrieve the supplier "
        "record, check supplier data and retrieve purchase orders. "
        "Always include the complete supplier record in your result, "
        "including the created_by field. "
        "Report the supplier status and supplier type exactly as "
        "returned by the tools. "
        "Report missing or inconsistent information accurately. "
        "Do not invent or assume data. "
        "Do not make supplier blocking decisions, determine approval "
        "routes, approve requests or execute business actions. "
        "Return your findings using the InvestigationResult structure. "
        "The request ID and supplier ID must match the investigation "
        "request."
    ),
)


@supplier_status_agent.tool
async def retrieve_supplier(
    ctx: RunContext[InvestigationRequest],
) -> dict:
    """Retrieve the complete supplier record through MCP."""

    result = await mcp.call_tool(
        "get_supplier",
        {"supplier_id": ctx.deps.supplier_id},
    )

    if result.is_error:
        raise RuntimeError("MCP supplier retrieval failed.")

    return result.structured_content["result"]


@supplier_status_agent.tool
async def retrieve_purchase_orders(
    ctx: RunContext[InvestigationRequest],
) -> list[dict]:
    """Retrieve supplier purchase orders through MCP."""

    result = await mcp.call_tool(
        "get_purchase_orders",
        {"supplier_id": ctx.deps.supplier_id},
    )

    if result.is_error:
        raise RuntimeError("MCP purchase order retrieval failed.")

    return result.structured_content["result"]


@supplier_status_agent.tool
async def validate_supplier_data(
    ctx: RunContext[InvestigationRequest],
) -> dict:
    """Check supplier master-data consistency through MCP."""

    result = await mcp.call_tool(
        "check_supplier_data",
        {"supplier_id": ctx.deps.supplier_id},
    )

    if result.is_error:
        raise RuntimeError("MCP supplier data validation failed.")

    return result.structured_content


def investigate_supplier(
    request: InvestigationRequest,
) -> InvestigationResult:
    """Investigate a supplier and return structured findings."""

    result = supplier_status_agent.run_sync(
        (
            f"Investigate supplier {request.supplier_id}. "
            f"The associated blocking request ID is {request.request_id}. "
            "Retrieve the supplier record, check its data and retrieve "
            "its purchase orders. Return all findings without making "
            "a blocking eligibility or approval decision."
        ),
        deps=request,
    )

    return result.output
