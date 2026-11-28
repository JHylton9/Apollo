"""Streamlit dashboard for Apollo chat, citations, telemetry, and officer review."""

from __future__ import annotations
from typing import Any

import streamlit as st

from apollo.agents.session import(
    ApolloSession,
    PendingAction,
    Turn,
    approve,
    edit,
    reject,
    respond,
)

from apollo.middleware import redact_text

def coerce_value(original: Any, text: str) -> Any:
    # In order to keep the edited tool arguments in their original simple type.
    if original is None and not text.strip():
        return None
    if isinstance(original, bool):
        return text.strip().casefold() in {"true", "yes", "1"}
    if isinstance(original, int) and not isinstance(original, bool):
        return int(text)
    if isinstance(original, float):
        return float(text)
    return text

def turn_entry(turn: Turn) -> dict[str, Any]:
    # This is to save the visible answer and its activity metadata in chat history.
    if turn.answer:
        content = turn.answer
    elif turn.awaiting_review:
        content = "⏳ This request is waiting for officer review."
    else:
        content = "⚠️ This turn ended without a text answer."

    return {
        "role": "assistant",
        "content": content,
        "tool_calls": turn.tool_calls,
        "delegations": turn.delegations,
        "middleware": turn.middleware_events,
        "citations": turn.citations,
    }

def render_entry(entry :dict[str, Any]) -> None:
    with st.chat_message(entry["role"]):
        st.markdown(entry["content"])

        if (
            entry.get("tool_calls")
            or entry.get("delegations")
            or entry.get("middleware")
        ):
            with st.expander("Activity"):
                # Tool activity will be shown without exposing the agent's private reasoning.
                for tool_name in entry.get("tool_calls", []):
                    st.write(f"Tool called: `{tool_name}`")

                for item in entry.get("delegations", []):
                    tools = ", ".join(item.get("tool_calls", [])) or "none"
                    st.write(
                        f"Delegated to **{item['subagent']}** "
                        f"(tools: {tools}; "
                        f"{item.get('quarantined_messages', 0)} messages kept private)"
                    )
                for event in entry.get("middleware", []):
                    label = event["middleware"]
                    if label == "PII":
                        kinds = ", ".join(event.get("redacted", []))
                        st.write(f"**PII redacted**: {kinds or 'sensitive data'}")
                    elif label == "HumanInTheLoopMiddleware":
                        st.write(
                            f"**Officer review**: {event.get('decision')} "
                            f"`{event.get('tool')}`"
                        )
                    else:
                        st.write(f"**{label}**")

        if entry.get("citations"):
            with st.expander("Sources"):
                for citation in entry["citations"]:
                    source = citation.get("source", "Source")
                    page = citation.get("page")
                    rank = citation.get("rank")
                    score = citation.get("score")
                    pipeline = citation.get("pipeline")

                    label = source
                    if page:
                        label += f", page {page}"
                    if rank:
                        label += f" · rank {rank}"
                    # This score decribes retrieval similarity, not confidence in Apollo's answer.
                    if score is not None:
                        label += f" · retrieval similarity {score:.2f}"
                    if pipeline:
                        label += f" · {pipeline}"
                    st.write(label)

def edit_fields(action: PendingAction, key_prefix: str) -> dict[str, Any]:
    # Return edited arguments in the types expected by the action tools.
    edited: dict[str, Any] = {}
    for name, original in action.args.items():
        if isinstance(original, bool):
            # Using an explicit choice so a typo cannot silently become False.
            edited[name] = st.selectbox(
                name,
                options=[True, False],
                index=0 if original else 1,
                key=f"{key_prefix}_{name}",
            )
            continue

        # Give longer action text room to edit across multiple lines.
        if name in {"body", "details"}:
            text = st.text_area(
                name,
                value="" if original is None else str(original),
                key=f"{key_prefix}_{name}",
            )
        else:
            text = st.text_input(
                name,
                value="" if original is None else str(original),
                key=f"{key_prefix}_{name}",
            )
        edited[name] = coerce_value(original, text)
    return edited

def main() -> None:
    st.set_page_config(page_title="Apollo JCF Assistant", page_icon="🛡️", layout="wide")
    st.title("Apollo JCF Assistant")
    st.caption("Public safety information with officer review for simulated actions.")

    # Keep the agent session and transcript in session_state because Streamlit reruns after interactions.
    if "apollo_session" not in st.session_state:
        st.session_state.apollo_session = ApolloSession()
        st.session_state.chat_history = []
        st.session_state.pending_turn = None

    session: ApolloSession = st.session_state.apollo_session

    with st.sidebar:
        st.caption(f"Conversation: {session.thread_id[:8]}")
        if session.pending:
            st.caption("Complete the pending officer review before starting a new conversation.")
        # A new conversation needs a fresh agent thread and empty chat and review state.
        if st.button("New conversation", disabled=bool(session.pending)):
            st.session_state.apollo_session = ApolloSession()
            st.session_state.chat_history = []
            st.session_state.pending_turn = None
            st.rerun()

    for entry in st.session_state.chat_history:
        render_entry(entry)
    
    pending_turn: Turn | None = st.session_state.pending_turn
    if pending_turn and pending_turn.awaiting_review:
        st.subheader("Officer review required")
        st.info("Review each proposed action before it runs.")

        with st.form("officer_review"):
            decisions: list[dict[str, Any] | None]= []

            #Collects one decision per pending action in the order ApolloSession.review() expects.
            for index, action in enumerate(pending_turn.pending, start=1):
                st.markdown(f"#### Review {index}: `{action.name}`")
                st.write(action.description)
                st.json(action.args)

                options = [
                    "Choose a decision",
                    *[
                        name
                        for name in ["approve", "edit", "reject", "respond"]
                        if name in action.allowed_decisions
                    ],
                ]
                choice = st.selectbox(
                    "Decision",
                    options,
                    key = f"decision_{session.thread_id}_{len(st.session_state.chat_history)}_{index}_{action.name}",
                )

                # Keep decisions and edited arguments in one form so they are submitted together.
                edited_args = edit_fields(
                    action,
                    f"edit_{session.thread_id}_{len(st.session_state.chat_history)}_{index}_{action.name}",
                )
                reason = st.text_input(
                    "Reason for rejection (if rejecting)",
                    key = f"reason_{session.thread_id}_{len(st.session_state.chat_history)}_{index}_{action.name}",
                )
                response = st.text_input(
                    "Message to Apollo (if responding)",
                    key = f"response_{session.thread_id}_{len(st.session_state.chat_history)}_{index}_{action.name}",
                )
                st.divider()

                if choice == "Choose a decision":
                    decisions.append(None)
                elif choice == "approve":
                    decisions.append(approve())
                elif choice == "edit":
                    decisions.append(edit(action.name, edited_args))
                elif choice == "reject":
                    decisions.append(reject(reason))
                else:
                    decisions.append(respond(response))

            submitted = st.form_submit_button("Submit review decisions")

        # Preventing the form from resuming Apollo until all actions have a decision.
        if submitted:
            if any(decision is None for decision in decisions):
                st.error("Choose a decision for each pending action before submitting.")
            elif any(
                decision["type"] in {"reject", "respond"}
                and not decision.get("message", "").strip()
                for decision in decisions
                if decision is not None
            ):
                st.error("Enter a reason or response before submitting.")
            else:
                try:
                    with st.spinner("Resuming after officer review..."):
                        turn = session.review(
                            [
                                decision 
                                for decision in decisions
                                if decision is not None
                            ]
                        )
                except Exception:
                    st.error(f"Could not submit the review. Please try again.")
                else:
                    st.session_state.chat_history.append(turn_entry(turn))
                    st.session_state.pending_turn = turn if turn.awaiting_review else None
                    st.rerun()

    elif prompt := st.chat_input("Ask Apollo a question"):
        # Redact the transcript copy; session.ask() separately protects the agent's saved history.
        display_prompt, _ = redact_text(prompt) # Making display_prompt a string that st.markdown() can display
        st.session_state.chat_history.append(
            {"role": "user", "content": display_prompt}
        )
        try:
            with st.spinner("Apollo is working..."):
                turn = session.ask(prompt)
        except Exception:
            st.session_state.chat_history.append(
                {"role": "assistant",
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