# Agent WAF - Policy-Enforcing Proxy for Agent Tool Calls

A Web Application Firewall (WAF) for AI agents that sits between an agent and its tools, inspecting, filtering, and logging every tool invocation in real time.

## Problem Statement

Most governance tooling only governs what agents *say*, not what they *do*. An agent can invoke any tool it has a connection to, with any parameters, with no inspection layer between the agent's decision and the tool's execution. This project addresses that security gap.

## Features

### Rule Engine
Four types of rules are implemented:

1. **Rate Limit Rules**: Limit tool calls to N per minute
   - Configurable window size
   - Per-agent tracking
   
2. **Parameter Validation Rules**: Validate tool parameters
   - Blocklist patterns (regex)
   - Blocked values
   - Size limits
   - Injection detection (SQL, XSS, command injection, path traversal)

3. **Data Scope Rules**: Restrict data access
   - Per-agent allowed scopes
   - Path-based restrictions
   - Prevents access to unauthorized data

4. **Sequence Rules**: Enforce tool call ordering
   - Define required sequences (e.g., authenticate before query)
   - Blocks out-of-order calls

### Core Components

- **Transparent Proxy**: Intercepts all tool calls without modifying agent code
- **Comprehensive Logging**: Every call logged with timestamp, agent ID, tool, sanitized parameters, rule evaluations, and disposition
- **Real-time Dashboard**: Web-based monitoring showing traffic and block events
- **Shadow Mode**: Log what would be blocked without actually blocking (for safe rule calibration)

## Installation

```bash
cd agent_waf
pip install -r requirements.txt
```

## Quick Start

```python
from waf import AgentWAFProxy, RuleEngine, WAFLogger, Dashboard
from waf.rules import RateLimitRule, ParameterValidationRule, DataScopeRule, SequenceRule

# Initialize components
engine = RuleEngine()
logger = WAFLogger()
proxy = AgentWAFProxy(engine, logger)
dashboard = Dashboard(logger, port=8080)

# Add rules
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

# Use through proxy
result = proxy.call_tool(
    agent_id="agent-1",
    tool_name="query_database",
    query="SELECT * FROM users"
)

if result.allowed:
    print(f"Success: {result.result}")
else:
    print(f"Blocked: {result.block_reason}")

# Start dashboard
dashboard.start()
print(f"Dashboard available at: {dashboard.get_url()}")
```

## Running Tests

```bash
python -m pytest tests/test_waf.py -v
# or
python tests/test_waf.py
```

## Success Criteria Coverage

| Criterion | Status | Test |
|-----------|--------|------|
| Rate limit fires correctly after N calls | ✅ | `TestRateLimitRule.test_rate_limit_blocks_after_limit` |
| Parameter blocklist catches injection | ✅ | `TestParameterValidationRule.test_injection_pattern_blocked` |
| Out-of-scope data access blocked | ✅ | `TestDataScopeRule.test_out_of_scope_blocked` |
| Sequence rule blocks out-of-order calls | ✅ | `TestSequenceRule.test_out_of_order_blocked` |
| Dashboard updates in real-time | ✅ | `Dashboard` class with WebSocket-like polling |
| Shadow mode for rule calibration (Bonus) | ✅ | `TestAgentWAFProxy.test_shadow_mode_logs_but_doesnt_block` |

## API Reference

### RuleEngine
- `add_rule(rule)`: Add a rule to the engine
- `evaluate_all(agent_id, tool_name, parameters)`: Evaluate all rules against a call
- `clear_session(agent_id)`: Clear session state for an agent

### AgentWAFProxy
- `register_tool(name, func)`: Register a tool function
- `call_tool(agent_id, tool_name, **parameters)`: Call a tool through the WAF
- `set_shadow_mode(enabled)`: Enable/disable shadow mode
- `is_shadow_mode()`: Check shadow mode status

### WAFLogger
- `log_call(...)`: Log a tool call
- `get_logs(agent_id?, tool_name?, disposition?, limit?)`: Retrieve logs
- `get_stats()`: Get aggregate statistics
- `export_logs(format)`: Export logs as JSON or CSV

### Dashboard
- `start(blocking)`: Start the HTTP server
- `stop()`: Stop the server
- `get_url()`: Get dashboard URL

## Architecture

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

## License

MIT License
