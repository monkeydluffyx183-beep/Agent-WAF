"""Comprehensive test suite for Agent WAF"""

import unittest
import time
from datetime import datetime, timedelta

# Import WAF components
import sys
sys.path.insert(0, '/workspace/agent_waf')

from waf.rules import (
    RuleEngine, RateLimitRule, ParameterValidationRule, 
    DataScopeRule, SequenceRule, RuleEvaluation
)
from waf.logger import WAFLogger, Disposition
from waf.proxy import AgentWAFProxy, ToolWrapper
from waf.dashboard import Dashboard, DashboardData


class TestRateLimitRule(unittest.TestCase):
    """Test rate limiting functionality"""
    
    def setUp(self):
        self.rule = RateLimitRule(
            name="test_rate_limit",
            tool_name="query_database",
            max_calls=3,
            window_seconds=60
        )
        self.engine = RuleEngine()
        self.engine.add_rule(self.rule)
    
    def test_rate_limit_allows_within_limit(self):
        """Calls within limit should be allowed"""
        for i in range(3):
            evaluations = self.engine.evaluate_all(
                agent_id="agent-1",
                tool_name="query_database",
                parameters={"query": "SELECT 1"}
            )
            rate_evals = [e for e in evaluations if e.rule_type == "rate_limit"]
            self.assertTrue(all(e.passed for e in rate_evals))
    
    def test_rate_limit_blocks_after_limit(self):
        """Calls exceeding limit should be blocked"""
        # Make 3 calls (the limit)
        for i in range(3):
            self.engine.evaluate_all(
                agent_id="agent-1",
                tool_name="query_database",
                parameters={"query": "SELECT 1"}
            )
        
        # 4th call should be blocked
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="query_database",
            parameters={"query": "SELECT 2"}
        )
        rate_evals = [e for e in evaluations if e.rule_type == "rate_limit"]
        self.assertFalse(any(e.passed for e in rate_evals))
        self.assertIn("Rate limit exceeded", rate_evals[0].message)
    
    def test_rate_limit_resets_after_window(self):
        """Rate limit should reset after window expires"""
        # Create a rule with very short window
        short_rule = RateLimitRule(
            name="short_rate_limit",
            tool_name="test_tool",
            max_calls=2,
            window_seconds=1  # 1 second window
        )
        
        # Make 2 calls
        for i in range(2):
            short_rule.evaluate("agent-1", "test_tool", {}, {})
        
        # 3rd call should be blocked
        eval3 = short_rule.evaluate("agent-1", "test_tool", {}, {})
        self.assertFalse(eval3.passed)
        
        # Wait for window to expire
        time.sleep(1.5)
        
        # Now should be allowed again
        eval4 = short_rule.evaluate("agent-1", "test_tool", {}, {})
        self.assertTrue(eval4.passed)


class TestParameterValidationRule(unittest.TestCase):
    """Test parameter validation functionality"""
    
    def setUp(self):
        self.rule = ParameterValidationRule(
            name="test_param_validation",
            blocklist_patterns=[r";\s*rm\s+-rf", r"<script[^>]*>"],
            max_param_size=100,
            blocked_values={"DROP TABLE"}
        )
        self.engine = RuleEngine()
        self.engine.add_rule(self.rule)
    
    def test_valid_parameters_pass(self):
        """Valid parameters should pass validation"""
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="query_database",
            parameters={"query": "SELECT * FROM users WHERE id = 1"}
        )
        param_evals = [e for e in evaluations if e.rule_type == "parameter_validation"]
        self.assertTrue(all(e.passed for e in param_evals))
    
    def test_injection_pattern_blocked(self):
        """Injection patterns should be blocked"""
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="execute_command",
            parameters={"command": "ls; rm -rf /"}
        )
        param_evals = [e for e in evaluations if e.rule_type == "parameter_validation"]
        self.assertFalse(any(e.passed for e in param_evals))
        self.assertIn("blocked pattern", param_evals[0].message.lower())
    
    def test_xss_attempt_blocked(self):
        """XSS attempts should be blocked"""
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="send_email",
            parameters={"body": "<script>alert('xss')</script>"}
        )
        param_evals = [e for e in evaluations if e.rule_type == "parameter_validation"]
        self.assertFalse(any(e.passed for e in param_evals))
    
    def test_blocked_value_rejected(self):
        """Blocked values should be rejected"""
        # Test with exact match - the blocked value check looks for exact string match
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="query_database",
            parameters={"query": "DROP TABLE"}  # Exact match to blocked value
        )
        param_evals = [e for e in evaluations if e.rule_type == "parameter_validation"]
        self.assertFalse(any(e.passed for e in param_evals))
        self.assertIn("blocked value", param_evals[0].message.lower())
    
    def test_size_limit_enforced(self):
        """Parameters exceeding size limit should be blocked"""
        large_query = "A" * 150  # Exceeds 100 char limit
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="query_database",
            parameters={"query": large_query}
        )
        param_evals = [e for e in evaluations if e.rule_type == "parameter_validation"]
        self.assertFalse(any(e.passed for e in param_evals))
        self.assertIn("exceeds size limit", param_evals[0].message.lower())


class TestDataScopeRule(unittest.TestCase):
    """Test data scope enforcement"""
    
    def setUp(self):
        self.rule = DataScopeRule(
            name="test_data_scope",
            allowed_scopes={
                "agent-1": ["/data/public", "/data/shared"],
                "agent-2": ["/data/private"]
            }
        )
        self.engine = RuleEngine()
        self.engine.add_rule(self.rule)
    
    def test_allowed_scope_access(self):
        """Access to allowed scopes should succeed"""
        # Test with a path within allowed scope
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="read_file",
            parameters={"path": "/data/public/file.txt"}
        )
        scope_evals = [e for e in evaluations if e.rule_type == "data_scope"]
        # The rule should pass because /data/public is in agent-1's allowed scopes
        # and the path doesn't access any restricted areas
        self.assertTrue(all(e.passed for e in scope_evals))
    
    def test_out_of_scope_blocked(self):
        """Access to out-of-scope data should be blocked"""
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="read_file",
            parameters={"path": "/admin/secrets.txt"}
        )
        scope_evals = [e for e in evaluations if e.rule_type == "data_scope"]
        self.assertFalse(any(e.passed for e in scope_evals))
        # Check for either restricted scope or denied access message
        msg = scope_evals[0].message.lower()
        self.assertTrue("restricted scope" in msg or "denied" in msg)
    
    def test_no_scope_defined(self):
        """Agents without defined scope should be blocked"""
        evaluations = self.engine.evaluate_all(
            agent_id="unknown-agent",
            tool_name="query_database",
            parameters={"query": "SELECT 1"}
        )
        scope_evals = [e for e in evaluations if e.rule_type == "data_scope"]
        self.assertFalse(any(e.passed for e in scope_evals))
        self.assertIn("No data scope defined", scope_evals[0].message)


class TestSequenceRule(unittest.TestCase):
    """Test sequence rule enforcement"""
    
    def setUp(self):
        self.rule = SequenceRule(
            name="auth_first",
            required_sequence=["authenticate", "query_database", "delete_data"]
        )
        self.engine = RuleEngine()
        self.engine.add_rule(self.rule)
    
    def test_first_tool_allowed(self):
        """First tool in sequence should be allowed"""
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="authenticate",
            parameters={"credentials": {"username": "user1"}}
        )
        seq_evals = [e for e in evaluations if e.rule_type == "sequence"]
        self.assertTrue(all(e.passed for e in seq_evals))
    
    def test_out_of_order_blocked(self):
        """Tools called out of sequence should be blocked"""
        # Try to call query_database without authenticate first
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="query_database",
            parameters={"query": "SELECT 1"}
        )
        seq_evals = [e for e in evaluations if e.rule_type == "sequence"]
        self.assertFalse(any(e.passed for e in seq_evals))
        self.assertIn("Missing prerequisite", seq_evals[0].message)
    
    def test_correct_sequence_allowed(self):
        """Correct sequence should be allowed"""
        # First authenticate
        self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="authenticate",
            parameters={"credentials": {"username": "user1"}}
        )
        
        # Then query_database should work
        evaluations = self.engine.evaluate_all(
            agent_id="agent-1",
            tool_name="query_database",
            parameters={"query": "SELECT 1"}
        )
        seq_evals = [e for e in evaluations if e.rule_type == "sequence"]
        self.assertTrue(all(e.passed for e in seq_evals))


class TestAgentWAFProxy(unittest.TestCase):
    """Test the WAF proxy integration"""
    
    def setUp(self):
        self.engine = RuleEngine()
        self.logger = WAFLogger()
        self.proxy = AgentWAFProxy(self.engine, self.logger)
        
        # Register sample tools
        self.proxy.register_tool("query_database", lambda query: {"result": query})
        self.proxy.register_tool("authenticate", lambda credentials: {"status": "ok"})
    
    def test_proxy_allows_valid_call(self):
        """Valid calls through proxy should succeed"""
        result = self.proxy.call_tool(
            agent_id="agent-1",
            tool_name="query_database",
            query="SELECT 1"
        )
        self.assertTrue(result.allowed)
        self.assertIsNotNone(result.result)
    
    def test_proxy_blocks_unknown_tool(self):
        """Unknown tools should be blocked"""
        result = self.proxy.call_tool(
            agent_id="agent-1",
            tool_name="nonexistent_tool",
            param="value"
        )
        self.assertFalse(result.allowed)
        self.assertIn("Unknown tool", result.block_reason)
    
    def test_shadow_mode_logs_but_doesnt_block(self):
        """Shadow mode should log blocks but still execute"""
        # Add a restrictive rule
        self.engine.add_rule(ParameterValidationRule(
            name="block_all",
            blocked_values={"BLOCK_ME"}
        ))
        
        # Enable shadow mode
        self.proxy.set_shadow_mode(True)
        
        # Call with blocked value
        result = self.proxy.call_tool(
            agent_id="agent-1",
            tool_name="query_database",
            query="BLOCK_ME"
        )
        
        # In shadow mode, should still execute but log as shadow_blocked
        logs = self.logger.get_logs(disposition=Disposition.SHADOW_BLOCKED)
        self.assertEqual(len(logs), 1)
        
        # Disable shadow mode
        self.proxy.set_shadow_mode(False)


class TestWAFLogger(unittest.TestCase):
    """Test logging functionality"""
    
    def setUp(self):
        self.logger = WAFLogger()
    
    def test_log_entry_created(self):
        """Log entries should be created for each call"""
        self.logger.log_call(
            agent_id="agent-1",
            tool_name="test_tool",
            parameters={"key": "value"},
            rule_evaluations=[{"rule": "test", "passed": True}],
            disposition=Disposition.ALLOWED
        )
        
        logs = self.logger.get_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].agent_id, "agent-1")
        self.assertEqual(logs[0].tool_name, "test_tool")
    
    def test_sensitive_data_sanitized(self):
        """Sensitive parameters should be sanitized"""
        self.logger.log_call(
            agent_id="agent-1",
            tool_name="auth_tool",
            parameters={"password": "secret123", "token": "abc123"},
            rule_evaluations=[],
            disposition=Disposition.ALLOWED
        )
        
        logs = self.logger.get_logs()
        params = logs[0].parameters_sanitized
        
        self.assertEqual(params["password"], "***REDACTED***")
        self.assertEqual(params["token"], "***REDACTED***")
    
    def test_stats_calculation(self):
        """Statistics should be calculated correctly"""
        for i in range(5):
            self.logger.log_call(
                agent_id="agent-1",
                tool_name="tool_a",
                parameters={},
                rule_evaluations=[],
                disposition=Disposition.ALLOWED if i < 3 else Disposition.BLOCKED,
                blocking_rule="test_rule" if i >= 3 else None
            )
        
        stats = self.logger.get_stats()
        self.assertEqual(stats["total_calls"], 5)
        self.assertEqual(stats["allowed"], 3)
        self.assertEqual(stats["blocked"], 2)


class TestIntegration(unittest.TestCase):
    """Integration tests for complete WAF workflow"""
    
    def test_complete_workflow(self):
        """Test complete WAF workflow with all rule types"""
        # Setup - create fresh engine for each test to avoid rule conflicts
        engine = RuleEngine()
        logger = WAFLogger()
        proxy = AgentWAFProxy(engine, logger)
        
        # Add rules that work together without conflicts
        engine.add_rule(RateLimitRule("rl", "fast_tool", max_calls=3))
        engine.add_rule(ParameterValidationRule("pv", blocklist_patterns=[r";\s*rm"]))
        # Single data scope rule covering all test agents
        engine.add_rule(DataScopeRule("ds", {
            "agent-1": ["/public"],
            "agent-2": ["/public"], 
            "agent-3": ["/any"]
        }))
        engine.add_rule(SequenceRule("seq", ["auth", "query_db"]))
        
        # Register tools
        proxy.register_tool("auth", lambda **kw: {"ok": True})
        proxy.register_tool("query_db", lambda **kw: {"data": "result"})
        proxy.register_tool("fast_tool", lambda **kw: {"status": "ok"})
        
        # Test 1: Rate limit fires after N calls
        for i in range(3):
            result = proxy.call_tool("agent-1", "fast_tool", q="1")
        
        result = proxy.call_tool("agent-1", "fast_tool", q="2")
        self.assertFalse(result.allowed)
        self.assertIn("rate limit", result.block_reason.lower())
        
        # Test 2: Parameter blocklist catches injection (use fresh agent)
        result = proxy.call_tool("agent-2", "query_db", q="test; rm -rf /")
        self.assertFalse(result.allowed)
        msg = result.block_reason.lower()
        self.assertTrue("injection" in msg or "blocked pattern" in msg, 
                       f"Expected injection or blocked pattern message, got: {result.block_reason}")
        
        # Test 3: Sequence rule blocks out-of-order calls
        result = proxy.call_tool("agent-3", "query_db", q="1")
        self.assertFalse(result.allowed)
        # Should be blocked by sequence rule (missing auth prerequisite)
        msg = result.block_reason.lower()
        self.assertTrue("prerequisite" in msg or "sequence" in msg,
                       f"Expected sequence/prerequisite message, got: {result.block_reason}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
