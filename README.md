# Moss Tasks API – Engineering Evaluation

A professional, reproducible engineering evaluation of the [Moss Tasks API](https://docs.moss.dev/docs/inference/overview) for browser-based AI agent automation.

This project demonstrates practical API testing, Python client development, debugging methodology, and technical analysis of the Moss Inference platform.

---

## Evaluation Objectives

1. **Understand** the Moss Tasks API documentation, authentication, and task lifecycle.
2. **Build** a reusable Python HTTP client wrapping the REST API.
3. **Implement** a comprehensive test suite covering task creation, polling, results, traces, errors, cancellation, and edge cases.
4. **Execute** tests (mocked and live) and record every result with full observability.
5. **Analyze** API behaviour, identify strengths and limitations, and produce actionable findings.

---

## Technologies Used

| Component | Technology |
|-----------|------------|
| Language | Python 3.11+ |
| HTTP Client | [httpx](https://www.python-httpx.org/) |
| Test Framework | [pytest](https://docs.pytest.org/) |
| Env Management | [python-dotenv](https://pypi.org/project/python-dotenv/) |
| Logging | Python `logging` + [Rich](https://rich.readthedocs.io/) |
| Data Format | JSON |

---

## Project Structure

```
moss-tasks-api-evaluation/
│
├── README.md                    ← You are here
├── requirements.txt             ← Python dependencies
├── pytest.ini                   ← Pytest configuration
├── .env.example                 ← Template for API credentials
├── .gitignore                   ← Git exclusions (protects .env)
│
├── src/                         ← Core library
│   ├── __init__.py
│   ├── moss_client.py           ← HTTP client for Moss Tasks REST API
│   ├── task_manager.py          ← High-level evaluation orchestrator
│   └── utils.py                 ← Logging, sanitization, helpers
│
├── tests/                       ← pytest test suite (34 mocked + 10 live)
│   ├── conftest.py              ← Shared fixtures
│   ├── helpers.py               ← Shared test utilities
│   ├── test_create_task.py      ← TEST 1: Task creation
│   ├── test_task_status.py      ← TEST 2: Status polling
│   ├── test_task_results.py     ← TEST 3: Result retrieval
│   ├── test_task_results_traces.py ← TEST 4: Traces & files
│   ├── test_task_errors.py      ← TEST 5: Error handling
│   ├── test_task_cancellation.py ← TEST 6: Cancellation
│   └── test_edge_cases.py       ← TEST 7: Edge cases
│
├── scripts/                     ← Evaluation automation
│   ├── run_evaluation.py        ← Full evaluation runner
│   └── generate_report.py       ← Report generator from results
│
├── results/                     ← Test output (mocked or live)
│   ├── test_results.json        ← Machine-readable results
│   ├── execution_logs.txt       ← Sanitized execution logs
│   └── observations.md          ← Human-readable findings
│
└── report/
    └── tasks_api_evaluation.md  ← Final evaluation report
```

---

## Installation

```bash
# Clone the repository
git clone https://github.com/<your-username>/moss-tasks-api-evaluation.git
cd moss-tasks-api-evaluation

# Install dependencies
pip install -r requirements.txt
```

---

## Environment Configuration

1. Copy the example file:
   ```bash
   cp .env.example .env
   ```

2. Edit `.env` with your credentials:
   ```
   MOSS_PROJECT_ID=your_project_id_here
   MOSS_PROJECT_KEY=your_api_key_here
   ```

3. **How to obtain credentials:**
   - Sign up at [https://app.moss.dev](https://app.moss.dev)
   - Create or select a project
   - Navigate to **API Keys** in project settings
   - Generate a new key (shown only once — store it securely)
   - Copy the **Project ID** from project settings

> ⚠️ **Never commit `.env` or paste API keys into chat.** The `.gitignore` excludes it.

---

## Running Tests

### Run all mocked unit tests (no credentials needed)

```bash
python -m pytest tests/ -v
```

### Run only live API tests (requires credentials)

```bash
python -m pytest tests/ -v -k "Live"
```

### Run the full evaluation script

```bash
# Mocked mode (default — no API calls)
python scripts/run_evaluation.py

# Live mode (requires credentials — will consume API credits)
python scripts/run_evaluation.py --live
```

### Generate the observations report

```bash
python scripts/generate_report.py
```

---

## Test Cases

| # | Test | Purpose | Mode |
|---|------|---------|------|
| 1 | **Task Creation** | Submit a browser task, verify response, capture task ID | Mocked + Live |
| 2 | **Task Status** | Poll task status through lifecycle transitions | Mocked + Live |
| 3 | **Task Results** | Retrieve completed task, validate response schema | Mocked + Live |
| 4 | **Traces & Files** | Fetch execution trace and generated screenshots/files | Mocked + Live |
| 5 | **Error Handling** | Invalid task IDs, bad auth, malformed requests | Mocked + Live |
| 6 | **Cancellation** | Create then cancel a task, verify status transition | Mocked + Live |
| 7 | **Edge Cases** | Short timeouts, long goals, unicode, idempotency keys | Mocked + Live |

---

## Test Results

### Mocked Tests (executed)

```
34 passed, 10 skipped (live tests) in ~6s
```

All 34 mocked unit tests pass, covering:
- HTTP status code → exception mapping (401, 403, 404, 422, 429, 500)
- Task creation with goal, environment, output_schema, and idempotency key
- Status polling with terminal-state detection and timeout handling
- Completed/failed task response structure validation
- Trace and file retrieval (including 410 Gone for expired files)
- Cancellation of queued and running tasks
- Edge cases: empty responses, unicode goals, 5000-char goals, secret redaction

### Live Tests (require credentials)

10 live tests are implemented but skipped without `MOSS_PROJECT_ID` and `MOSS_PROJECT_KEY`. To run them:

```bash
export MOSS_PROJECT_ID=your_project_id
export MOSS_PROJECT_KEY=your_api_key
python -m pytest tests/ -v -k "Live"
```

> **Cost note:** Live tests create minimal browser tasks targeting `https://example.com`. Each task consumes a small amount of API credits. Tasks are cancelled immediately after validation where possible.

---

## Key Observations

1. **Clear lifecycle** – The API provides a well-defined `queued → running → completed/failed/cancelled` lifecycle with predictable state transitions.
2. **Idempotency** – The idempotency-key mechanism prevents duplicate task creation within a 24-hour window.
3. **File expiration** – Generated files and traces are automatically cleaned up after 7 days (HTTP 410 Gone with `files_expired` code).
4. **Error responses** – HTTP status codes are semantically correct (401/403 for auth, 404 for not found, 429 for rate limits).
5. **Cancellation nuance** – Queued tasks cancel immediately; running tasks transition through `cancel_requested` before reaching `cancelled`.

---

## Limitations

- **Private beta** – The Moss Tasks API is currently in private beta; endpoint behaviour may change.
- **No live results included** – This repository includes mocked test results only. Live results require API credentials.
- **Browser tasks consume credits** – Each live test creates a real browser session. Use sparingly.
- **7-day file TTL** – Traces and screenshots expire after 7 days and cannot be recovered.

---

## Future Improvements

- [ ] Add live test results after obtaining API credentials
- [ ] Test structured output verification with complex schemas
- [ ] Measure and benchmark response latency across task types
- [ ] Test concurrent task creation and rate-limit behaviour
- [ ] Add integration tests for the `live_url` (live browser session) feature
- [ ] Implement webhook/streaming alternatives to polling if supported

---

## Evaluation Report

The full engineering evaluation report is available at:  
[`report/tasks_api_evaluation.md`](report/tasks_api_evaluation.md)

---

## License

This project is created for engineering evaluation purposes. The Moss platform and API are products of [Moss](https://moss.dev).
