"""Streamlit dashboard for Apollo chat, citations, telemetry, and officer review."""

from __future__ import annotations

import logging
from typing import Any, Literal

import streamlit as st

from apollo.agents.session import (
    ApolloSession,
    PendingAction,
    Turn,
    approve,
    edit,
    reject,
    respond,
)
from apollo.middleware import redact_text

logger = logging.getLogger(__name__)

# Colours come from .streamlit/config.toml.
# Wrapping keeps long legal rows and tool arguments in frame.
PAGE_CSS = """
<style>
  [data-testid="stChatMessage"],
  [data-testid="stMarkdownContainer"],
  [data-testid="stCaptionContainer"],
  p, li, label, span {
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  [data-testid="stMarkdownContainer"] table {
    display: table;
    width: 100%;
    max-width: 100%;
    table-layout: fixed;
    border-collapse: collapse;
  }
  [data-testid="stMarkdownContainer"] th,
  [data-testid="stMarkdownContainer"] td {
    white-space: normal !important;
    overflow-wrap: anywhere;
    word-break: break-word;
    vertical-align: top;
  }
  pre, code {
    white-space: pre-wrap !important;
    word-break: break-word;
    max-width: 100%;
  }
  /* Keep the officer review panel in view while the conversation scrolls. */
  .st-key-review_panel {
    position: sticky;
    top: 3.5rem;
    max-height: calc(100vh - 10rem);
    overflow-y: auto;
    padding-right: 0.25rem;
  }
</style>
"""

SUBAGENT_LABELS = {
    "traffic_fine_specialist": "Traffic Fine Specialist",
    "crime_statistics_analyst": "Crime Statistics Analyst",
    "ask_traffic_specialist": "Traffic Fine Specialist",
    "ask_crime_analyst": "Crime Statistics Analyst",
}

DECISION_BUTTONS = (
    ("approve", "Approve"),
    ("edit", "Edit"),
    ("reject", "Reject"),
    ("respond", "Respond"),
)


def coerce_value(original: Any, text: str) -> Any:
    """Keep an edited tool argument in the simple type the tool expects."""
    if original is None and not text.strip():
        return None
    if isinstance(original, bool):
        return text.strip().casefold() in {"true", "yes", "1"}
    if isinstance(original, int) and not isinstance(original, bool):
        return int(text)
    if isinstance(original, float):
        return float(text)
    return text


def build_decision(
    choice: str | None,
    action: PendingAction,
    args: dict[str, Any],
    reason: str,
    response: str,
) -> dict[str, Any]:
    """Turn one button choice into the decision ApolloSession.review expects."""
    if choice not in action.allowed_decisions:
        raise ValueError(f"Choose a decision for {action.name}.")
    if choice == "approve":
        return approve()
    if choice == "edit":
        return edit(action.name, args)
    if choice == "reject":
        if not reason.strip():
            raise ValueError(f"Enter a reason before rejecting {action.name}.")
        return reject(reason)
    if not response.strip():
        raise ValueError(f"Enter a message before responding to {action.name}.")
    return respond(response)


def subagent_label(name: str) -> str:
    return SUBAGENT_LABELS.get(name, name.replace("_", " "))


def reasoning_steps(entry: dict[str, Any]) -> list[str]:
    """Coordinator steps, then the work that stayed inside each specialist."""
    steps: list[str] = []
    for name in entry.get("tool_calls") or []:
        if name in {"ask_traffic_specialist", "ask_crime_analyst"}:
            steps.append(
                f"Delegated to the {subagent_label(name)}. "
                "That specialist's tool outputs stay out of this conversation."
            )
        else:
            steps.append(f"Called {name}.")
    for item in entry.get("delegations") or []:
        tools = ", ".join(item.get("tool_calls") or []) or "no further tools"
        kept = item.get("quarantined_messages", 0)
        steps.append(
            f"{subagent_label(item['subagent'])} worked in a fresh context "
            f"({tools}; {kept} messages kept private)."
        )
    return steps


def middleware_label(event: dict[str, Any]) -> str:
    label = str(event.get("middleware") or "Middleware")
    if label == "PII":
        kinds = ", ".join(event.get("redacted") or [])
        return f"PII redacted: {kinds}" if kinds else "PII redacted"
    if label == "HumanInTheLoopMiddleware":
        decision = event.get("decision") or "paused"
        tool = event.get("tool") or "action"
        return f"Officer review {decision}: {tool}"
    if event.get("tool"):
        return f"{label}: {event['tool']}"
    if event.get("subagent"):
        return f"{label} ({subagent_label(str(event['subagent']))})"
    return label


def citation_label(citation: dict[str, Any]) -> str:
    label = str(citation.get("source") or "Source")
    page = citation.get("page")
    rank = citation.get("rank")
    score = citation.get("score")
    pipeline = citation.get("pipeline")
    if page:
        label += f", p. {page}"
    if rank:
        label += f", rank {rank}"
    if score is not None:
        label += f", similarity {float(score):.2f}"
    if pipeline:
        label += f", {pipeline}"
    return label


def middleware_color(event: dict[str, Any]) -> Literal["red", "green", "orange"]:
    if event.get("middleware") == "HumanInTheLoopMiddleware" and event.get("decision") == "reject":
        return "red"
    if event.get("middleware") == "HumanInTheLoopMiddleware" and event.get("decision") == "approve":
        return "green"
    return "orange"


def _badge(label: str, color: str) -> str:
    safe = label.replace("[", "(").replace("]", ")")
    return f":{color}-badge[{safe}]"


def badge_row(entry: dict[str, Any]) -> str:
    """Delegation, middleware, and source badges as one line of markdown."""
    badges = [
        _badge(subagent_label(delegation["subagent"]), "blue")
        for delegation in entry.get("delegations") or []
    ]
    badges += [
        _badge(middleware_label(event), middleware_color(event))
        for event in entry.get("middleware") or []
    ]
    badges += [
        _badge(citation_label(citation), "green") for citation in entry.get("citations") or []
    ]
    return " ".join(badges)


def render_badges(entry: dict[str, Any]) -> None:
    """Show only what happened this turn; an empty row stays hidden."""
    if row := badge_row(entry):
        st.markdown(row)


def turn_entry(turn: Turn) -> dict[str, Any]:
    """Save the visible answer and its activity metadata in chat history."""
    if turn.answer:
        content = turn.answer
    elif turn.awaiting_review:
        content = "This request is waiting for officer review."
    else:
        content = "This turn ended without a text answer."
    return {
        "role": "assistant",
        "content": content,
        "tool_calls": turn.tool_calls,
        "delegations": turn.delegations,
        "middleware": turn.middleware_events,
        "citations": turn.citations,
    }


def render_entry(entry: dict[str, Any]) -> None:
    with st.chat_message(entry["role"]):
        if entry["role"] == "assistant":
            render_badges(entry)
            st.markdown(entry["content"])
            steps = reasoning_steps(entry)
            if steps:
                with st.expander(f"Reasoning ({len(steps)} steps)"):
                    st.markdown("\n".join(f"{n}. {step}" for n, step in enumerate(steps, 1)))
        else:
            st.markdown(entry["content"])


def argument_table(args: dict[str, Any]) -> None:
    """Show proposed tool arguments in a table that wraps inside the panel."""
    lines = ["| Argument | Proposed value |", "|---|---|"]
    for name, value in args.items():
        shown = "" if value is None else str(value).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| `{name}` | {shown} |")
    st.markdown("\n".join(lines))


def edit_fields(action: PendingAction, key_prefix: str) -> dict[str, Any]:
    """Return edited arguments in the types expected by the action tools."""
    edited: dict[str, Any] = {}
    for name, original in action.args.items():
        if isinstance(original, bool):
            edited[name] = st.selectbox(
                name,
                options=[True, False],
                index=0 if original else 1,
                key=f"{key_prefix}_{name}",
            )
            continue
        widget = st.text_area if name in {"body", "details"} else st.text_input
        text = widget(
            name,
            value="" if original is None else str(original),
            key=f"{key_prefix}_{name}",
        )
        try:
            edited[name] = coerce_value(original, text)
        except ValueError:
            st.caption(f"{name} must match the original value's type.")
            edited[name] = original
    return edited


def _choice_key(thread_id: str, history_length: int, index: int, name: str) -> str:
    return f"hitl_{thread_id}_{history_length}_{index}_{name}"


def render_review_panel(
    session: ApolloSession | None,
    pending_turn: Turn | None,
    history_length: int,
) -> None:
    """Dedicated panel: inspect each paused action and choose a review decision."""
    st.subheader("Officer review")
    if session is None:
        st.caption("Review controls appear here once the assistant is connected.")
        return
    if not pending_turn or not pending_turn.awaiting_review:
        st.caption(
            "No action is waiting. Issuing a fine notice, sending an official email, "
            "or logging a sighting pauses here until an officer decides."
        )
        return

    st.info("Inspect every argument, then click Approve, Edit, Reject, or Respond.")
    prepared: list[dict[str, Any]] = []
    for index, action in enumerate(pending_turn.pending, start=1):
        st.markdown(f"**Review {index}: {action.name}**")
        if action.description:
            st.caption(action.description)
        argument_table(action.args)
        choice_key = _choice_key(session.thread_id, history_length, index, action.name)
        allowed = [(v, label) for v, label in DECISION_BUTTONS if v in action.allowed_decisions]
        for row_start in range(0, len(allowed), 2):
            columns = st.columns(2)
            pair = allowed[row_start : row_start + 2]
            for column, (value, label) in zip(columns, pair, strict=False):
                selected = st.session_state.get(choice_key) == value
                if column.button(
                    label,
                    key=f"{choice_key}_{value}",
                    type="primary" if selected else "secondary",
                    width="stretch",
                ):
                    st.session_state[choice_key] = value
                    st.rerun()
        choice = st.session_state.get(choice_key)
        edited = (
            edit_fields(action, f"edit_{choice_key}") if choice == "edit" else dict(action.args)
        )
        reason = ""
        response = ""
        if choice == "reject":
            reason = st.text_input("Reason for rejection", key=f"reason_{choice_key}")
        elif choice == "respond":
            response = st.text_input("Message to Apollo", key=f"response_{choice_key}")
        prepared.append(
            {
                "action": action,
                "choice": choice,
                "edited": edited,
                "reason": reason,
                "response": response,
            }
        )
        st.divider()

    if st.button("Submit review decisions", type="primary"):
        try:
            decisions = [
                build_decision(
                    item["choice"],
                    item["action"],
                    item["edited"],
                    item["reason"],
                    item["response"],
                )
                for item in prepared
            ]
        except ValueError as exc:
            st.error(str(exc))
            return
        try:
            with st.spinner("Resuming after officer review..."):
                turn = session.review(decisions)
        except Exception:
            logger.exception("Officer review submission failed")
            st.error("Could not submit the review. Please try again.")
        else:
            st.session_state.chat_history.append(turn_entry(turn))
            st.session_state.pending_turn = turn if turn.awaiting_review else None
            st.rerun()


def ensure_session() -> tuple[ApolloSession | None, str | None]:
    """Create the agent session, or keep the shell open and show a configuration error."""
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
        st.session_state.pending_turn = None
    if "apollo_session" in st.session_state:
        return st.session_state.apollo_session, None
    if message := st.session_state.get("apollo_start_failed"):
        return None, message
    try:
        st.session_state.apollo_session = ApolloSession()
    except Exception as exc:
        message = str(exc)
        st.session_state.apollo_start_failed = message
        return None, message
    return st.session_state.apollo_session, None


def _latest_assistant(history: list[dict[str, Any]]) -> dict[str, Any] | None:
    for entry in reversed(history):
        if entry.get("role") == "assistant":
            return entry
    return None


def render_status(history: list[dict[str, Any]], session: ApolloSession | None) -> None:
    """Sidebar summary of the latest turn: who worked, what fired, what was cited."""
    st.markdown("**System status**")
    if session is None:
        st.badge("Not connected", color="red")
        return
    if session.pending:
        st.badge("Waiting for officer review", color="orange")
    else:
        st.badge("Ready", color="green")
    latest = _latest_assistant(history)
    if latest is None:
        return
    rows = {
        "Delegation": [subagent_label(d["subagent"]) for d in latest.get("delegations") or []],
        "Middleware": [middleware_label(e) for e in latest.get("middleware") or []],
        "Sources": [citation_label(c) for c in latest.get("citations") or []],
    }
    for title, items in rows.items():
        st.caption(f"{title}: " + ("; ".join(items) if items else "none"))


def main() -> None:
    st.set_page_config(page_title="Apollo JCF Assistant", page_icon="🛡️", layout="wide")
    st.markdown(PAGE_CSS, unsafe_allow_html=True)
    st.title("Apollo JCF Assistant")
    st.caption("Public safety information with officer review for simulated actions.")

    session, session_error = ensure_session()

    with st.sidebar:
        st.markdown("### 🛡️ Apollo")
        st.caption("JCF public safety assistant")
        st.divider()
        render_status(st.session_state.chat_history, session)
        st.divider()
        if session is not None:
            st.caption(f"Conversation: {session.thread_id[:8]}")
        if session is not None and session.pending:
            st.caption("Complete the pending officer review before starting a new conversation.")
        new_chat_blocked = session is None or bool(session and session.pending)
        if st.button("New conversation", disabled=new_chat_blocked):
            try:
                st.session_state.apollo_session = ApolloSession()
            except Exception as exc:
                st.session_state.apollo_start_failed = str(exc)
                st.session_state.pop("apollo_session", None)
            else:
                st.session_state.pop("apollo_start_failed", None)
                st.session_state.chat_history = []
                st.session_state.pending_turn = None
            st.rerun()
        if session_error and st.button("Retry connection"):
            st.session_state.pop("apollo_start_failed", None)
            st.session_state.pop("apollo_session", None)
            st.rerun()

    chat_col, review_col = st.columns([1.65, 1], gap="large")
    with chat_col:
        st.subheader("Conversation")
        if session_error:
            st.error(session_error)
            st.caption(
                "Copy .env.example to .env and set APOLLO_LLM_PROVIDER and its key "
                "(GROQ_API_KEY for Groq; none for a local Ollama model)."
            )
        for entry in st.session_state.chat_history:
            render_entry(entry)
    with review_col, st.container(key="review_panel"):
        render_review_panel(
            session,
            st.session_state.pending_turn,
            len(st.session_state.chat_history),
        )

    waiting = session is not None and bool(session.pending)
    prompt = st.chat_input(
        "Ask Apollo a question",
        disabled=session is None or waiting,
    )
    if session is None or not prompt:
        return
    display_prompt, _ = redact_text(prompt)
    st.session_state.chat_history.append({"role": "user", "content": display_prompt})
    try:
        with st.spinner("Apollo is working..."):
            turn = session.ask(prompt)
    except Exception:
        logger.exception("Apollo request failed")
        st.session_state.chat_history.append(
            {
                "role": "assistant",
                "content": "Could not complete the request. Please try again.",
            }
        )
        st.rerun()
    else:
        st.session_state.chat_history.append(turn_entry(turn))
        st.session_state.pending_turn = turn if turn.awaiting_review else None
        st.rerun()


if __name__ == "__main__":
    main()
