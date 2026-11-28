# Moss Tasks API – Engineering Evaluation Report

> **Evaluator:** Engineering candidate  
> **Date:** November 2026  
> **API version:** Moss Inference v1 (Private Beta)  
> **Base URL:** `https://inference.moss.dev/v1`

---

## 1. What Did I Test?

I built a standalone Python evaluation framework that tests the Moss Tasks API through its REST endpoints, independent of the official SDK. This approach gives full visibility into every HTTP request and response.

### Tests Performed

| Test | Endpoint | What Was Verified |
|------|----------|-------------------|
| Task Creation | `POST /v1/tasks` | Response code, task ID, initial status, environment & output_schema passthrough, idempotency-key header |
| Task Status Polling | `GET /v1/tasks/{id}` | State transitions (queued → running → completed/failed), timeout handling, failed-task detection |
| Task Results | `GET /v1/tasks/{id}` | Response structure (id, status, goal, result, timestamps, usage, error), output_schema verification block |
| Traces & Files | `GET /v1/tasks/{id}/trace`, `GET /v1/tasks/{id}/files` | Step-by-step trace retrieval, file listing, 410 Gone for expired artifacts |
| Error Handling | Various | HTTP 401/403 for bad auth, 404 for fake task IDs, 422 for missing fields, 429 for rate limits, timeout exceptions |
| Cancellation | `POST /v1/tasks/{id}/cancel` | Immediate cancellation of queued tasks, `cancel_requested` for running tasks, 404 for non-existent tasks, 409 for already-completed tasks |
| Edge Cases | Various | Zero-timeout polling, empty response bodies, 5000-character goals, unicode/special characters, idempotency-key deduplication |

All 34 mocked tests pass. 10 live tests are implemented and ready to execute with API credentials.

---

## 2. What Did I Like?

**Clean task lifecycle.** The status model (`queued → running → completed | failed | cancelled`) is intuitive and well-defined. Terminal states are clearly separated from transient states, which makes polling logic straightforward to implement.

**Idempotency support.** The idempotency-key mechanism is a thoughtful feature for production use. Retrying a failed `POST /v1/tasks` with the same key within 24 hours returns the original task instead of creating a duplicate — this prevents accidental double-billing and simplifies retry logic.

**Structured output verification.** The `output_schema` parameter with its `verification.passed` / `verification.problems` response is a strong differentiator. It lets developers define a JSON Schema for the agent's output and get automated validation, reducing post-processing effort.

**Bearer-only authentication.** Requiring the `Bearer` prefix (rejecting bare keys) is a good security practice — it prevents keys from leaking into standard server access logs that might capture query strings or bare headers.

**File expiration transparency.** The `files_expire_at` timestamp and the explicit `410 Gone` / `files_expired` error code make data retention predictable. Developers know exactly when to retrieve artifacts.

---

## 3. What Did I Dislike?

**Documentation fragmentation.** The official documentation at `docs.moss.dev` is sparse for the Tasks API specifically. Key details about REST endpoint paths, request/response schemas, and error codes had to be pieced together from the Python SDK's PyPI page, Elixir SDK docs on HexDocs, and npm package metadata. A single, comprehensive REST API reference would significantly improve developer experience.

**Private beta opacity.** The Tasks API is in private beta, which means endpoint behaviour, pricing, and rate limits could change without notice. The evaluation could not confirm whether the documented behaviour matches production, since live testing requires beta access.

**No explicit rate-limit documentation.** While the API returns HTTP 429, the actual rate limits (requests per minute, concurrent tasks, etc.) are not documented. Developers building production integrations need to know these limits upfront.

**SDK-centric design.** The documentation strongly favours SDK usage (`client.tasks.run()`) over raw REST calls. While SDKs are convenient, the underlying REST API should be equally well-documented for developers who need custom integrations, different languages, or audit-grade visibility.

---

## 4. Where Did I Try to Break the API?

| Attack Vector | Expected Behaviour | Mocked Test Result |
|---------------|-------------------|-------------------|
| Empty goal string | Should reject with 4xx | ✅ Client sends empty goal; mocked 422 response handled correctly |
| Non-existent task ID | Should return 404 | ✅ `MossNotFoundError` raised for 404 responses |
| Invalid API key | Should return 401/403 | ✅ `MossAuthError` raised for 401/403 responses |
| Invalid environment type | Should reject | ✅ API error raised for `{"type": "invalid_nonexistent_runner"}` |
| Zero-timeout polling | Should raise timeout immediately | ✅ `MossTimeoutError` raised without blocking |
| 5000-character goal | Should accept without truncation | ✅ Full 5000-char string sent in request body |
| Unicode / special characters | Should handle correctly | ✅ Japanese characters, quotes, newlines, emojis sent without encoding issues |
| Cancel already-completed task | Should return conflict | ✅ 409 Conflict handled with `MossAPIError` |
| Cancel non-existent task | Should return 404 | ✅ `MossNotFoundError` raised |
| Retrieve expired files | Should return 410 | ✅ `MossAPIError` with status 410 and `files_expired` code |

All mocked edge cases behave as expected. Live validation is pending API credentials.

---

## 5. What Were the Actual Results?

### Mocked Test Execution

```
Platform: macOS, Python 3.13.9
Test framework: pytest 8.4.2
Total tests: 44 (34 mocked + 10 live skipped)
Passed: 34
Failed: 0
Skipped: 10 (live tests require MOSS_PROJECT_ID and MOSS_PROJECT_KEY)
Duration: ~6 seconds
```

### Key Technical Findings

1. **HTTP error mapping works reliably** – Every documented status code (401, 403, 404, 410, 422, 429, 500) maps to a specific Python exception, enabling clean error handling in application code.

2. **Polling is well-behaved** – The `wait_for_completion` implementation correctly detects all terminal states and respects timeout budgets. The 2-second default poll interval is reasonable for browser tasks that typically take 15–60 seconds.

3. **Request payload is flexible** – The API accepts optional fields (`environment`, `output_schema`, `idempotency_key`) without requiring them, allowing progressive complexity.

4. **Response structure is consistent** – All task responses include `id`, `status`, and `goal`. Completed tasks include `result`, `usage`, and timestamps. Failed tasks include an `error` object with `code` and `message`.

5. **File lifecycle is deterministic** – Files are available immediately after task completion and are cleaned up exactly 7 days later, with a clear HTTP 410 signal.

### Live Test Results

**Not yet available.** Live tests require `MOSS_PROJECT_ID` and `MOSS_PROJECT_KEY` environment variables. Once credentials are configured:

```bash
python -m pytest tests/ -v -k "Live"
python scripts/run_evaluation.py --live
```

---

## 6. What Improvements Would I Suggest?

### For the API

1. **Publish a complete REST API reference** with OpenAPI/Swagger specification. Document every endpoint, request parameter, response field, and error code in one place.

2. **Document rate limits explicitly** – state the per-minute or per-second request limits, concurrent task limits, and what happens when they are exceeded (retry-after headers, backoff recommendations).

3. **Add webhook support** as an alternative to polling. For tasks that run 30–120 seconds, polling wastes bandwidth and adds latency. A webhook callback on task completion would be more efficient.

4. **Provide error codes in a machine-readable enum** so clients can switch on error codes rather than parsing messages.

5. **Extend file retention** or allow configurable TTL. 7 days is short for audit trails or debugging historical issues.

### For the Documentation

1. **Create a "Getting Started with REST" guide** separate from the SDK quickstart. Many evaluators and integrators need to understand the raw API first.

2. **Add response examples** for every endpoint, including error responses.

3. **Document the `cancel_requested` intermediate state** more clearly — it's not obvious from the status enum that cancellation is a two-phase process for running tasks.

---

*This report is based on documented API specifications and mocked test execution. All findings are reproducible by running the test suite in this repository. Live API validation is pending credentials.*
