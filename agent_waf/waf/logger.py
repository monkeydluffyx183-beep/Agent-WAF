"""WAF Logger - Comprehensive logging and audit trail for tool invocations"""

import json
import threading
from datetime import datetime
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from enum import Enum


class Disposition(Enum):
    ALLOWED = "ALLOWED"
    BLOCKED = "BLOCKED"
    SHADOW_BLOCKED = "SHADOW_BLOCKED"  # Would be blocked in shadow mode


@dataclass
class ToolCallLog:
    """Represents a logged tool call"""
    timestamp: str
    agent_id: str
    tool_name: str
    parameters_sanitized: Dict[str, Any]
    rule_evaluations: List[Dict[str, Any]]
    disposition: str
    blocking_rule: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'timestamp': self.timestamp,
            'agent_id': self.agent_id,
            'tool_name': self.tool_name,
            'parameters_sanitized': self.parameters_sanitized,
            'rule_evaluations': self.rule_evaluations,
            'disposition': self.disposition,
            'blocking_rule': self.blocking_rule
        }


class WAFLogger:
    """Thread-safe logger for WAF tool call auditing"""
    
    def __init__(self, max_logs: int = 10000):
        self._logs: List[ToolCallLog] = []
        self._lock = threading.Lock()
        self._max_logs = max_logs
        self._listeners: List[callable] = []
        
    def log_call(
        self,
        agent_id: str,
        tool_name: str,
        parameters: Dict[str, Any],
        rule_evaluations: List[Dict[str, Any]],
        disposition: Disposition,
        blocking_rule: Optional[str] = None
    ) -> ToolCallLog:
        """Log a tool call with all relevant information"""
        # Sanitize parameters (remove sensitive data)
        sanitized_params = self._sanitize_parameters(parameters)
        
        log_entry = ToolCallLog(
            timestamp=datetime.utcnow().isoformat(),
            agent_id=agent_id,
            tool_name=tool_name,
            parameters_sanitized=sanitized_params,
            rule_evaluations=rule_evaluations,
            disposition=disposition.value,
            blocking_rule=blocking_rule
        )
        
        with self._lock:
            self._logs.append(log_entry)
            # Trim old logs if exceeding max
            if len(self._logs) > self._max_logs:
                self._logs = self._logs[-self._max_logs:]
        
        # Notify listeners (for real-time dashboard)
        self._notify_listeners(log_entry)
        
        return log_entry
    
    def _sanitize_parameters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Remove or mask sensitive data from parameters"""
        sensitive_keys = {'password', 'secret', 'token', 'api_key', 'authorization'}
        sanitized = {}
        
        for key, value in params.items():
            if key.lower() in sensitive_keys:
                sanitized[key] = "***REDACTED***"
            elif isinstance(value, dict):
                sanitized[key] = self._sanitize_parameters(value)
            elif isinstance(value, list):
                sanitized[key] = [
                    self._sanitize_parameters(v) if isinstance(v, dict) else v
                    for v in value
                ]
            else:
                sanitized[key] = value
        
        return sanitized
    
    def _notify_listeners(self, log_entry: ToolCallLog):
        """Notify all registered listeners of new log entry"""
        for listener in self._listeners:
            try:
                listener(log_entry)
            except Exception:
                pass  # Don't let listener errors break logging
    
    def add_listener(self, callback: callable):
        """Add a listener for real-time updates"""
        self._listeners.append(callback)
    
    def remove_listener(self, callback: callable):
        """Remove a listener"""
        if callback in self._listeners:
            self._listeners.remove(callback)
    
    def get_logs(
        self,
        agent_id: Optional[str] = None,
        tool_name: Optional[str] = None,
        disposition: Optional[Disposition] = None,
        limit: int = 100
    ) -> List[ToolCallLog]:
        """Retrieve logs with optional filtering"""
        with self._lock:
            filtered = self._logs.copy()
        
        if agent_id:
            filtered = [log for log in filtered if log.agent_id == agent_id]
        if tool_name:
            filtered = [log for log in filtered if log.tool_name == tool_name]
        if disposition:
            filtered = [log for log in filtered if log.disposition == disposition.value]
        
        return filtered[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get aggregate statistics"""
        with self._lock:
            logs = self._logs.copy()
        
        total = len(logs)
        allowed = sum(1 for log in logs if log.disposition == Disposition.ALLOWED.value)
        blocked = sum(1 for log in logs if log.disposition == Disposition.BLOCKED.value)
        shadow_blocked = sum(1 for log in logs if log.disposition == Disposition.SHADOW_BLOCKED.value)
        
        # Count by tool
        tool_counts: Dict[str, int] = {}
        for log in logs:
            tool_counts[log.tool_name] = tool_counts.get(log.tool_name, 0) + 1
        
        # Count blocks by rule
        block_reasons: Dict[str, int] = {}
        for log in logs:
            if log.blocking_rule:
                block_reasons[log.blocking_rule] = block_reasons.get(log.blocking_rule, 0) + 1
        
        return {
            'total_calls': total,
            'allowed': allowed,
            'blocked': blocked,
            'shadow_blocked': shadow_blocked,
            'by_tool': tool_counts,
            'block_reasons': block_reasons
        }
    
    def export_logs(self, format: str = 'json') -> str:
        """Export logs in specified format"""
        with self._lock:
            logs = [log.to_dict() for log in self._logs]
        
        if format == 'json':
            return json.dumps(logs, indent=2)
        elif format == 'csv':
            if not logs:
                return ""
            headers = list(logs[0].keys())
            lines = [','.join(headers)]
            for log in logs:
                line = ','.join(str(log.get(h, '')) for h in headers)
                lines.append(line)
            return '\n'.join(lines)
        else:
            raise ValueError(f"Unsupported format: {format}")
