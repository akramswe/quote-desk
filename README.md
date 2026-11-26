# Quote Desk

A small quotation desk for an industrial supplier. It takes a plain-text request for quotation (RFQ), looks up the customer and catalog item, retrieves the relevant sales policies and prepares a draft for review. Prices and quantities are checked in Python, not calculated by the model.

The repository uses a fictional catalog and customers. No ERP, email account or live customer data is connected.

## Getting started

Python 3.11 or later. Run these commands from the repository root:

```sh
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev,mcp]'
quote-desk init
quote-desk run examples/inquiry.txt
quote-desk quotes
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell.

The default demo provider is deterministic; it needs no API key, model or internet access after installation. The sample inquiry asks for 20 units of BR-100 for customer C100. A successful run creates a pending draft with a subtotal of 25,000 cents (EUR 250.00), excluding VAT and shipping.

Review the draft before approving it:

```sh
quote-desk approve <quote_id> --reviewer sales-demo
# Or reject it:
quote-desk reject <quote_id> --reviewer sales-demo
quote-desk metrics
```

Approval updates the local review record only. It does not send an offer, allocate stock or create an ERP order. The reviewer field is a label, not authentication. Use synthetic data only.

## Running with Claude

Set an Anthropic API key and a Claude model ID available to your account. Set these in the shell; `.env.example` is a reference, not an automatically loaded file.

```sh
export ANTHROPIC_API_KEY='your-key'
export CLAUDE_MODEL='your-claude-model-id'
quote-desk run examples/inquiry.txt --provider claude
```

The hosted provider sends the RFQ and tool responses to Anthropic. It uses the MCP subprocess by default. Do not use confidential data in this configuration. An optional `--transport local` runs the same tools in-process for debugging.

## Running locally with Ollama

Install Ollama and start its service. The following example uses a tool-capable chat model and a separate embedding model:

```sh
ollama pull qwen3:8b
ollama pull embeddinggemma
export OLLAMA_MODEL=qwen3:8b
export OLLAMA_EMBED_MODEL=embeddinggemma
quote-desk --db runtime/local.db --embedding ollama init
quote-desk --db runtime/local.db --embedding ollama run examples/inquiry.txt --provider ollama
```

The default endpoint is `http://127.0.0.1:11434`; change it with `OLLAMA_URL` if necessary. With a local endpoint and downloaded models, inference and retrieval can run offline. Do not set the endpoint to a remote host if data must stay on the machine. The default hash index is a lexical baseline; the Ollama option produces semantic vectors. Rebuild the index when changing embedding models. Use separate databases for experiments to avoid overwriting the index.

## Claude Desktop

The MCP server exposes five tools over stdio:

| Tool | Purpose |
| --- | --- |
| `get_customer` | Look up a customer ID |
| `get_product` | Read catalog price, stock and lead time |
| `search_policies` | Retrieve policy passages with source IDs |
| `create_draft` | Save a pending quotation |
| `get_draft` | Read the current request's draft |

Initialize the database first. Copy `docs/claude_desktop_config.example.json` into the MCP configuration in Claude Desktop, replacing the Python executable and database paths with absolute paths. Merge the entry if you already have MCP servers configured. Restart Claude Desktop and check the tool list.

Example prompt: `Look up customer C100 and product BR-100, check quotation and delivery policies, then prepare a pending draft for 20 units. Do not send or approve anything.`

The Desktop server uses one request ID per server process. Restart the MCP server for another RFQ. The custom Python harness has additional input checks that do not run inside Claude Desktop; the server still validates catalog data and creates pending drafts only.

## Design

```mermaid
flowchart TD
    A[RFQ text] --> B[Python agent loop]
    B <--> C[Claude or Ollama]
    B <--> D[MCP client]
    D <--> E[MCP server]
    E --> F[(Customer and product records)]
    E --> G[Policy retrieval]
    G --> H[(SQLite vector index)]
    E --> I[(Pending quotation)]
    I --> J[Local sales review]
    B --> K[(Run metrics and audit events)]
```

The agent retains the message and tool history for each run, with a limit of eight model rounds and sixteen tool calls. SQLite holds drafts, audit events and run metrics between sessions. `get_draft` lets the model retrieve the current pending draft rather than relying on its own recollection. No unrelated conversation history is added to a new RFQ.

The policy index splits Markdown files into overlapping word chunks and ranks them using cosine similarity. SQLite stores the vectors and source IDs. This is an exact scan suitable for the small sample corpus, not a scalable vector database. For the model-free demo, hashed token counts replace neural embeddings.

## Tests and evaluation

```sh
pytest -q
quote-desk --db runtime/eval.db init
quote-desk --db runtime/eval.db eval
```

The evaluation checks expected draft fields, manual-review outcomes, retrieval hit@2, latency and token counts. It returns a nonzero exit code if a case fails. To evaluate a real provider, use `eval --provider claude` or `eval --provider ollama` with the matching configuration. Use a separate database since the cases create drafts.

The demo evaluation passed eight sample cases. This measures fixture behavior, not language-model accuracy. Provider tests mock the HTTP response; the MCP integration test runs only when the SDK is installed. Real-model results and manual processing times have not been measured. `docs/evaluation.md` describes the proposed measurement procedure.

## Docker

```sh
docker build -t quote-desk .
docker volume create quote-data
docker run --rm -v quote-data:/app/runtime quote-desk init
docker run --rm -v quote-data:/app/runtime quote-desk run examples/inquiry.txt
```

The default container demo does not require Ollama. A container's loopback address is not the host's Ollama service; configure a reachable private endpoint for local inference from Docker.

## Repository layout

```text
quote_desk/       agent, providers, MCP tools, persistence and retrieval
data/            fictional catalog, customers and policies
examples/        sample RFQs and evaluation cases
tests/           workflow, provider and MCP tests
docs/            desktop configuration, runbook and evaluation notes
```

See [the runbook](docs/runbook.md) for limits, data handling and operational notes.
