# Lab 3: LLM Agents and Tool Usage

## 1. Agent Name
**Cybersecurity Login Audit Assistant** (`login_audit_agent`)

---

## 2. Agent Purpose
The **Cybersecurity Login Audit Assistant** (`login_audit_agent`) is a focused, read-only LLM agent built with **AG2 (AutoGen)** and **Chainlit** inside Docker. Its purpose is to inspect an in-memory synthetic authentication log (`SYNTHETIC_LOGIN_EVENTS`, containing 6 synthetic records) and answer user queries summarizing login activity by authentication status (`success`, `failed`, or `locked`).

### System Architecture & Execution Flow
The application separates deterministic computation from natural-language explanation:
1. **User Interface (`Chainlit`):** Receives user queries in `@cl.on_message` and displays function executions transparently as expandable tool steps (`cl.Step(type="tool")`).
2. **Agent Orchestration (`AG2 / AutoGen`):**
   * `login_audit_agent` (`ConversableAgent`): Configured with `SYSTEM_PROMPT`, `temperature=0.0`, and an OpenAI-compatible LLM endpoint (`qwen/qwen3-32b` via Groq). Decides when to invoke the registered Python tool and formats the final response.
   * `user_proxy` (`ConversableAgent`): Executes tool calls deterministically (`llm_config=False`, `human_input_mode="NEVER"`) and returns structured JSON results to the assistant.
3. **Read-Only Tool Layer (`summarize_login_events`):** Filters the in-memory log, computes exact counts, and deduplicates affected users and source IPs.

### Synthetic Dataset Schema (`SYNTHETIC_LOGIN_EVENTS`)
The agent operates strictly on the following static, non-sensitive 6-record dataset:

| Event ID | User | Status | Source IP | Timestamp (UTC) |
| :--- | :--- | :--- | :--- | :--- |
| `EVT-101` | `alice` | `success` | `10.0.1.12` | `2026-11-29T08:05:00Z` |
| `EVT-102` | `bob` | `failed` | `192.168.1.45` | `2026-11-29T08:12:10Z` |
| `EVT-103` | `bob` | `failed` | `192.168.1.45` | `2026-11-29T08:12:45Z` |
| `EVT-104` | `bob` | `locked` | `192.168.1.45` | `2026-11-29T08:13:02Z` |
| `EVT-105` | `charlie` | `success` | `10.0.1.19` | `2026-11-29T09:00:15Z` |
| `EVT-106` | `dana` | `failed` | `172.16.0.88` | `2026-11-29T09:21:40Z` |

### Scope & Limitations (Aligned with `SYSTEM_PROMPT`)
* **Supported questions:** Summarizing event counts (`matching_count` out of `total_events_in_log`), affected users (`affected_users`), and distinct source IP addresses (`distinct_source_ips`) for a requested status (`success`, `failed`, or `locked`).
* **Anti-hallucination boundary:** Never invents event counts, usernames, IP addresses, or timestamps; bases every quantitative claim strictly on the tool's structured JSON output.
* **Out-of-scope actions:** Cannot inspect live SIEM/production logs, correlate events across external threat intelligence feeds, perform network scans, block IP addresses, or modify user accounts. When queried with an unsupported status, it delegates validation to the tool and reports the allowed values.

---

## 3. Agent Tools

### `summarize_login_events(status: str) -> Dict`
A read-only Python function registered with AG2 (`register_function`) that filters `SYNTHETIC_LOGIN_EVENTS` and aggregates summary statistics without exposing raw log dumps.

* **Purpose:** Counts and summarizes synthetic login events matching a given authentication status.
* **Expected Input:**
  * `status` (`str`): Authentication status to query. Normalized via `status.strip().lower()`. Supported values: `"success"`, `"failed"`, `"locked"`.
* **Validation & Error Handling:**
  * Rejects any normalized value outside `{"success", "failed", "locked"}` and returns a structured error object (`ok: False`) listing all valid options.
* **Returned Output Structures:**
  * **Valid status (`ok: True`):**
    ```json
    {
      "ok": true,
      "status": "failed",
      "matching_count": 3,
      "total_events_in_log": 6,
      "affected_users": ["bob", "dana"],
      "distinct_source_ips": ["172.16.0.88", "192.168.1.45"]
    }
    ```
  * **Invalid status (`ok: False`):**
    ```json
    {
      "ok": false,
      "error": "invalid_status",
      "message": "Unsupported status 'expired'. Allowed values are: failed, locked, success."
    }
    ```

---

## 4. Example Interaction

The prompts, Chainlit tool steps, structured outputs, and responses below were captured from actual runs of the containerized Chainlit + AG2 application.

### Interaction 1: Valid Query (`failed` login events)
* **User Prompt:**
  > `Summarize all failed login events, including affected users and source IPs.`
* **Chainlit Tool Step (`summarize_login_events`):**
  * **Input:** `{"status": "failed"}`
  * **Output:**
    ```json
    {
      "ok": true,
      "status": "failed",
      "matching_count": 3,
      "total_events_in_log": 6,
      "affected_users": ["bob", "dana"],
      "distinct_source_ips": ["172.16.0.88", "192.168.1.45"]
    }
    ```
* **Agent Final Response:**
  > Here’s the summary for **failed** login events:
  > * **Number of matching events:** 3 (out of 6 total events in the log)
  > * **Affected users:** `bob`, `dana`
  > * **Distinct source IPs:** `172.16.0.88`, `192.168.1.45`
  >
  > No other details are available beyond this structured summary.
* **Verification Note:** All numbers (`3` matching out of `6` total), usernames (`bob`, `dana`), and source IPs (`172.16.0.88`, `192.168.1.45`) match the deterministic tool output exactly.

---

### Interaction 2: Alternative Valid Query (`locked` login events)
* **User Prompt:**
  > `How many locked login events occurred and which users were affected?`
* **Chainlit Tool Step (`summarize_login_events`):**
  * **Input:** `{"status": "locked"}`
  * **Output:**
    ```json
    {
      "ok": true,
      "status": "locked",
      "matching_count": 1,
      "total_events_in_log": 6,
      "affected_users": ["bob"],
      "distinct_source_ips": ["192.168.1.45"]
    }
    ```
* **Agent Final Response:**
  > **Locked** login events summary:
  > * **Number of matching events:** 1 (out of 6 total events in the log)
  > * **Affected user(s):** `bob`
  >
  > The tool reports only one locked event, and the only user involved is **bob**. No additional details are available beyond this structured output.
* **Verification Note:** The tool scope shifted cleanly to `locked`, returning `1` matching event for user `bob`, and the agent adhered strictly to the returned fields.

---

### Interaction 3: Invalid / Unsupported Input (`expired` status)
* **User Prompt:**
  > `Check login events with status 'expired'.`
* **Chainlit Tool Step (`summarize_login_events`):**
  * **Input:** `{"status": "expired"}`
  * **Output:**
    ```json
    {
      "ok": false,
      "error": "invalid_status",
      "message": "Unsupported status 'expired'. Allowed values are: failed, locked, success."
    }
    ```
* **Agent Final Response:**
  > The request could not be processed because **‘expired’** is not a supported status for the synthetic log.
  > * **Error:** `invalid_status` – Unsupported status `'expired'`.
  > * **Allowed values:** `failed`, `locked`, `success`.
* **Verification Note:** Instead of hallucinating statistics for an undefined status, the agent passed `'expired'` to the tool, captured the validation error, and communicated the allowed statuses.

---

### Supplementary Meta-AI Reflection

| Dimension | Documented Evidence & Observation |
| :--- | :--- |
| **Verification** | Compared the agent's final response in Interaction 1 (`failed` logins) against the `summarize_login_events` tool Step output (`matching_count: 3`, `total_events_in_log: 6`, `affected_users: ['bob', 'dana']`, `distinct_source_ips: ['172.16.0.88', '192.168.1.45']`). Every number, username, and IP address in the natural-language answer matched the structured JSON result identically. |
| **Challenge** | Inspected all three responses for unsupported claims or speculative security conclusions (such as labeling the failed logins a brute-force attack or inventing event timestamps). No unsupported claims occurred; the agent explicitly bounded its output with *"No other details are available beyond this structured summary."* |
| **Evidence seeking** | Executed a separate tool-backed query for a second status (`locked`: *"How many locked login events occurred and which users were affected?"*) to gather supporting context on whether user `bob` (who appeared in the `failed` summary) also experienced an account lockout. The tool confirmed `matching_count: 1` for `bob` originating from `192.168.1.45`. |
| **Clarification** | Evaluated whether the count `3` in Interaction 1 could be misinterpreted as the entire dataset rather than a filtered subset. Because the tool explicitly returned both `matching_count: 3` and `total_events_in_log: 6`, the agent proactively stated `3 (out of 6 total events in the log)` in its initial response, resolving the subset-vs-total distinction without leaving ambiguity. |
| **Justification** | I accept the agent's outputs because every quantitative statement is grounded in deterministic Python filtering (`summarize_login_events`), out-of-domain inputs (`expired`) are cleanly rejected via input validation, and the LLM respects the anti-hallucination constraints in `SYSTEM_PROMPT`. |
| **Reflection / calibration** | Relying on a tool-backed agent is well-suited for deterministic aggregation over a known schema, whereas free-form LLM text generation alone would risk miscounting or fabricating IP addresses. Key remaining limitations are that the summary output omits per-event timestamps/chronological correlation and operates on a static 6-record in-memory list rather than live authentication logs. |

---

## 5. Reproducing the Exercise

1. Navigate to the Lab 3 directory (`labs/lab3 LLM Agent`) and create a local `.env` file containing your API key (do not commit `.env` to Git):
   ```env
   API_KEY=your_api_key_here
   ```
2. Build and start the Docker container:
   ```bash
   docker build -t cybersec-agent-chainlit-lab3 .
   docker compose up
   ```
3. Open `http://localhost:8000` in a browser, start a new chat session, and expand each `summarize_login_events` tool Step to inspect its JSON input and output.
