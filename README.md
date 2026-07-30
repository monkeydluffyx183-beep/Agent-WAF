# Agent-WAF

A production-grade, policy-enforcing proxy between AI agents and their tools that transparently inspects, filters, and logs every tool invocation in real time.

Problem

When AI agents have access to tools (databases, file systems, shell commands, or external APIs) they can do more than just "talk" — they can act. Without an inspection and enforcement layer, agents can:

- Exfiltrate sensitive data by issuing queries or file reads.
- Execute dangerous commands (accidental or malicious).
- Abuse rate-limited or billing-sensitive APIs.

Solution (what I built)

Agent-WAF is a transparent proxy that enforces safety policies at tool-call time. It evaluates each invocation using a small, extensible Rule Engine and either allows, blocks, or logs the call. Key capabilities:

- Rate limiting (per-agent + per-tool)
- Parameter validation (regex blocklists, size limits, simple injection heuristics)
- Data scope restrictions (per-agent allowed paths)
- Sequence enforcement (require authenticate before query, etc.)
- Shadow mode for non-disruptive rule tuning
- Structured logging and a lightweight dashboard for near-real-time visibility

Tech stack

- Language: Python 3.10+
- Dependency manager: pip (requirements.txt)
- Testing: pytest
- Libraries & techniques: Python stdlib (logging, re, threading, collections, time), small HTTP server for dashboard, regex-based validation, in-memory sliding-window counters for rate limiting

Quick setup (local)

1. Clone the repo

```bash
git clone https://github.com/monkeydluffyx183-beep/Agent-WAF.git
cd Agent-WAF/agent_waf
pip install -r requirements.txt
```

2. Run the example in agent_waf/README.md to register a tool and call it through the WAF proxy. The detailed usage and example code live in agent_waf/README.md (link below).

Tests

```bash
# from agent_waf directory
python -m pytest tests -v
```

More docs

The repository contains a longer, interview-friendly README with examples, design notes, and a "what I learned" section: agent_waf/README.md

What I learned (high level)

- Build small, testable rule units early — they make iteration safe and fast.
- Shadow mode is essential for deploying policy changes without breaking behavior in production.
- Clear, sanitized logging is critical for auditing and debugging blocked actions.
- In-memory mechanisms are simple and fast but need a plan for distribution and persistence for production workloads.

License

MIT

----

For implementation details, examples, and interview pointers: see agent_waf/README.md
