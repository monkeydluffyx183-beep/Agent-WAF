"""WAF Rule Engine - Implements various rule types for tool call validation"""

import re
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Set
from dataclasses import dataclass
from collections import defaultdict


@dataclass
class RuleEvaluation:
    """Result of evaluating a single rule"""
    rule_name: str
    rule_type: str
    passed: bool
    message: str


class BaseRule(ABC):
    """Abstract base class for all WAF rules"""
    
    def __init__(self, name: str, enabled: bool = True):
        self.name = name
        self.enabled = enabled
    
    @abstractmethod
    def evaluate(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any],
        session_state: Dict[str, Any]
    ) -> RuleEvaluation:
        """Evaluate the rule against a tool call"""
        pass


class RateLimitRule(BaseRule):
    """Rate limiting rule - limits calls to N per minute per tool"""
    
    def __init__(
        self,
        name: str,
        tool_name: str,
        max_calls: int,
        window_seconds: int = 60,
        enabled: bool = True
    ):
        super().__init__(name, enabled)
        self.tool_name = tool_name
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._call_history: Dict[str, List[datetime]] = defaultdict(list)
        self._lock = threading.Lock()
    
    def evaluate(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any],
        session_state: Dict[str, Any]
    ) -> RuleEvaluation:
        if not self.enabled:
            return RuleEvaluation(self.name, "rate_limit", True, "Rule disabled")
        
        if tool_name != self.tool_name:
            return RuleEvaluation(self.name, "rate_limit", True, f"Not applicable to {tool_name}")
        
        now = datetime.utcnow()
        window_start = now - timedelta(seconds=self.window_seconds)
        
        with self._lock:
            # Clean old entries
            self._call_history[agent_id] = [
                ts for ts in self._call_history[agent_id]
                if ts > window_start
            ]
            
            # Check rate limit
            if len(self._call_history[agent_id]) >= self.max_calls:
                return RuleEvaluation(
                    self.name,
                    "rate_limit",
                    False,
                    f"Rate limit exceeded: {len(self._call_history[agent_id])} calls in last {self.window_seconds}s (max: {self.max_calls})"
                )
            
            # Record this call
            self._call_history[agent_id].append(now)
        
        return RuleEvaluation(
            self.name,
            "rate_limit",
            True,
            f"Within rate limit ({len(self._call_history[agent_id])}/{self.max_calls})"
        )


class ParameterValidationRule(BaseRule):
    """Parameter validation rule - checks parameters against blocklist and size limits"""
    
    def __init__(
        self,
        name: str,
        blocklist_patterns: Optional[List[str]] = None,
        max_param_size: int = 10000,
        blocked_values: Optional[Set[str]] = None,
        enabled: bool = True
    ):
        super().__init__(name, enabled)
        self.blocklist_patterns = [re.compile(p) for p in (blocklist_patterns or [])]
        self.max_param_size = max_param_size
        self.blocked_values = blocked_values or set()
    
    def evaluate(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any],
        session_state: Dict[str, Any]
    ) -> RuleEvaluation:
        if not self.enabled:
            return RuleEvaluation(self.name, "parameter_validation", True, "Rule disabled")
        
        # Check parameter sizes
        for param_name, value in parameters.items():
            str_value = str(value)
            
            # Size check
            if len(str_value) > self.max_param_size:
                return RuleEvaluation(
                    self.name,
                    "parameter_validation",
                    False,
                    f"Parameter '{param_name}' exceeds size limit ({len(str_value)} > {self.max_param_size})"
                )
            
            # Blocklist pattern check
            for pattern in self.blocklist_patterns:
                if pattern.search(str_value):
                    return RuleEvaluation(
                        self.name,
                        "parameter_validation",
                        False,
                        f"Parameter '{param_name}' matches blocked pattern: {pattern.pattern}"
                    )
            
            # Blocked value check
            if str_value in self.blocked_values:
                return RuleEvaluation(
                    self.name,
                    "parameter_validation",
                    False,
                    f"Parameter '{param_name}' has blocked value: {str_value}"
                )
            
            # Check for injection attempts in string values
            if isinstance(value, str):
                injection_patterns = [
                    r';\s*rm\s+-rf',  # Command injection
                    r'<script[^>]*>',  # XSS
                    r'\.\./\.\.',  # Path traversal
                    r'UNION\s+SELECT',  # SQL injection
                    r'OR\s+1\s*=\s*1',  # SQL injection
                ]
                for inj_pattern in injection_patterns:
                    if re.search(inj_pattern, value, re.IGNORECASE):
                        return RuleEvaluation(
                            self.name,
                            "parameter_validation",
                            False,
                            f"Potential injection detected in parameter '{param_name}'"
                        )
        
        return RuleEvaluation(
            self.name,
            "parameter_validation",
            True,
            "All parameters validated"
        )


class DataScopeRule(BaseRule):
    """Data scope rule - restricts access to data outside declared scope"""
    
    def __init__(
        self,
        name: str,
        allowed_scopes: Dict[str, List[str]],  # agent_id -> allowed scopes
        enabled: bool = True
    ):
        super().__init__(name, enabled)
        self.allowed_scopes = allowed_scopes
    
    def evaluate(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any],
        session_state: Dict[str, Any]
    ) -> RuleEvaluation:
        if not self.enabled:
            return RuleEvaluation(self.name, "data_scope", True, "Rule disabled")
        
        # Get agent's allowed scopes
        agent_scopes = self.allowed_scopes.get(agent_id, [])
        
        if not agent_scopes:
            return RuleEvaluation(
                self.name,
                "data_scope",
                False,
                f"No data scope defined for agent {agent_id}"
            )
        
        # Check for scope references in parameters
        scope_params = ['scope', 'data_scope', 'resource_scope', 'directory', 'bucket']
        
        for param_name, value in parameters.items():
            if isinstance(value, str):
                # Check if parameter name suggests it's a scope parameter (not path)
                is_scope_param = any(sp == param_name.lower() for sp in scope_params)
                
                # Check if value looks like a path that might access restricted areas
                if value.startswith('/'):
                    # Extract potential restricted scope from path
                    path_scopes = ['/admin', '/system', '/root', '/etc', '/private']
                    for restricted in path_scopes:
                        if value.startswith(restricted) or f'{restricted}/' in value:
                            if restricted not in agent_scopes:
                                return RuleEvaluation(
                                    self.name,
                                    "data_scope",
                                    False,
                                    f"Path '{value}' accesses restricted scope '{restricted}'"
                                )
                    
                    # If the path starts with an allowed scope, allow it
                    for allowed in agent_scopes:
                        if value.startswith(allowed + '/') or value == allowed:
                            # Path is within allowed scope
                            break
                    else:
                        # Path doesn't match any allowed scope - but only block if it's explicitly a scope param
                        pass  # Don't block arbitrary paths unless they hit restricted areas
                
                # If it's explicitly a scope parameter, check against allowed scopes
                if is_scope_param and value not in agent_scopes:
                    return RuleEvaluation(
                        self.name,
                        "data_scope",
                        False,
                        f"Access to scope '{value}' denied for agent {agent_id}. Allowed: {agent_scopes}"
                    )
        
        return RuleEvaluation(
            self.name,
            "data_scope",
            True,
            f"Access within allowed scopes: {agent_scopes}"
        )


class SequenceRule(BaseRule):
    """Sequence rule - enforces tool call ordering"""
    
    def __init__(
        self,
        name: str,
        required_sequence: List[str],  # e.g., ['authenticate', 'query_data']
        enabled: bool = True
    ):
        super().__init__(name, enabled)
        self.required_sequence = required_sequence
    
    def evaluate(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any],
        session_state: Dict[str, Any]
    ) -> RuleEvaluation:
        if not self.enabled:
            return RuleEvaluation(self.name, "sequence", True, "Rule disabled")
        
        if tool_name not in self.required_sequence:
            return RuleEvaluation(self.name, "sequence", True, f"Not applicable to {tool_name}")
        
        # Get the expected position of this tool in the sequence
        try:
            expected_position = self.required_sequence.index(tool_name)
        except ValueError:
            return RuleEvaluation(self.name, "sequence", True, "Tool not in sequence")
        
        # Get session's call history
        session_calls = session_state.get('call_history', [])
        
        if expected_position == 0:
            # First tool in sequence, always allowed
            return RuleEvaluation(
                self.name,
                "sequence",
                True,
                f"{tool_name} is first in sequence"
            )
        
        # Check if previous tools in sequence were called
        required_previous = self.required_sequence[:expected_position]
        
        # Find the most recent call to each required previous tool
        last_call_positions: Dict[str, int] = {}
        for i, call in enumerate(session_calls):
            if call['tool_name'] in required_previous:
                last_call_positions[call['tool_name']] = i
        
        # Verify all required previous tools were called
        missing_tools = [t for t in required_previous if t not in last_call_positions]
        
        if missing_tools:
            return RuleEvaluation(
                self.name,
                "sequence",
                False,
                f"Missing prerequisite calls: {missing_tools}. Required sequence: {self.required_sequence}"
            )
        
        # Verify the order is correct (most recent previous tool should be the one just before current)
        expected_previous = self.required_sequence[expected_position - 1]
        if last_call_positions:
            most_recent_previous = max(last_call_positions.items(), key=lambda x: x[1])
            if most_recent_previous[0] != expected_previous:
                return RuleEvaluation(
                    self.name,
                    "sequence",
                    False,
                    f"Incorrect sequence. Expected {expected_previous} before {tool_name}, but got {most_recent_previous[0]}"
                )
        
        return RuleEvaluation(
            self.name,
            "sequence",
            True,
            f"Sequence valid: {required_previous} -> {tool_name}"
        )


class RuleEngine:
    """Main rule engine that coordinates evaluation of all rules"""
    
    def __init__(self):
        self._rules: List[BaseRule] = []
        self._session_states: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
    
    def add_rule(self, rule: BaseRule):
        """Add a rule to the engine"""
        self._rules.append(rule)
    
    def remove_rule(self, rule_name: str):
        """Remove a rule by name"""
        self._rules = [r for r in self._rules if r.name != rule_name]
    
    def get_rule(self, rule_name: str) -> Optional[BaseRule]:
        """Get a rule by name"""
        for rule in self._rules:
            if rule.name == rule_name:
                return rule
        return None
    
    def evaluate_all(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any]
    ) -> List[RuleEvaluation]:
        """Evaluate all rules against a tool call"""
        evaluations = []
        
        # Get or create session state
        with self._lock:
            if agent_id not in self._session_states:
                self._session_states[agent_id] = {
                    'call_history': [],
                    'start_time': datetime.utcnow()
                }
            session_state = self._session_states[agent_id]
        
        # Evaluate each rule
        for rule in self._rules:
            try:
                evaluation = rule.evaluate(agent_id, tool_name, parameters, session_state)
                evaluations.append(evaluation)
            except Exception as e:
                evaluations.append(RuleEvaluation(
                    rule.name,
                    type(rule).__name__,
                    False,
                    f"Rule evaluation error: {str(e)}"
                ))
        
        # Update session state with this call
        with self._lock:
            session_state['call_history'].append({
                'tool_name': tool_name,
                'timestamp': datetime.utcnow().isoformat(),
                'parameters': parameters
            })
            # Keep last 1000 calls in session history
            if len(session_state['call_history']) > 1000:
                session_state['call_history'] = session_state['call_history'][-1000:]
        
        return evaluations
    
    def clear_session(self, agent_id: str):
        """Clear session state for an agent"""
        with self._lock:
            if agent_id in self._session_states:
                del self._session_states[agent_id]
    
    def get_all_rules(self) -> List[BaseRule]:
        """Get all registered rules"""
        return self._rules.copy()
