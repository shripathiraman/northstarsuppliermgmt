"""Unit tests for GroqRouter with httpx.MockTransport (CC-11 T2, zero network)."""

import json

import httpx

from app.assistant.router_groq import GroqRouter
from app.assistant.schemas import AssistantScope


async def test_ac_22_6_and_7_groq_router_rewrites_followup_and_sends_minimal_payload() -> None:
    captured_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "type": "function",
                                    "function": {
                                        "name": "search_documents",
                                        "arguments": json.dumps(
                                            {
                                                "question": "What is the notice period for the Meridian Facilities contract?",
                                                "standalone_question": "What is the notice period for the Meridian Facilities contract?",
                                            }
                                        ),
                                    },
                                }
                            ]
                        }
                    }
                ]
            },
        )

    router = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(handler),
    )
    decision = await router.route(
        ["What is the notice period for NS-2026-0001?", "and for Meridian?"],
        scope=AssistantScope(type="contract", id="11111111-1111-1111-1111-111111111111"),
    )

    assert decision.router == "groq"
    assert decision.tool_name == "search_documents"
    assert "Meridian" in decision.standalone_question

    # AC-22.7 & AC-22.10: request contains ONLY system prompt (with scope type), user questions, and tools
    assert len(captured_payloads) == 1
    sent = captured_payloads[0]
    assert sent["model"] == "openai/gpt-oss-120b"
    assert sent["tool_choice"] == "required"
    roles = [m["role"] for m in sent["messages"]]
    assert roles == ["system", "user", "user"]
    assert "11111111-1111-1111-1111-111111111111" not in json.dumps(sent)
    assert "Scope: contract" in sent["messages"][0]["content"]
    assert len(sent["tools"]) == 7


async def test_ac_22_8_groq_fallback_to_rules_on_errors() -> None:
    # 1. HTTP 429
    r_429 = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(lambda req: httpx.Response(429, text="rate limit")),
    )
    d1 = await r_429.route(["What is due for renewal in the next 60 days?"])
    assert d1.router == "rules"
    assert d1.tool_name == "list_due_renewals"
    assert d1.args == {"days": 60}

    # 2. Timeout
    def _timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    r_to = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(_timeout),
    )
    d2 = await r_to.route(["What is awaiting my review?"])
    assert d2.router == "rules"
    assert d2.tool_name == "list_my_pending_reviews"

    # 3. Unknown tool
    r_unk = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "type": "function",
                                        "function": {
                                            "name": "approve_contract",
                                            "arguments": json.dumps({"standalone_question": "x"}),
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        ),
    )
    d3 = await r_unk.route(["Approve NS-2026-0008"])
    assert d3.router == "rules"
    assert d3.tool_name == "refuse"

    # 4. Invalid arguments (days=9999 > 365)
    r_bad_args = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "type": "function",
                                        "function": {
                                            "name": "list_due_renewals",
                                            "arguments": json.dumps(
                                                {"days": 9999, "standalone_question": "due"}
                                            ),
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        ),
    )
    d4 = await r_bad_args.route(["What is due for renewal in the next 45 days?"])
    assert d4.router == "rules"
    assert d4.tool_name == "list_due_renewals"
    assert d4.args == {"days": 45}


def _groq_choosing(tool_name: str, arguments: dict) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "type": "function",
                                    "function": {
                                        "name": tool_name,
                                        "arguments": json.dumps(arguments),
                                    },
                                }
                            ]
                        }
                    }
                ]
            },
        )

    return httpx.MockTransport(handler)


async def test_ac_22_17_groq_get_contract_for_clause_question_routes_to_search_documents() -> None:
    router = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=_groq_choosing("get_contract", {"contract_ref": "NS-2026-0001"}),
    )
    decision = await router.route(["What is the notice period for NS-2026-0001?"])

    assert decision.router == "groq"
    assert decision.tool_name == "search_documents"
    assert decision.args == {"question": "What is the notice period for NS-2026-0001?"}
    assert decision.standalone_question == "What is the notice period for NS-2026-0001?"


async def test_ac_22_17_groq_get_contract_for_plain_lookup_is_kept() -> None:
    router = GroqRouter(
        api_key="test-key",
        model="openai/gpt-oss-120b",
        transport=_groq_choosing("get_contract", {"contract_ref": "NS-2026-0001"}),
    )
    decision = await router.route(["Show contract NS-2026-0001"])

    assert decision.router == "groq"
    assert decision.tool_name == "get_contract"
    assert decision.args["contract_ref"] == "NS-2026-0001"
