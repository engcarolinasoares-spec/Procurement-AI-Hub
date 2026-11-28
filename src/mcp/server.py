"""Procurement MCP Server."""

from fastmcp import FastMCP

from src.mcp.tools.supplier_tools import (
    list_suppliers,
    get_supplier,
    get_purchase_orders,
    check_supplier_data,
)

from src.mcp.tools.request_tools import (
    create_blocking_request,
    get_blocking_requests,
    get_blocking_request,
    get_request_history,
)

from src.mcp.tools.blocking_tools import execute_supplier_blocking


mcp = FastMCP("Procurement MCP Server")


# Supplier investigation tools
mcp.tool(list_suppliers)
mcp.tool(get_supplier)
mcp.tool(get_purchase_orders)
mcp.tool(check_supplier_data)


# Supplier blocking request management tools
mcp.tool(create_blocking_request)
mcp.tool(get_blocking_requests)
mcp.tool(get_blocking_request)
mcp.tool(get_request_history)


# Controlled supplier blocking execution
mcp.tool(execute_supplier_blocking)


if __name__ == "__main__":
    mcp.run()
