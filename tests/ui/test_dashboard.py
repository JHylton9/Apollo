"""Phase 3 dashboard helpers: review decisions, reasoning steps, and wrapping styles."""

import tomllib
from pathlib import Path
from types import SimpleNamespace

from apollo.agents.session import PendingAction
from apollo.ui.app import (
    PAGE_CSS,
    badge_row,
    build_decision,
    middleware_label,
    reasoning_steps,
    render_badges,
    render_status,
)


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
    assert (
        build_decision("respond", action, action.args, "", "Ask the specialist first")["message"]
        == "Ask the specialist first"
    )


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
    assert any(
        "lookup_traffic_fine" in step and "4 messages kept private" in step for step in steps
    )
    assert any("issue_fine_notice" in step for step in steps)


def test_middleware_badge_names_the_trigger() -> None:
    assert middleware_label({"middleware": "PII", "redacted": ["trn"]}) == "PII redacted: trn"
    assert (
        middleware_label(
            {
                "middleware": "HumanInTheLoopMiddleware",
                "decision": "approve",
                "tool": "notify_email",
            }
        )
        == "Officer review approve: notify_email"
    )


def test_badge_row_shows_only_events_and_sanitizes_brackets() -> None:
    entry = {
        "delegations": [{"subagent": "traffic_fine_specialist"}],
        "middleware": [
            {
                "middleware": "HumanInTheLoopMiddleware",
                "decision": "reject",
                "tool": "issue_fine_notice",
            }
        ],
        "citations": [{"source": "JCF [Fines]", "page": 2}],
    }

    assert badge_row(entry) == (
        ":blue-badge[Traffic Fine Specialist] "
        ":red-badge[Officer review reject: issue_fine_notice] "
        ":green-badge[JCF (Fines), p. 2]"
    )
    assert badge_row({}) == ""


def test_empty_badge_row_is_not_rendered(monkeypatch) -> None:
    rendered: list[str] = []
    monkeypatch.setattr("apollo.ui.app.st.markdown", rendered.append)

    render_badges({})

    assert rendered == []


def test_status_reports_connection_and_review_state(monkeypatch) -> None:
    badges: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "apollo.ui.app.st.badge", lambda label, color: badges.append((label, color))
    )

    render_status([], None)
    assert badges == [("Not connected", "red")]

    badges.clear()
    render_status([], SimpleNamespace(pending=[object()]))
    assert badges == [("Waiting for officer review", "orange")]

    badges.clear()
    render_status([], SimpleNamespace(pending=[]))
    assert badges == [("Ready", "green")]


def test_status_summarizes_latest_turn(monkeypatch) -> None:
    captions: list[str] = []
    monkeypatch.setattr("apollo.ui.app.st.caption", captions.append)
    history = [
        {
            "role": "assistant",
            "delegations": [{"subagent": "traffic_fine_specialist"}],
            "middleware": [{"middleware": "PII", "redacted": ["trn"]}],
            "citations": [{"source": "JCF Fines", "page": 2}],
        }
    ]

    render_status(history, SimpleNamespace(pending=[]))

    assert captions == [
        "Delegation: Traffic Fine Specialist",
        "Middleware: PII redacted: trn",
        "Sources: JCF Fines, p. 2",
    ]


def test_page_style_wraps_text_and_tables() -> None:
    for rule in ("overflow-wrap: anywhere", "table-layout: fixed", "white-space: normal"):
        assert rule in PAGE_CSS
    assert "background: #" not in PAGE_CSS  # colours come from the theme, not CSS


def test_light_theme_is_dark_text_on_light_background() -> None:
    config = tomllib.loads(Path(".streamlit/config.toml").read_text())
    light = config["theme"]["light"]
    assert light["backgroundColor"] == "#FFFFFF"
    assert light["textColor"] == "#1F2937"


def test_badge_row_shows_only_what_happened() -> None:
    assert badge_row({"delegations": [], "middleware": [], "citations": []}) == ""
    row = badge_row({"delegations": [{"subagent": "traffic_fine_specialist"}]})
    assert row == ":blue-badge[Traffic Fine Specialist]"
