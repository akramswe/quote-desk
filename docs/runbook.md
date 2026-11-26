# Runbook

## Routine operation

1. Initialize a database and index using `quote-desk init`. Run from the repository root.
2. Process a text RFQ and inspect the resulting JSON. The `draft` record is authoritative; the model's summary is not.
3. Use `quote-desk quotes` to review pending drafts. Compare them with the original inquiry and policy before making a decision.
4. Approve or reject using the quote ID. A changed catalog price or insufficient stock blocks approval. Create a new draft if the catalog changed.
5. Use `quote-desk metrics` to inspect run outcomes, duration and token usage.

## Troubleshooting

- Missing tables: verify `--db` and run `init` against the intended database.
- Index mismatch: run `init` with the current embedding model; the old index is replaced.
- Claude error: check the model ID, key, account limits and internet connection. No automatic retry is implemented.
- Ollama error: verify that the server is running and both required models are downloaded.
- MCP startup failure: install `.[mcp]`, check the executable path and database path, and inspect the client/server stderr. Keep stdout reserved for MCP messages.
- Limit reached or provider failure: inspect pending drafts before repeating a request. Idempotency is scoped to one run; separate CLI invocations get separate run IDs.

## Guardrails

The model cannot set unit prices or subtotals. The draft operation checks the customer, SKU, integer quantity and stock inside a database transaction. The same request cannot create conflicting drafts. The custom agent requires explicit matching IDs and quantity plus completed lookup and policy calls before draft creation. A simple keyword filter routes explicit approval, discount and override requests to manual review. It is a conservative heuristic, not a general prompt-injection detector.

Neither the model nor the MCP server exposes approval, sending, shell execution, arbitrary SQL or external file access. Retrieved documents are untrusted references. A human must verify the original RFQ, catalog facts and summary; the model can still misread context or fabricate a summary. Approval is a local state transition, not identity verification. The application does not reserve stock or prevent separate quotes competing for the same inventory.

Run metrics record provider, status, latency and token counts. Set `INPUT_USD_PER_MTOK` and `OUTPUT_USD_PER_MTOK` to the applicable hosted model rates to estimate token cost. The estimate excludes embedding costs, cache pricing, infrastructure and review time. Raw RFQ content is not persisted by the CLI; drafts contain customer IDs and transaction details. SQLite is not encrypted or access-controlled by this application.

## Before using real data

Add authenticated operator roles and enforce the approval boundary at the service/database level. Separate model and reviewer privileges. Use scoped ERP credentials, network allowlists, encrypted storage and a retention policy. Implement request deduplication across runs, stock reservation if needed, monitored retries and explicit transaction recovery. Validate policy ingestion and document-level access. Add end-to-end tests against the target model and ERP sandbox, and review data protection and applicable AI governance obligations. This sample does not claim compliance or production readiness.

The local MCP server inherits environment variables from the CLI except for the Anthropic key. Run it in a restricted environment if other credentials are present. The local provider is private only when the configured endpoint and models actually remain local.
