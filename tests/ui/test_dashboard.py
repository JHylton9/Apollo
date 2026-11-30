"""Phase 3 dashboard helpers: review decisions, reasoning steps, and wrapping styles."""

from apollo.agents.session import PendingAction
from apollo.ui.app import PAGE_CSS, build_decision, middleware_label, reasoning_steps


def _action() -> PendingAction:
    return PendingAction(
        name="issue_fine_notice",
        args={"section": "76(4)", "offence": "school zone"},
        description="Issue an official traffic violation notice",
        allowed_decisions=["approve", "edit", "reject", "respond"],
    )


def test_each_review_button_builds_the_matching_decision() -> None:
    action = _action()
    assert build_decision("approve", action, action.args, "", "") == {"type": "approve"}
    edited = {"section": "72(4)", "offence": "seatbelt"}
    assert build_decision("edit", action, edited, "", "") == {
        "type": "edit",
        "edited_action": {"name": "issue_fine_notice", "args": edited},
    }
    assert build_decision("reject", action, action.args, "Wrong driver", "")["type"] == "reject"
    assert build_decision("respond", action, action.args, "", "Ask the specialist first")[
        "message"
    ] == "Ask the specialist first"


def test_reject_and_respond_require_text() -> None:
    action = _action()
    for choice, blank in (("reject", ""), ("respond", "")):
        try:
            build_decision(
                choice,
                action,
                action.args,
                blank if choice == "reject" else "reason",
                blank if choice == "respond" else "note",
            )
        except ValueError as exc:
            assert action.name in str(exc)
        else:
            raise AssertionError(f"{choice} accepted an empty message")


def test_reasoning_steps_name_the_specialist_and_its_private_work() -> None:
    steps = reasoning_steps(
        {
            "tool_calls": ["ask_traffic_specialist", "issue_fine_notice"],
            "delegations": [
                {
                    "subagent": "traffic_fine_specialist",
                    "tool_calls": ["lookup_traffic_fine"],
                    "quarantined_messages": 4,
                }
            ],
        }
    )
    assert any("Traffic Fine Specialist" in step and "stay out" in step for step in steps)
    assert any("lookup_traffic_fine" in step and "4 messages kept private" in step for step in steps)
    assert any("issue_fine_notice" in step for step in steps)


def test_middleware_badge_names_the_trigger() -> None:
    assert middleware_label({"middleware": "PII", "redacted": ["trn"]}) == "PII redacted: trn"
    assert (
        middleware_label(
            {"middleware": "HumanInTheLoopMiddleware", "decision": "approve", "tool": "notify_email"}
        )
        == "Officer review approve: notify_email"
    )


def test_page_style_wraps_text_and_tables_on_a_light_surface() -> None:
    assert "background: #ffffff" in PAGE_CSS
    assert "color: #1f2937" in PAGE_CSS
    assert "overflow-wrap: anywhere" in PAGE_CSS
    assert "table-layout: fixed" in PAGE_CSS
    assert "white-space: normal" in PAGE_CSS
