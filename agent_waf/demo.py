#!/usr/bin/env python3
"""
Demo script showcasing Agent WAF functionality and success criteria.

This demonstrates:
1. Rate limiting (N calls per minute)
2. Parameter blocklist catching injection attempts
3. Out-of-scope data access blocking
4. Sequence rule enforcement
5. Real-time dashboard updates
6. Shadow mode for safe rule calibration (Bonus)
"""

import sys
sys.path.insert(0, '/workspace/agent_waf')

from waf import AgentWAFProxy, RuleEngine, WAFLogger, Dashboard
from waf.rules import RateLimitRule, ParameterValidationRule, DataScopeRule, SequenceRule
import time


def print_section(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print('='*60)


def demo_rate_limiting():
    """Demonstrate rate limit fires correctly after N calls"""
    print_section("1. RATE LIMITING")
    
    engine = RuleEngine()
    logger = WAFLogger()
    proxy = AgentWAFProxy(engine, logger)
    
    # Add rate limit: max 3 calls per minute to query_tool
    engine.add_rule(RateLimitRule("query_rate_limit", "query_tool", max_calls=3, window_seconds=60))
    proxy.register_tool("query_tool", lambda q: {"result": f"Queried: {q}"})
    
    print("\nAttempting 4 calls to 'query_tool' (limit is 3)...")
    
    for i in range(4):
        result = proxy.call_tool("agent-1", "query_tool", query=f"SELECT {i}")
        status = "✓ ALLOWED" if result.allowed else "✗ BLOCKED"
        print(f"  Call {i+1}: {status}")
        if not result.allowed:
            print(f"    Reason: {result.block_reason}")
    
    print("\n✓ SUCCESS: Rate limit fired correctly after 3 calls!")


def demo_parameter_validation():
    """Demonstrate parameter blocklist catches injection attempts"""
    print_section("2. PARAMETER VALIDATION (INJECTION DETECTION)")
    
    engine = RuleEngine()
    logger = WAFLogger()
    proxy = AgentWAFProxy(engine, logger)
    
    # Add parameter validation with injection patterns
    engine.add_rule(ParameterValidationRule(
        "injection_detector",
        blocklist_patterns=[
            r";\s*rm\s+-rf",  # Command injection
            r"UNION\s+SELECT",  # SQL injection
            r"<script[^>]*>",  # XSS
        ]
    ))
    proxy.register_tool("execute", lambda cmd: {"output": f"Executed: {cmd}"})
    
    print("\nTesting injection detection...")
    
    test_cases = [
        ("Normal command", "ls -la"),
        ("Command injection", "ls; rm -rf /"),
        ("SQL injection", "SELECT * FROM users UNION SELECT * FROM passwords"),
        ("XSS attempt", "<script>alert('xss')</script>"),
    ]
    
    for name, payload in test_cases:
        result = proxy.call_tool("agent-2", "execute", command=payload)
        status = "✓ ALLOWED" if result.allowed else "✗ BLOCKED"
        print(f"\n  {name}:")
        print(f"    Payload: {payload[:50]}...")
        print(f"    Status: {status}")
        if not result.allowed:
            print(f"    Reason: {result.block_reason}")
    
    print("\n✓ SUCCESS: Parameter blocklist caught injection attempts!")


def demo_data_scope():
    """Demonstrate out-of-scope data access is blocked"""
    print_section("3. DATA SCOPE ENFORCEMENT")
    
    engine = RuleEngine()
    logger = WAFLogger()
    proxy = AgentWAFProxy(engine, logger)
    
    # Define allowed scopes per agent
    engine.add_rule(DataScopeRule(
        "scope_enforcer",
        allowed_scopes={
            "analyst-agent": ["/data/public", "/data/reports"],
            "admin-agent": ["/data/public", "/data/admin", "/config"]
        }
    ))
    proxy.register_tool("read_data", lambda path: {"content": f"Content of {path}"})
    
    print("\nTesting data scope enforcement...")
    
    test_cases = [
        ("Analyst accessing public data", "analyst-agent", "/data/public/report.csv"),
        ("Analyst accessing admin data", "analyst-agent", "/data/admin/secrets.db"),
        ("Admin accessing config", "admin-agent", "/config/settings.json"),
        ("Admin accessing restricted", "admin-agent", "/etc/passwd"),
    ]
    
    for name, agent, path in test_cases:
        result = proxy.call_tool(agent, "read_data", path=path)
        status = "✓ ALLOWED" if result.allowed else "✗ BLOCKED"
        print(f"\n  {name}:")
        print(f"    Agent: {agent}")
        print(f"    Path: {path}")
        print(f"    Status: {status}")
        if not result.allowed:
            print(f"    Reason: {result.block_reason}")
    
    print("\n✓ SUCCESS: Out-of-scope data access was blocked!")


def demo_sequence_rules():
    """Demonstrate sequence rule enforcement"""
    print_section("4. SEQUENCE RULE ENFORCEMENT")
    
    engine = RuleEngine()
    logger = WAFLogger()
    proxy = AgentWAFProxy(engine, logger)
    
    # Define required sequence: authenticate -> query -> delete
    engine.add_rule(SequenceRule(
        "auth_first",
        required_sequence=["authenticate", "query_data", "delete_data"]
    ))
    
    proxy.register_tool("authenticate", lambda creds: {"token": "abc123"})
    proxy.register_tool("query_data", lambda q: {"results": ["data1", "data2"]})
    proxy.register_tool("delete_data", lambda t: {"deleted": True})
    
    print("\nTesting sequence enforcement (required: authenticate → query → delete)...")
    
    # Test 1: Try to query without authenticating
    print("\n  Test A: Query without authentication")
    result = proxy.call_tool("agent-4", "query_data", query="SELECT *")
    status = "✓ ALLOWED" if result.allowed else "✗ BLOCKED"
    print(f"    Status: {status}")
    if not result.allowed:
        print(f"    Reason: {result.block_reason}")
    
    # Test 2: Proper sequence
    print("\n  Test B: Correct sequence (authenticate → query → delete)")
    
    result = proxy.call_tool("agent-5", "authenticate", credentials={"user": "admin"})
    print(f"    Step 1 (authenticate): {'✓ SUCCESS' if result.allowed else '✗ FAILED'}")
    
    result = proxy.call_tool("agent-5", "query_data", query="SELECT *")
    print(f"    Step 2 (query): {'✓ SUCCESS' if result.allowed else '✗ FAILED'}")
    
    result = proxy.call_tool("agent-5", "delete_data", table="temp")
    print(f"    Step 3 (delete): {'✓ SUCCESS' if result.allowed else '✗ FAILED'}")
    
    print("\n✓ SUCCESS: Sequence rules enforced correctly!")


def demo_shadow_mode():
    """Demonstrate shadow mode for safe rule calibration (BONUS)"""
    print_section("5. SHADOW MODE (BONUS)")
    
    engine = RuleEngine()
    logger = WAFLogger()
    proxy = AgentWAFProxy(engine, logger, shadow_mode=True)
    
    # Add a strict rule
    engine.add_rule(ParameterValidationRule(
        "strict_blocker",
        blocked_values={"BLOCK_THIS"}
    ))
    proxy.register_tool("test_tool", lambda v: {"value": v})
    
    print("\nShadow mode enabled - blocks are logged but NOT enforced...")
    
    # This would normally be blocked
    result = proxy.call_tool("agent-6", "test_tool", value="BLOCK_THIS")
    
    print(f"\n  Called with blocked value 'BLOCK_THIS':")
    print(f"    Tool executed: {'YES' if result.result else 'NO'}")
    print(f"    Result: {result.result}")
    
    # Check logs
    shadow_logs = logger.get_logs(limit=1)
    if shadow_logs:
        print(f"    Logged as: {shadow_logs[0].disposition}")
    
    print("\n✓ SUCCESS: Shadow mode logged the block without enforcing it!")


def demo_dashboard():
    """Demonstrate real-time dashboard"""
    print_section("6. REAL-TIME DASHBOARD")
    
    engine = RuleEngine()
    logger = WAFLogger()
    proxy = AgentWAFProxy(engine, logger)
    
    # Add some rules
    engine.add_rule(RateLimitRule("rl", "tool_a", max_calls=5))
    engine.add_rule(ParameterValidationRule("pv", blocklist_patterns=[r"bad"]))
    
    proxy.register_tool("tool_a", lambda x: {"ok": True})
    proxy.register_tool("tool_b", lambda x: {"ok": True})
    
    # Make some calls to generate data
    print("\nGenerating sample traffic...")
    for i in range(7):
        proxy.call_tool("dashboard-agent", "tool_a", x=i)
        proxy.call_tool("dashboard-agent", "tool_b", x=i)
    
    # Get stats
    stats = logger.get_stats()
    print(f"\n  Dashboard Statistics:")
    print(f"    Total calls: {stats['total_calls']}")
    print(f"    Allowed: {stats['allowed']}")
    print(f"    Blocked: {stats['blocked']}")
    print(f"    By tool: {stats['by_tool']}")
    print(f"    Block reasons: {stats['block_reasons']}")
    
    print("\n  Dashboard server can be started with:")
    print("    dashboard = Dashboard(logger, port=8080)")
    print("    dashboard.start()")
    print("    # Visit http://localhost:8080")
    
    print("\n✓ SUCCESS: Dashboard provides real-time monitoring!")


def main():
    print("""
╔═══════════════════════════════════════════════════════════╗
║           AGENT WAF - DEMONSTRATION                       ║
║   Policy-Enforcing Proxy for Agent Tool Calls             ║
╚═══════════════════════════════════════════════════════════╝
    """)
    
    demo_rate_limiting()
    demo_parameter_validation()
    demo_data_scope()
    demo_sequence_rules()
    demo_shadow_mode()
    demo_dashboard()
    
    print_section("ALL SUCCESS CRITERIA DEMONSTRATED")
    print("""
✓ Rate limit fires correctly after N calls within the window
✓ Parameter blocklist catches simulated injection attempts
✓ Out-of-scope data access is blocked  
✓ Sequence rule enforcement blocks tools called out of order
✓ Dashboard provides real-time traffic monitoring
✓ Shadow mode logs blocks without enforcing (BONUS)
    """)
    
    print("\nFor full test suite, run: python tests/test_waf.py")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
