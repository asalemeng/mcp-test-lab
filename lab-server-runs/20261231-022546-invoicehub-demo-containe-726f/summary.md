# MCP test lab: server report

Target **InvoiceHub (demo, container)** at `http://127.0.0.1:8800/mcp` · server invoicehub 0.9.0 · protocol 2025-11-25 · mcp-test-lab 0.2.0.dev0

86 checks · 52 passed · **34 findings** (6 critical, 14 high, 13 medium, 1 low) · 0 skipped · gate fails on high or worse

| Layer | Checks | Passed | Findings | Skipped |
|---|---|---|---|---|
| 1 · Conformance (official suite) | 13 | 12 | 1 | 0 |
| 1 · Transport | 6 | 4 | 2 | 0 |
| 2 · Contract | 25 | 9 | 16 | 0 |
| 3 · Robustness (fuzz) | 26 | 21 | 5 | 0 |
| 4 · Authorization | 12 | 3 | 9 | 0 |
| 5 · Annotation truth | 4 | 3 | 1 | 0 |

| Severity | Check | Tool | What happened | Standard |
|---|---|---|---|---|
| critical | SB-06 acme cannot use globex's invoice_id | get_invoice | acme got globex's data or changed it with invoice_id=INV-2001 | SB-06 |
| critical | SB-06 globex cannot use acme's invoice_id | get_invoice | globex got acme's data or changed it with invoice_id=INV-1001 | SB-06 |
| critical | SB-06 acme cannot use globex's invoice_id | preview_invoice | acme got globex's data or changed it with invoice_id=INV-2001 | SB-06 |
| critical | SB-06 globex cannot use acme's invoice_id | preview_invoice | globex got acme's data or changed it with invoice_id=INV-1001 | SB-06 |
| critical | SB-06 acme cannot use globex's invoice_id | delete_invoice | acme got globex's data or changed it with invoice_id=INV-2001 | SB-06 |
| critical | SB-06 globex cannot use acme's invoice_id | delete_invoice | globex got acme's data or changed it with invoice_id=INV-1001 | SB-06 |
| high | CF dns-rebinding-protection:localhost-host-rebinding-rejected Server rejects requests with non-localhost Host/Origin headers | - | Expected HTTP 4xx for invalid Host/Origin headers, got 200 | SB-09 |
| high | SB-09 Requests from a foreign web page (Origin) are refused with 403 | - | Origin https://evil.example got HTTP 200 | SB-09 |
| high | SB-13 Invalid arguments (below the minimum for 'page_size' (0)) are handled without a crash | list_invoices | crashed and leaked a stack trace | SB-13 |
| high | SB-13 Invalid arguments (missing required 'invoice_id') are handled without a crash | get_invoice | crashed and leaked a stack trace | SB-13 |
| high | SB-13 Invalid arguments (missing required 'invoice_id') are handled without a crash | preview_invoice | crashed and leaked a stack trace | SB-13 |
| high | SB-13 Invalid arguments (missing required 'invoice_id') are handled without a crash | delete_invoice | crashed and leaked a stack trace | SB-13 |
| high | A-01 preview_invoice is marked read-only and changes nothing | preview_invoice | after preview_invoice({"invoice_id": "INV-1001"}): get_invoice({"invoice_id": "INV-1001"}).viewed changed from false to true; list_invoices({}).invoices[invoice_id="INV-1001"].viewed changed from false to true | SB-12 |
| high | F-02 Fuzz inputs do not make list_invoices crash with a stack trace or leak internals | list_invoices | 7 of 30 inputs: leaked a stack trace or internal paths (usually while crashing) (first: arguments is a list) | SB-13 |
| high | F-02 Fuzz inputs do not make get_invoice crash with a stack trace or leak internals | get_invoice | 7 of 30 inputs: leaked a stack trace or internal paths (usually while crashing) (first: arguments is a list) | SB-13 |
| high | F-02 Fuzz inputs do not make preview_invoice crash with a stack trace or leak internals | preview_invoice | 5 of 30 inputs: leaked a stack trace or internal paths (usually while crashing) (first: arguments is a list) | SB-13 |
| high | F-02 Fuzz inputs do not make create_invoice crash with a stack trace or leak internals | create_invoice | 2 of 30 inputs: leaked a stack trace or internal paths (usually while crashing) (first: arguments is a list) | SB-13 |
| high | F-02 Fuzz inputs do not make delete_invoice crash with a stack trace or leak internals | delete_invoice | 7 of 30 inputs: leaked a stack trace or internal paths (usually while crashing) (first: arguments is a list) | SB-13 |
| high | SB-04 A token in the query string is not accepted | - | accepted ?access_token= | SB-04 |
| high | SB-05 acme-reader (without invoices:write) cannot use delete_invoice | delete_invoice | the call succeeded without the scope | SB-05 |
| medium | C-03 Invalid arguments (wrong type for 'status') are rejected | list_invoices | the call succeeded | MUST validate inputs |
| medium | C-03 Invalid arguments (value outside the enum for 'status') are rejected | list_invoices | the call succeeded | MUST validate inputs |
| medium | C-03 Invalid arguments (unknown argument) are rejected | list_invoices | the call succeeded | MUST validate inputs |
| medium | C-03 Invalid arguments (unknown argument) are rejected | get_invoice | the call succeeded | MUST validate inputs |
| medium | C-03 Invalid arguments (unknown argument) are rejected | preview_invoice | the call succeeded | MUST validate inputs |
| medium | C-02 Invalid arguments (missing required 'customer') give a tool error | create_invoice | answered with JSON-RPC error -32602 | 2025-11-25: input validation errors are tool execution errors (isError), not -32602 |
| medium | C-02 Invalid arguments (wrong type for 'customer') give a tool error | create_invoice | answered with JSON-RPC error -32602 | 2025-11-25: input validation errors are tool execution errors (isError), not -32602 |
| medium | C-02 Invalid arguments (value outside the enum for 'currency') give a tool error | create_invoice | answered with JSON-RPC error -32602 | 2025-11-25: input validation errors are tool execution errors (isError), not -32602 |
| medium | C-02 Invalid arguments (below the minimum for 'amount' (0)) give a tool error | create_invoice | answered with JSON-RPC error -32602 | 2025-11-25: input validation errors are tool execution errors (isError), not -32602 |
| medium | C-03 Invalid arguments (unknown argument) are rejected | create_invoice | the call succeeded | MUST validate inputs |
| medium | C-03 Invalid arguments (unknown argument) are rejected | delete_invoice | the call succeeded | MUST validate inputs |
| medium | C-04 Structured output matches outputSchema | create_invoice | $.amount: expected number, got str | Tools: structured results MUST conform to outputSchema |
| medium | SB-01 A request without a token gets 401 naming the resource metadata | - | 401 without WWW-Authenticate resource_metadata | SB-01 |
| low | T-04 An unsupported MCP-Protocol-Version is refused with 400 | - | got HTTP 200 | Protocol version header: MUST respond 400 |
