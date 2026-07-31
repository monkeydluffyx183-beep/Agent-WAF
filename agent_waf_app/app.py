"""
Agent WAF Gateway - Unified User-Friendly Application

A comprehensive web application that combines:
- Agent WAF (Web Application Firewall) for tool call inspection
- Inter-Agent Trust Verifier for multi-agent security
- Real-time dashboard and monitoring
- Interactive testing interface
"""

import os
import sys
import threading
import time
from flask import Flask, render_template, request, jsonify, redirect, url_for
from werkzeug.serving import run_simple

# Add parent directory to path to import waf modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_waf.waf.rules import (
    RuleEngine, RateLimitRule, ParameterValidationRule, 
    DataScopeRule, SequenceRule
)
from agent_waf.waf.logger import WAFLogger, Disposition
from agent_waf.waf.proxy import AgentWAFProxy, ToolWrapper
from agent_waf.waf.dashboard import Dashboard


# ============================================================================
# FLASK APPLICATION
# ============================================================================

app = Flask(__name__)
app.config['SECRET_KEY'] = 'agent-waf-secret-key-change-in-production'

# Global instances
rule_engine = None
logger = None
proxy = None
dashboard = None
tools_initialized = False


def initialize_waf():
    """Initialize WAF components"""
    global rule_engine, logger, proxy, dashboard, tools_initialized
    
    if tools_initialized:
        return
    
    # Initialize logger
    logger = WAFLogger(max_logs=10000)
    
    # Initialize rule engine with default rules
    rule_engine = RuleEngine()
    
    # Add rate limit rule (max 10 calls per minute to query_data)
    rule_engine.add_rule(RateLimitRule(
        name="rate_limit_query_data",
        tool_name="query_data",
        max_calls=10,
        window_seconds=60
    ))
    
    # Add parameter validation rule
    rule_engine.add_rule(ParameterValidationRule(
        name="parameter_validation",
        blocklist_patterns=[
            r';\s*rm\s+-rf',
            r'<script[^>]*>',
            r'\.\./\.\.',
            r'UNION\s+SELECT',
            r'OR\s+1\s*=\s*1',
        ],
        max_param_size=5000
    ))
    
    # Add data scope rule
    rule_engine.add_rule(DataScopeRule(
        name="data_scope_restriction",
        allowed_scopes={
            "agent-1": ["/data/public", "/data/reports"],
            "agent-2": ["/data/public", "/data/analytics"],
            "admin-agent": ["/data/public", "/data/admin", "/data/system"]
        }
    ))
    
    # Add sequence rule
    rule_engine.add_rule(SequenceRule(
        name="sequence_authentication",
        required_sequence=["authenticate", "query_data", "export_data"]
    ))
    
    # Initialize proxy
    proxy = AgentWAFProxy(
        rule_engine=rule_engine,
        logger=logger,
        shadow_mode=False
    )
    
    # Register sample tools
    def authenticate(username, password):
        """Sample authentication tool"""
        return {"status": "authenticated", "user": username}
    
    def query_data(query, scope="/data/public"):
        """Sample data query tool"""
        return {"results": f"Data from {scope} matching: {query[:50]}"}
    
    def export_data(format="csv", destination="/exports"):
        """Sample data export tool"""
        return {"status": "exported", "format": format, "destination": destination}
    
    def execute_command(command):
        """Sample command execution tool (dangerous!)"""
        return {"output": f"Would execute: {command}"}
    
    def send_email(recipient, subject, body):
        """Sample email tool"""
        return {"status": "sent", "recipient": recipient}
    
    # Register all tools
    proxy.register_tool("authenticate", authenticate)
    proxy.register_tool("query_data", query_data)
    proxy.register_tool("export_data", export_data)
    proxy.register_tool("execute_command", execute_command)
    proxy.register_tool("send_email", send_email)
    
    # Initialize dashboard
    dashboard = Dashboard(logger, port=8080)
    dashboard.start(blocking=False)
    
    tools_initialized = True
    print("✓ WAF initialized successfully")
    print(f"✓ Dashboard available at: {dashboard.get_url()}")


def get_tool_wrapper(agent_id="agent-1"):
    """Get a tool wrapper for a specific agent"""
    if not tools_initialized:
        initialize_waf()
    return ToolWrapper(proxy, agent_id)


# ============================================================================
# ROUTES
# ============================================================================

@app.route('/')
def index():
    """Main landing page"""
    if not tools_initialized:
        initialize_waf()
    return render_template('index.html')


@app.route('/dashboard')
def dashboard_view():
    """Redirect to dashboard"""
    if not tools_initialized:
        initialize_waf()
    return redirect(f"{dashboard.get_url()}")


@app.route('/api/tools')
def list_tools():
    """List all registered tools"""
    if not tools_initialized:
        initialize_waf()
    tools = proxy.get_registered_tools()
    return jsonify({'tools': tools})


@app.route('/api/rules')
def list_rules():
    """List all active rules"""
    if not tools_initialized:
        initialize_waf()
    rules = []
    for rule in rule_engine.get_all_rules():
        rules.append({
            'name': rule.name,
            'type': type(rule).__name__,
            'enabled': rule.enabled
        })
    return jsonify({'rules': rules})


@app.route('/api/call', methods=['POST'])
def call_tool():
    """Call a tool through the WAF"""
    if not tools_initialized:
        initialize_waf()
    
    data = request.json
    agent_id = data.get('agent_id', 'agent-1')
    tool_name = data.get('tool_name')
    parameters = data.get('parameters', {})
    
    if not tool_name:
        return jsonify({'error': 'tool_name is required'}), 400
    
    wrapper = get_tool_wrapper(agent_id)
    
    try:
        result = wrapper.call(tool_name, **parameters)
        
        return jsonify({
            'success': result.allowed,
            'allowed': result.allowed,
            'result': result.result,
            'block_reason': result.block_reason,
            'rule_evaluations': [
                {
                    'rule_name': e.rule_name,
                    'rule_type': e.rule_type,
                    'passed': e.passed,
                    'message': e.message
                }
                for e in result.rule_evaluations
            ]
        })
    except PermissionError as e:
        return jsonify({
            'success': False,
            'allowed': False,
            'block_reason': str(e)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/logs')
def get_logs():
    """Get recent logs"""
    if not tools_initialized:
        initialize_waf()
    
    limit = request.args.get('limit', 50, type=int)
    disposition = request.args.get('disposition')
    agent_id = request.args.get('agent_id')
    tool_name = request.args.get('tool_name')
    
    disp_filter = None
    if disposition:
        try:
            disp_filter = Disposition(disposition)
        except ValueError:
            pass
    
    logs = logger.get_logs(
        limit=limit,
        disposition=disp_filter,
        agent_id=agent_id,
        tool_name=tool_name
    )
    
    return jsonify({
        'logs': [log.to_dict() for log in logs]
    })


@app.route('/api/stats')
def get_stats():
    """Get WAF statistics"""
    if not tools_initialized:
        initialize_waf()
    
    stats = logger.get_stats()
    return jsonify(stats)


@app.route('/api/shadow-mode', methods=['POST'])
def toggle_shadow_mode():
    """Toggle shadow mode"""
    if not tools_initialized:
        initialize_waf()
    
    data = request.json
    enabled = data.get('enabled', True)
    proxy.set_shadow_mode(enabled)
    
    return jsonify({
        'shadow_mode': proxy.is_shadow_mode(),
        'message': f"Shadow mode {'enabled' if enabled else 'disabled'}"
    })


@app.route('/test-scenarios')
def test_scenarios():
    """Interactive test scenarios page"""
    if not tools_initialized:
        initialize_waf()
    return render_template('test_scenarios.html')


@app.route('/inter-agent')
def inter_agent_trust():
    """Inter-agent trust verifier demo page"""
    return render_template('inter_agent.html')


# ============================================================================
# MAIN
# ============================================================================

def run_app(host='0.0.0.0', port=5000, debug=False):
    """Run the Flask application"""
    initialize_waf()
    
    print("\n" + "="*60)
    print("🛡️  Agent WAF Gateway - User-Friendly Application")
    print("="*60)
    print(f"\n📊 Main Application: http://localhost:{port}")
    print(f"📈 Real-time Dashboard: {dashboard.get_url()}")
    print(f"🧪 Test Scenarios: http://localhost:{port}/test-scenarios")
    print(f"🔐 Inter-Agent Trust: http://localhost:{port}/inter-agent")
    print("\nPress Ctrl+C to stop\n")
    
    app.run(host=host, port=port, debug=debug, threaded=True)


if __name__ == '__main__':
    run_app(debug=True)
