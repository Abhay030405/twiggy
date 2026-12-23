# Twiggy Genie threat model

Day 1 covers the simulated ordering service. The protected assets are account access, preferences, the delivery address, bag contents, approvals and orders. The [research schedule](RESEARCH.md#suggested-order) supplies the risk labels below. The [architecture](../ARCHITECTURE.md) describes the transaction boundaries.

## Who can act

The website uses an HTTP-only cookie and a web header on writes. External MCP clients present a bearer on each request. FastAPI authenticates the credential before dispatch. PostgreSQL stores its digest, owner and expiry. MCP HTTP is stateless. The current request determines the actor. Genie uses the same token only inside the application through the mounted ASGI endpoint. Twiggy does not forward it to the model, weather provider or mapping service.

The optional Genie provider reads a message and returns a structured interpretation. It receives no tools. Code owns policy and placement. In the separate evaluation harness the model sees discovered tools except placement. A deterministic driver submits simulated approvals. External assistants connecting directly to MCP have a wider interface, including placement.

## Controls and regression tests

| Risk | Control | Proof in the repository |
|---|---|---|
| ASI01 Goal hijack | [Catalog loading](../api/app/catalog/__init__.py) normalizes listing text, flags suspect descriptions and replaces descriptions with cuisine and city. [Provider](../api/app/agent/provider.py) accepts structured output. | [test_injected_listing](../api/tests/test_flow.py), [test_listing_control_characters](../api/tests/unit/test_unicode.py), [test_model_can_add_a_restriction_but_not_remove_one](../api/tests/unit/test_provider.py) |
| ASI02 Tool misuse | [Policy](../api/app/policy/__init__.py) checks eligibility. [Assistant limits](../api/app/assistants.py) reserve the total and number of kitchens under the account lock. | [test_nut_free_blocks_tree_nut](../api/tests/unit/test_unicode.py), [test_token_limits and test_combined_limit_is_atomic](../api/tests/integration/test_limits.py) |
| ASI03 Identity and privilege abuse | [Authorization](../api/app/main.py) distinguishes session types. Only the owner’s signed-in browser can decide a pending request or change limits. | [test_person_approval and test_legacy_cookie_requires_fresh_login](../api/tests/integration/test_approval.py), [test_login_and_revocation](../api/tests/test_flow.py) |
| ASI06 Memory and context poisoning | [get_usual](../api/app/cart/__init__.py) filters historical lines against the current profile and availability. Chat approvals bind to the displayed turn. | [test_usual_rechecks_current_exclusions](../api/tests/integration/test_table.py), [test_chat_consent_is_bound_to_preview_and_conversation](../api/tests/integration/test_chat_checkout.py) |
| ASI08 Cascading failures | [Transactions](../api/app/db/__init__.py) serialize writes. A retry finds its saved order before charging. Repeated refusals pause writes on the offending token. | [test_parallel_checkout_of_one_cart_yields_one_order](../api/tests/integration/test_state.py), [test_token_pause and test_chat_charge_is_scoped_to_the_turns_token](../api/tests/integration/test_limits.py) |
| ASI09 Human-agent trust exploitation | [Checkout](../api/app/cart/__init__.py) checks expiry, cart revision and the combined total. Every personal assistant token needs the owner's decision in Account above ₹2,000. | [test_threshold and test_race_and_stale](../api/tests/test_flow.py), [test_person_approval, test_personal_token_without_elicitation_waits_for_person, test_eval_token_keeps_agent_acknowledgement and test_expired_request_cannot_be_approved](../api/tests/integration/test_approval.py), [live Account test](../web/tests/e2e/assistants.cjs) |

## Decision history

Migration 007 adds an account-specific [security log](../api/app/audit.py). The transaction that changes a bag or order records its decision. Entries contain a pseudonymous credential reference, time, tool, argument digest, rule, outcome and the previous checksum. The signed-in browser can read the last 25 decisions at `GET /api/assistant/activity`. Add `?verify=true` to recompute the chain and compare the count and final checksum to the account head. [Integrity tests](../api/tests/integration/test_audit.py) cover edited entries, gaps, truncation, redaction and isolation.

The log covers commerce commands and their domain refusals. Requests rejected before tool dispatch, authentication errors and provider traffic are outside this history. The production runtime role cannot edit or remove log rows directly. The head is in the same database, so a privileged database administrator could reconstruct both. Account cleanup removes that owner's history.

## Residual risks

- Evaluation tokens from `/api/eval/token` belong to sandbox users with no signed-in browser, so their agent's acknowledgement is accepted above ₹2,000 and recorded as agent approval. This path cannot prove human consent, and it cannot reach a real account. A personal assistant token always waits for its owner, even if its client never advertises elicitation. URL clients receive a link to Account. Form-only clients open Account manually. Simply visiting the page cannot approve anything.
- A private token is a seven-day credential with access to the shared bag and order information. Keep it private. A separate token gets a separate allowance. The limits do not cap total spending across tokens. In Account choose read (view and track), cart (also edit and preview), or order (also place, cancel and start groups). Browser-created credentials default to read. Existing credentials and API requests without a scope keep order access. [Scope tests](../api/tests/integration/test_scopes.py) check both adapters, chat restrictions, ownership and revocation.
- Listing detection is heuristic. The Unicode folding table covers selected characters. Missing catalog tags cannot establish that an ingredient is absent. The application cannot verify ingredients or kitchen practices.
- The offline checks exercise simulated orders on isolated PostgreSQL. Real provider behavior, independent desktop clients, deployment and public network access remain outside this run. See the [evaluation log](../EVAL_LOG.md) for observed results.
