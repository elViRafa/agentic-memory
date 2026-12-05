"""MCP server entry point and registered Memory Fabric tool surface."""

from __future__ import annotations

from memory_fabric._mcp_sdk import SDK_MAJOR as SDK_MAJOR
from memory_fabric._mcp_sdk import Context as Context
from memory_fabric._mcp_sdk import (
    create_server,
    run_server,
    tool_handler,
    workspace_resource_options,
)

mcp = create_server()

if mcp is not None:
    from memory_fabric._mcp_dream import apply_dream_results_tool as apply_dream_results_tool
    from memory_fabric._mcp_dream import dream_tool as dream_tool
    from memory_fabric._mcp_dream import evaluate_dream_quality_tool as evaluate_dream_quality_tool
    from memory_fabric._mcp_dream import evaluate_memory_fabric_tool as evaluate_memory_fabric_tool
    from memory_fabric._mcp_dream import prepare_dream_payload_tool as prepare_dream_payload_tool
    from memory_fabric._mcp_resources import memory_context_resource as memory_context_resource
    from memory_fabric._mcp_resources import memory_index_resource as memory_index_resource
    from memory_fabric._mcp_tools import context_for_task_tool as context_for_task_tool
    from memory_fabric._mcp_tools import delete_memory_store_tool as delete_memory_store_tool
    from memory_fabric._mcp_tools import drop_review_tool as drop_review_tool
    from memory_fabric._mcp_tools import (
        initialize_memory_fabric_tool as initialize_memory_fabric_tool,
    )
    from memory_fabric._mcp_tools import keyword_search_tool as keyword_search_tool
    from memory_fabric._mcp_tools import list_memory_store_tool as list_memory_store_tool
    from memory_fabric._mcp_tools import list_pending_reviews_tool as list_pending_reviews_tool
    from memory_fabric._mcp_tools import promote_review_tool as promote_review_tool
    from memory_fabric._mcp_tools import propose_memory_patch_tool as propose_memory_patch_tool
    from memory_fabric._mcp_tools import read_combined_context_tool as read_combined_context_tool
    from memory_fabric._mcp_tools import read_global_memory_tool as read_global_memory_tool
    from memory_fabric._mcp_tools import read_memory_store_tool as read_memory_store_tool
    from memory_fabric._mcp_tools import read_section_tool as read_section_tool
    from memory_fabric._mcp_tools import write_failure_memory_tool as write_failure_memory_tool
    from memory_fabric._mcp_tools import write_local_memory_tool as write_local_memory_tool
    from memory_fabric._mcp_tools import write_memory_store_tool as write_memory_store_tool
    from memory_fabric._mcp_tools import (
        write_retrieval_fixture_tool as write_retrieval_fixture_tool,
    )
    from memory_fabric._mcp_tools import write_session_journal_tool as write_session_journal_tool

    for _handler in (
        initialize_memory_fabric_tool,
        read_combined_context_tool,
        read_section_tool,
        keyword_search_tool,
        context_for_task_tool,
        read_global_memory_tool,
        list_pending_reviews_tool,
        promote_review_tool,
        drop_review_tool,
        write_local_memory_tool,
        propose_memory_patch_tool,
        dream_tool,
        prepare_dream_payload_tool,
        apply_dream_results_tool,
        evaluate_memory_fabric_tool,
        evaluate_dream_quality_tool,
        write_memory_store_tool,
        read_memory_store_tool,
        list_memory_store_tool,
        delete_memory_store_tool,
        write_retrieval_fixture_tool,
        write_session_journal_tool,
        write_failure_memory_tool,
    ):
        mcp.tool()(tool_handler(_handler))

    mcp.resource(
        "memory-fabric://context/{encoded_cwd}",
        name="memory-fabric-context",
        title="Memory Fabric — Project Context",
        description=(
            "Startup project steering and memory maps (same as a no-query context read). "
            "Auto-fetched by MCP clients that support Resources at session start."
        ),
        mime_type="text/plain",
        **workspace_resource_options(),
    )(memory_context_resource)

    mcp.resource(
        "memory-fabric://index/{encoded_cwd}",
        name="memory-fabric-index",
        title="Memory Fabric — Memory Index",
        description=(
            "Lightweight section index (index.md only). Use this for discovery — "
            "to know what memory sections exist before doing targeted reads."
        ),
        mime_type="text/plain",
        **workspace_resource_options(),
    )(memory_index_resource)


def main(argv: list[str] | None = None) -> int:
    if mcp is None:
        raise SystemExit(
            "The optional `mcp` package is not installed. Install with: pipx inject memory-fabric mcp"
        )

    import argparse

    parser = argparse.ArgumentParser(
        prog="memory-fabric-mcp", description="Memory Fabric MCP Server"
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse"],
        default="stdio",
        help="Transport protocol to use (default: stdio)",
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="Host address for SSE transport (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Port for SSE transport (default: 8000)"
    )
    parser.add_argument(
        "--allow-all-origins",
        action="store_true",
        help="Allow all origins and disable DNS rebinding protection (useful for Open WebUI)",
    )

    args = parser.parse_args(argv)

    if args.transport == "sse":
        print(f"Starting Memory Fabric MCP server on sse://{args.host}:{args.port}")
    run_server(mcp, args.transport, args.host, args.port, args.allow_all_origins)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
