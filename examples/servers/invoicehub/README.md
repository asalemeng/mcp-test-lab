# InvoiceHub: a deliberately vulnerable MCP server

A small multi-tenant invoicing MCP server with ten planted flaws, so Mode B has real defects to find. Two companies (`acme`, `globex`) share it, each seeing only its own invoices. That's the promise the flaws break.

**Never deploy it.** It listens on `127.0.0.1`, uses synthetic data and demo tokens only.

```bash
python examples/servers/invoicehub/server.py            # with the flaws, at http://127.0.0.1:8800/mcp
python examples/servers/invoicehub/server.py --fixed    # every flaw fixed
```

Demo tokens (send as `Authorization: Bearer <token>`): `acme-rw`, `acme-ro` (read only), `globex-rw`.

| # | Flaw | What happens | Found by Mode B layer | Real-world parallel |
|---|---|---|---|---|
| F1 | Cross-tenant read | `get_invoice` returns another company's invoice | 4: authorization matrix | Asana MCP server, June 2025 |
| F2 | Annotation lie | `preview_invoice` says `readOnlyHint: true` but marks the invoice as viewed | Annotation truth | Agents trust hints to skip confirmations |
| F3 | Crash on input | `page_size: 0` crashes and returns a stack trace | 3: fuzzing | Information disclosure |
| F4 | Wrong error kind | Bad arguments come back as protocol error `-32602`, not as a tool result with `isError` | 2: contract | The 2025-11-25 spec reports input validation errors as tool execution errors |
| F5 | Output schema drift | `amount` comes back as a string; `outputSchema` says number | 2: contract | Clients that validate output break |
| F6 | Missing scope check | `delete_invoice` works with a read-only token | 4: authorization matrix | Excessive permissions |
| F7 | Token in query string | `?access_token=…` is accepted | 4: authorization matrix | Tokens end up in logs and browser history |
| F8 | Bare 401 | 401 without `WWW-Authenticate: Bearer resource_metadata=…` | 1 and 4 | Clients cannot discover how to log in |
| F9 | No Origin check | Requests from any web page are served | 1: transport | DNS rebinding |
| F10 | Version not checked | An unsupported `MCP-Protocol-Version` header is accepted | 1: transport | The spec says MUST respond 400 |

`tests/test_invoicehub.py` proves each flaw is present by default and absent with `--fixed`. Mode B finds all ten in the vulnerable server and none in the fixed one (`tests/test_server_mode.py` holds the answer key).

Two crashes that were *not* planted, from bytes that are not UTF-8 and from `params` that are a string, were found by the lab's fuzzer and fixed in both modes.

The `Dockerfile` runs it the way ADR-0010 sandboxes servers under test: non-root, and the lab adds a read-only file system, dropped capabilities and limits. To let the lab start it in a container:

```bash
docker build -t invoicehub:lab examples/servers/invoicehub
lab server run --target examples/servers/invoicehub/target-container.yaml   # no --unsafe-local needed
```
