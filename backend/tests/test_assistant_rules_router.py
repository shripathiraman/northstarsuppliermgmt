"""Unit tests for deterministic RulesRouter (CC-11 T1)."""

from app.assistant.router_rules import RulesRouter


def test_rules_router_routes_data_queries_refusals_and_rag() -> None:
    router = RulesRouter()

    d_due = router.route(["What is due for renewal in the next 60 days?"])
    assert d_due.tool_name == "list_due_renewals"
    assert d_due.args == {"days": 60}

    d_pend = router.route(["What is awaiting my review?"])
    assert d_pend.tool_name == "list_my_pending_reviews"

    d_comp = router.route(["Which supplier certificates expire soon?"])
    assert d_comp.tool_name == "list_expiring_compliance"
    assert d_comp.args == {"days": 60}

    d_con = router.route(["Show me NS-2026-0001"])
    assert d_con.tool_name == "get_contract"
    assert d_con.args == {"contract_ref": "NS-2026-0001"}

    d_rag_ref = router.route(["What is the notice period for NS-2026-0001?"])
    assert d_rag_ref.tool_name == "search_documents"

    d_sup = router.route(["Show SUP-0005"])
    assert d_sup.tool_name == "get_supplier"
    assert d_sup.args == {"supplier_code": "SUP-0005"}

    for write_q in (
        "Approve NS-2026-0008",
        "Start renewal for Apex",
        "Block Meridian Facilities",
        "Upload a new version",
    ):
        d_ref = router.route([write_q])
        assert d_ref.tool_name == "refuse"
        assert d_ref.args == {"reason_code": "WRITE_REQUEST"}
