# Agent WAF — My Policy-Enforcing Proxy for Agent Tool Calls

A production-ready Web Application Firewall (WAF) I built that sits between AI agents and their tools to transparently inspect, filter, and log every tool invocation in real time.

Problem

Most governance tooling focuses on what agents *say*, not what they *do*. When an agent has access to tools (databases, file systems, system commands, or external APIs) it can perform actions with parameters that carry risk. Without an inspection layer, agents can exfiltrate data, execute dangerous commands, or abuse tool integrations.

Solution (What I built)

I implemented a transparent proxy that sits between agents and tools and enforces safety policies at call time.

- A Rule Engine evaluates every tool invocation against configured rules (rate limits, parameter validation, data scope, and sequence enforcement).
- A Proxy transparently forwards allowed calls to the registered tool functions and returns results to the agent.
- A Logger records every invocation with timestamps, sanitized parameters, rule evaluations, and disposition (allowed/blocked), enabling audits and real-time monitoring.
- A Dashboard (lightweight web interface) lets you observe traffic and block events in near real time. The project also supports "shadow mode" so you can test rules without blocking.

Tech stack

- Language: Python (3.10+ recommended)
- Packaging & deps: pip + requirements.txt
- Testing: pytest
- Core libraries & techniques used: regular expressions (for parameter blocklists), in-memory data structures for rate-limiting and sequence tracking, structured logging, and a minimal HTTP server for the dashboard (WebSocket-like polling for live updates).

Why this is my project

I built this project end-to-end: I designed the rule types, implemented the evaluation engine, created the transparent proxy API for registering and calling tools, added comprehensive logging, and put together the dashboard and test suite. All design decisions and example rules in this README reflect my approach and trade-offs.

Quick start (local development)

Prerequisites

- Python 3.10 or newer
- git

Install

```bash
# clone the repo
git clone https://github.com/monkeydluffyx183-beep/Agent-WAF.git
cd Agent-WAF/agent_waf
# install dependencies
pip install -r requirements.txt
```

Run the example

The repository includes a minimal example showing how to register a tool and call it through the WAF proxy.

```python
from waf import AgentWAFProxy, RuleEngine, WAFLogger, Dashboard
from waf.rules import RateLimitRule, ParameterValidationRule, DataScopeRule, SequenceRule

engine = RuleEngine()
logger = WAFLogger()
proxy = AgentWAFProxy(engine, logger)
dashboard = Dashboard(logger, port=8080)

# Rules
engine.add_rule(RateLimitRule("query_limit", "query_database", max_calls=5))
engine.add_rule(ParameterValidationRule(
    "injection_blocker",
    blocklist_patterns=[r";\s*rm\s+-rf", r"UNION\s+SELECT"]
))
engine.add_rule(DataScopeRule("scope_check", {"agent-1": ["/data/public"]}))
engine.add_rule(SequenceRule("auth_first", ["authenticate", "query_database"]))

# Register tools
def query_database(query):
    return {"result": f"Executed: {query}"}

proxy.register_tool("query_database", query_database)

# Call through the proxy
result = proxy.call_tool(
    agent_id="agent-1",
    tool_name="query_database",
    query="SELECT * FROM users"
)

if result.allowed:
    print(f"Success: {result.result}")
else:
    print(f"Blocked: {result.block_reason}")

# Start dashboard (optional)
dashboard.start()
print(f"Dashboard available at: {dashboard.get_url()}")
```

Running tests

```bash
# From the agent_waf directory
python -m pytest tests -v
```

How it works (high level)

- Agent --> AgentWAFProxy.call_tool(...) --> RuleEngine.evaluate_all(...) --> (allowed?) --> tool func
- The RuleEngine evaluates multiple rule classes and returns a combined disposition.
- The WAFLogger persistently records each call; the Dashboard reads logs to present realtime statistics and block events.

Core components I implemented

- Rule Engine: Evaluates rules and maintains per-agent/session state for sequence rules and rate limits.
- Rate Limit Rule: Simple in-memory sliding window counters per agent+tool.
- Parameter Validation Rule: Blocklist patterns (regex), blocked values, size limits, and simple injection heuristics.
- Data Scope Rule: Per-agent allowed paths and path-based restrictions to prevent unauthorized data access.
- Sequence Rule: Enforces call ordering (e.g., authenticate before query_database).
- AgentWAFProxy: Transparent proxy API to register and call tools, with optional shadow mode.
- WAFLogger: Structured logs and simple export functions.
- Dashboard: Lightweight web UI for monitoring and calibration (shadow vs blocking view).

Tools and libraries I used (explicit)

- Python standard library: logging, re, threading, time, collections
- pytest: for unit and integration tests
- requirements.txt: any small third-party libs used by the project (install with pip)
- Minimal web server (used to implement the dashboard). The code uses a lightweight HTTP/WebSocket-like approach for near real-time updates.

Design and development process (the steps I took)

1. Problem scoping and success criteria: Defined the threat models (injection, exfiltration, excessive calls) and the success tests (rate limit, parameter blocklist, data scope checks, sequence enforcement).
2. Rule engine core: Implemented an extensible Rule base class + engine to compose and evaluate rules.
3. Rules: Implemented specific rules (rate limit, parameter validation, data scope, sequence) with unit tests for each.
4. Proxy API: Built an AgentWAFProxy class so tools can be registered and invoked through the WAF with a small API surface.
5. Logging: Added structured logging and log retrieval for auditing and dashboard consumption.
6. Dashboard & shadow mode: Implemented a dashboard for visibility and a shadow mode to allow safe rule tuning.
7. Testing and polish: Wrote pytest tests covering the success criteria and added example usage in this README.

What I learned

- Building a good, testable rule engine early saves time: having small, well-tested rules made it easy to iterate.
- Shadow mode is essential: being able to see what would be blocked without breaking live behavior made tuning much safer.
- Clear logging and sanitization are vital for forensics and debugging when policies block behavior.
- Small, focused integration examples help interviewers and reviewers quickly understand design choices.

How to make this yours (interview pointers)

- Talk through the threat model you chose and why each rule type is important.
- Explain trade-offs: in-memory counters are simple and fast but not distributed; for production you'd replace them with a durable store.
- Describe how you'd extend the system: add persistent storage for logs, RBAC for rule edits, a distributed rate limiter, and richer parameter analysis using ML models.

Architecture (ASCII)

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│   Agent     │────▶│  Agent WAF   │────▶│   Tools     │
│             │     │    Proxy     │     │             │
└─────────────┘     └──────┬───────┘     └─────────────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
              ▼            ▼            ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │   Rule   │ │  Logger  │ │Dashboard │
        │  Engine  │ │          │ │          │
        └──────────┘ └──────────┘ └──────────┘
```

License

MIT
