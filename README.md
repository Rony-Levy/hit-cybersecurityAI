# Lab 3: LLM Agents and Tool Usage

## 1. Agent Name
**Cybersecurity Login Audit Assistant** (`login_audit_agent`)

---

## 2. Agent Purpose
The **Cybersecurity Login Audit Assistant** (`login_audit_agent`) is a focused, read-only LLM agent built with **AG2 (AutoGen)** and **Chainlit** inside Docker. Its purpose is to inspect an in-memory synthetic authentication log (`SYNTHETIC_LOGIN_EVENTS`, containing 6 synthetic records) and answer user queries summarizing login activity by status (`success`, `failed`, or `locked`).

### Scope & Limitations (Aligned with `SYSTEM_PROMPT`)
* **Supported questions:** Summarizing event counts, affected users, and distinct source IP addresses for a requested authentication status (`success`, `failed`, or `locked`).
* **Data boundary:** Operates strictly on a static, synthetic in-memory list of 6 authentication events.
* **What it cannot conclude or perform:** It cannot inspect live SIEM/production logs, correlate events across external threat feeds, scan networks, block IP addresses, or modify user accounts. When asked about unsupported statuses, it delegates validation to the tool and reports the allowed values rather than guessing.

---

## 3. Agent Tools

### `summarize_login_events(status: str) -> Dict`
* **Purpose:** Counts and summarizes synthetic login events matching a given authentication status.
* **Expected Input:**
  * `status` (`str`): Authentication status to query. Normalized via `.strip().lower()`. Must be one of `"success"`, `"failed"`, or `"locked"`.
* **Returned Output:**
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

### Interaction 1: Valid Query (`failed` login events)
* **User Prompt:**
  > `Summarize all failed login events, including affected users and source IPs.`
* **Tool Step (`summarize_login_events`):**
  * **Input:** `{"status": "failed"}`
  * **Output:** `{'ok': True, 'status': 'failed', 'matching_count': 3, 'total_events_in_log': 6, 'affected_users': ['bob', 'dana'], 'distinct_source_ips': ['172.16.0.88', '192.168.1.45']}`
* **Agent Final Response:**
  > Here’s the summary for **failed** login events:
  > * **Number of matching events:** 3 (out of 6 total events in the log)
  > * **Affected users:** `bob`, `dana`
  > * **Distinct source IPs:** `172.16.0.88`, `192.168.1.45`
  >
  > No other details are available beyond this structured summary.

### Interaction 2: Alternative Valid Query (`locked` login events)
* **User Prompt:**
  > `How many locked login events occurred and which users were affected?`
* **Tool Step (`summarize_login_events`):**
  * **Input:** `{"status": "locked"}`
  * **Output:** `{'ok': True, 'status': 'locked', 'matching_count': 1, 'total_events_in_log': 6, 'affected_users': ['bob'], 'distinct_source_ips': ['192.168.1.45']}`
* **Agent Final Response:**
  > **Locked** login events summary:
  > * **Number of matching events:** 1 (out of 6 total events in the log)
  > * **Affected user(s):** `bob`
  >
  > The tool reports only one locked event, and the only user involved is **bob**. No additional details are available beyond this structured output.

### Interaction 3: Invalid / Unsupported Input (`expired` status)
* **User Prompt:**
  > `Check login events with status 'expired'.`
* **Tool Step (`summarize_login_events`):**
  * **Input:** `{"status": "expired"}`
  * **Output:** `{'ok': False, 'error': 'invalid_status', 'message': "Unsupported status 'expired'. Allowed values are: failed, locked, success."}`
* **Agent Final Response:**
  > The request could not be processed because **‘expired’** is not a supported status for the synthetic log.
  > * **Error:** `invalid_status` – Unsupported status `'expired'`.
  > * **Allowed values:** `failed`, `locked`, `success`.

---

### Supplementary Meta-AI Reflection

| Dimension | Documented Evidence & Observation |
| :--- | :--- |
| **Verification** | Compared the agent's final response for `failed` logins against the `summarize_login_events` tool Step output (`matching_count: 3`, `total_events_in_log: 6`, `affected_users: ['bob', 'dana']`, `distinct_source_ips: ['172.16.0.88', '192.168.1.45']`). Every number, username, and IP in the natural-language answer matched the tool output exactly. |
| **Challenge** | Checked the responses for unsupported claims or speculation (such as attributing the failed logins to a brute-force attack or inventing timestamps). No unsupported claims were observed; the agent explicitly stated *"No other details are available beyond this structured summary."* |
| **Evidence seeking** | Tested a second status (`locked`) via a separate tool-backed query (`How many locked login events occurred and which users were affected?`) to gather supporting context on whether user `bob` (who had failed logins) also experienced an account lockout. The tool confirmed `matching_count: 1` for `bob` from `192.168.1.45`. |
| **Clarification** | In Interaction 1, the original tool output reported `matching_count: 3` alongside `total_events_in_log: 6`, which could be ambiguous without context on whether `3` was the entire log or a filtered subset. The agent's phrasing (`3 (out of 6 total events in the log)`) directly resolved this distinction between the filtered subset and total log size. |
| **Justification** | I accept the agent's outputs because every quantitative claim is grounded in deterministic Python filtering (`summarize_login_events`), input validation properly rejects out-of-domain values (`expired`), and the model adheres to the system prompt's anti-hallucination boundaries. |
| **Reflection / calibration** | Relying on a tool-backed agent is appropriate for deterministic aggregation over known schemas, whereas free-form LLM text alone would risk miscounting or inventing IPs. Remaining limitations include the lack of per-event timestamps/correlation in the summary output and reliance on a static 6-event in-memory dataset rather than live log ingestion. |
