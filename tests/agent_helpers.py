"""Helper dùng chung cho tests gọi MCP write tool qua approval flow thật.

Flow: gọi tool -> nhận denial requires_approval -> request_approval ->
resolve_approval(approve=True) -> retry cùng args -> thành công.
"""

from product_os import agent_runtime, mcp_server


def call_gated_write(fn, *args, **kwargs):
    """Gọi MCP tool; nếu bị approval gate chặn thì approve rồi retry 1 lần."""
    res = fn(*args, **kwargs)
    if not (isinstance(res, dict) and res.get("requires_approval")):
        return res
    db = mcp_server._ledger_db()
    rid = agent_runtime.ensure_session_run(db)
    req = res["approval_request"]
    approval = agent_runtime.request_approval(db, rid, req["action"], req["detail"])
    agent_runtime.resolve_approval(db, approval["approval_id"], approve=True)
    return fn(*args, **kwargs)
