# Phase 3: Front-end

Apollo's Phase 3 dashboard provdided a conversational interface to the JCF assistant, source citations, agent activity, and officer review for high-risk actions.


## Features
- Multi-turn chat using `ApolloSession`
- Activity details for tools calls, specialist delegation, and middleware events
- Source citations showing document, page when available, retrieval rank, pipeline, and similarity score
- Officer review controls for pending actions: approve, edit, reject, or respond
- PII redaction in the displayed chat transcript and agent conversation history
- Light theme with dark text

The displayed similarity score describes retrieval similarity; it is not a confidence score for the answer.


## Run locally
1. Install the project dependencies:
    ```powershell
    uv sync

2. Copy `.env.example.` to `.env`

3. Fill in `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, and
    `APOLLO_CHAT_DEVELOPMENT` using a working Foundry development.
    Keep `.env` private; do not commit it.

4. Start the dashboard from the project root:
    ```powershell
    uv run streamlit run .\srsc\apollo\ui\app.py


## Known Limits
- The dashboard requires a working Foundry deployment to answer questions.
- Citations and activity details depend on the tools and retrieval results for each turn.
- High-risk actions are simulated and recorded locally; the app does not send real emails.