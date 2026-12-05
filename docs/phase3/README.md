# Phase 3: Front-end

The dashboard is a light-themed Streamlit app. It shows the conversation, the agent's
reasoning steps, source citations, and a separate officer-review panel for high-risk actions.

## What the screen contains

- Multi-turn chat. Each reply shows numbered reasoning steps (delegations and tool calls),
  then the answer.
- Status badges for the subagent that ran, any middleware that fired, and each retrieved
  source (document, page, rank, pipeline, retrieval similarity).
- A dedicated Officer review panel. Pending actions list every argument in a wrapping table.
  Approve, Edit, Reject, and Respond are buttons. Edit opens the arguments; reject and
  respond ask for the officer's text. Nothing runs until every pending action has a decision.
- Light background, dark text, wrapping copy, and tables that stay inside the column.

The similarity badge is retrieval similarity. It is not a confidence score for the answer.

## Run locally

From the project root, with the virtual environment installed:

```powershell
uv sync
Copy-Item .env.example .env
uv run streamlit run src/apollo/ui/app.py
```

Set these in `.env` before asking a question:

- `APOLLO_LLM_PROVIDER`: `groq` (hosted open-weight models), `ollama` (a local model), or
  `foundry` (Microsoft Foundry).
- `GROQ_API_KEY` for Groq. Ollama needs no key. Foundry needs `AZURE_OPENAI_ENDPOINT`,
  `AZURE_OPENAI_API_KEY`, and `APOLLO_CHAT_DEPLOYMENT`.
- `APOLLO_CHAT_MODEL` (optional) to override the provider's default model.

Keep `.env` private. Do not commit it.

Ingest the PDFs first (`uv run apollo ingest --pipeline all`) so citations have a collection
to search.

## Limits

- Answers require a working model provider. The shell still opens if its settings are
  missing, and it shows the configuration error instead of a traceback.
- Groq's free plan has per-minute token limits. Rapid back-to-back questions can hit them;
  the retry middleware backs off, then reports the service as temporarily unavailable.
- Citations and badges depend on the tools used in that turn.
- High-risk actions are simulated and written to a local log. The app does not send email.
