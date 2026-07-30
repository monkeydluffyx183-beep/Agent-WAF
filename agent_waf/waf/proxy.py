"""Agent WAF Proxy - Transparent proxy layer between agent and tools"""

import threading
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass

from .rules import RuleEngine, RuleEvaluation
from .logger import WAFLogger, Disposition


@dataclass
class ToolCallResult:
    """Result of a tool call through the WAF"""
    allowed: bool
    result: Optional[Any] = None
    block_reason: Optional[str] = None
    rule_evaluations: List[RuleEvaluation] = None
    
    def __post_init__(self):
        if self.rule_evaluations is None:
            self.rule_evaluations = []


class AgentWAFProxy:
    """
    Transparent proxy that intercepts all tool calls from an agent,
    evaluates them against rules, and logs the results.
    """
    
    def __init__(
        self,
        rule_engine: RuleEngine,
        logger: WAFLogger,
        shadow_mode: bool = False
    ):
        self.rule_engine = rule_engine
        self.logger = logger
        self.shadow_mode = shadow_mode
        self._tool_registry: Dict[str, Callable] = {}
        self._lock = threading.Lock()
    
    def register_tool(self, name: str, func: Callable):
        """Register a tool function that can be called through the proxy"""
        with self._lock:
            self._tool_registry[name] = func
    
    def unregister_tool(self, name: str):
        """Unregister a tool"""
        with self._lock:
            if name in self._tool_registry:
                del self._tool_registry[name]
    
    def call_tool(
        self,
        agent_id: str,
        tool_name: str,
        **parameters
    ) -> ToolCallResult:
        """
        Intercept a tool call, evaluate rules, and either allow or block it.
        
        Args:
            agent_id: ID of the agent making the call
            tool_name: Name of the tool being called
            **parameters: Parameters to pass to the tool
            
        Returns:
            ToolCallResult with outcome and optional result
        """
        # Check if tool exists
        with self._lock:
            tool_func = self._tool_registry.get(tool_name)
        
        if tool_func is None:
            return ToolCallResult(
                allowed=False,
                block_reason=f"Unknown tool: {tool_name}"
            )
        
        # Evaluate all rules
        rule_evaluations = self.rule_engine.evaluate_all(
            agent_id=agent_id,
            tool_name=tool_name,
            parameters=parameters
        )
        
        # Determine if any rule failed
        failed_rules = [e for e in rule_evaluations if not e.passed]
        
        if failed_rules:
            # In shadow mode, log but don't block
            if self.shadow_mode:
                disposition = Disposition.SHADOW_BLOCKED
                blocking_rule = failed_rules[0].rule_name
                # Still execute the tool in shadow mode
                try:
                    result = tool_func(**parameters)
                    execution_result = result
                except Exception as e:
                    execution_result = None
                    block_reason = f"Tool execution error: {str(e)} (shadow mode)"
            else:
                disposition = Disposition.BLOCKED
                blocking_rule = failed_rules[0].rule_name
                execution_result = None
        else:
            disposition = Disposition.ALLOWED
            blocking_rule = None
            # Execute the tool
            try:
                result = tool_func(**parameters)
                execution_result = result
            except Exception as e:
                execution_result = None
        
        # Log the call
        self.logger.log_call(
            agent_id=agent_id,
            tool_name=tool_name,
            parameters=parameters,
            rule_evaluations=[
                {
                    'rule_name': e.rule_name,
                    'rule_type': e.rule_type,
                    'passed': e.passed,
                    'message': e.message
                }
                for e in rule_evaluations
            ],
            disposition=disposition,
            blocking_rule=blocking_rule if not failed_rules or not self.shadow_mode else blocking_rule
        )
        
        # Return result
        if failed_rules and not self.shadow_mode:
            return ToolCallResult(
                allowed=False,
                block_reason=f"Blocked by rule: {failed_rules[0].rule_name} - {failed_rules[0].message}",
                rule_evaluations=rule_evaluations
            )
        
        return ToolCallResult(
            allowed=True,
            result=execution_result,
            rule_evaluations=rule_evaluations
        )
    
    def set_shadow_mode(self, enabled: bool):
        """Enable or disable shadow mode"""
        self.shadow_mode = enabled
    
    def is_shadow_mode(self) -> bool:
        """Check if shadow mode is enabled"""
        return self.shadow_mode
    
    def get_registered_tools(self) -> List[str]:
        """Get list of registered tool names"""
        with self._lock:
            return list(self._tool_registry.keys())


class ToolWrapper:
    """
    Wrapper class that makes tools appear as regular functions
    but routes calls through the WAF proxy.
    """
    
    def __init__(self, proxy: AgentWAFProxy, agent_id: str):
        self.proxy = proxy
        self.agent_id = agent_id
        self._wrapped_tools: Dict[str, Callable] = {}
    
    def wrap(self, tool_name: str) -> Callable:
        """
        Create a wrapped version of a tool that routes through the WAF.
        
        Usage:
            wrapper = ToolWrapper(proxy, "agent-1")
            safe_query_data = wrapper.wrap("query_data")
            result = safe_query_data(query="SELECT * FROM users")
        """
        def wrapped_tool(**kwargs):
            result = self.proxy.call_tool(
                agent_id=self.agent_id,
                tool_name=tool_name,
                **kwargs
            )
            
            if not result.allowed:
                raise PermissionError(result.block_reason)
            
            return result.result
        
        self._wrapped_tools[tool_name] = wrapped_tool
        return wrapped_tool
    
    def call(self, tool_name: str, **kwargs) -> ToolCallResult:
        """
        Call a tool through the WAF without raising exceptions.
        
        Usage:
            result = wrapper.call("query_data", query="SELECT * FROM users")
            if result.allowed:
                process(result.result)
            else:
                log(result.block_reason)
        """
        return self.proxy.call_tool(
            agent_id=self.agent_id,
            tool_name=tool_name,
            **kwargs
        )
