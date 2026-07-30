"""Real-time Dashboard for Agent WAF monitoring"""

import threading
import time
from typing import Dict, Any, List, Optional, Callable
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
from urllib.parse import urlparse, parse_qs

from .logger import WAFLogger, Disposition, ToolCallLog


class DashboardData:
    """Holds dashboard data and manages real-time updates"""
    
    def __init__(self, logger: WAFLogger):
        self.logger = logger
        self._subscribers: List[Callable[[Dict[str, Any]], None]] = []
        self._lock = threading.Lock()
        self._latest_data: Dict[str, Any] = {}
    
    def add_subscriber(self, callback: Callable[[Dict[str, Any]], None]):
        """Add a subscriber for real-time updates"""
        self._subscribers.append(callback)
    
    def remove_subscriber(self, callback: Callable[[Dict[str, Any]], None]):
        """Remove a subscriber"""
        if callback in self._subscribers:
            self._subscribers.remove(callback)
    
    def _notify_subscribers(self, data: Dict[str, Any]):
        """Notify all subscribers of data update"""
        for subscriber in self._subscribers:
            try:
                subscriber(data)
            except Exception:
                pass
    
    def get_current_data(self) -> Dict[str, Any]:
        """Get current dashboard data"""
        stats = self.logger.get_stats()
        recent_logs = self.logger.get_logs(limit=50)
        
        # Get rule status from logger's parent (if available)
        rules_status = []
        
        data = {
            'timestamp': time.time(),
            'stats': stats,
            'recent_calls': [log.to_dict() for log in recent_logs],
            'rules': rules_status
        }
        
        self._latest_data = data
        return data
    
    def refresh(self) -> Dict[str, Any]:
        """Refresh data and notify subscribers"""
        data = self.get_current_data()
        with self._lock:
            self._notify_subscribers(data)
        return data


# Global dashboard data instance (will be set by Dashboard)
_dashboard_data: Optional[DashboardData] = None


class DashboardHTTPHandler(BaseHTTPRequestHandler):
    """HTTP request handler for dashboard API"""
    
    def log_message(self, format, *args):
        """Suppress default logging"""
        pass
    
    def _send_json_response(self, data: Dict[str, Any], status: int = 200):
        """Send JSON response"""
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def do_GET(self):
        """Handle GET requests"""
        global _dashboard_data
        
        if _dashboard_data is None:
            self._send_json_response({'error': 'Dashboard not initialized'}, 500)
            return
        
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        
        if path == '/api/stats':
            data = _dashboard_data.get_current_data()
            self._send_json_response(data)
        
        elif path == '/api/logs':
            limit = int(query.get('limit', [100])[0])
            logs = _dashboard_data.logger.get_logs(limit=limit)
            self._send_json_response({
                'logs': [log.to_dict() for log in logs]
            })
        
        elif path == '/api/blocked':
            limit = int(query.get('limit', [50])[0])
            logs = _dashboard_data.logger.get_logs(
                disposition=Disposition.BLOCKED,
                limit=limit
            )
            self._send_json_response({
                'blocked_calls': [log.to_dict() for log in logs]
            })
        
        elif path == '/api/health':
            self._send_json_response({'status': 'healthy'})
        
        elif path == '/' or path == '/dashboard':
            # Serve the dashboard HTML
            self._send_html_response()
        
        else:
            self._send_json_response({'error': 'Not found'}, 404)
    
    def do_OPTIONS(self):
        """Handle CORS preflight"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
    def _send_html_response(self):
        """Serve the dashboard HTML page"""
        html = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent WAF Dashboard</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #1a1a2e; color: #eee; }
        .container { max-width: 1400px; margin: 0 auto; padding: 20px; }
        h1 { text-align: center; margin-bottom: 30px; color: #00d9ff; }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin-bottom: 30px; }
        .stat-card { background: #16213e; border-radius: 10px; padding: 20px; text-align: center; }
        .stat-value { font-size: 2.5em; font-weight: bold; margin: 10px 0; }
        .stat-label { color: #888; font-size: 0.9em; }
        .stat-card.allowed .stat-value { color: #00ff88; }
        .stat-card.blocked .stat-value { color: #ff4757; }
        .stat-card.shadow .stat-value { color: #ffa502; }
        .stat-card.total .stat-value { color: #00d9ff; }
        .section { background: #16213e; border-radius: 10px; padding: 20px; margin-bottom: 20px; }
        .section h2 { margin-bottom: 15px; color: #00d9ff; font-size: 1.2em; }
        table { width: 100%; border-collapse: collapse; }
        th, td { padding: 12px; text-align: left; border-bottom: 1px solid #2a2a4a; }
        th { color: #888; font-weight: normal; font-size: 0.9em; }
        .status-allowed { color: #00ff88; }
        .status-blocked { color: #ff4757; }
        .status-shadow { color: #ffa502; }
        .tool-tag { background: #0f3460; padding: 4px 8px; border-radius: 4px; font-size: 0.85em; }
        .refresh-indicator { position: fixed; top: 20px; right: 20px; background: #16213e; padding: 10px 15px; border-radius: 8px; font-size: 0.85em; }
        .pulse { animation: pulse 2s infinite; }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.5; } }
        .chart-container { height: 200px; display: flex; align-items: flex-end; gap: 10px; padding: 20px 0; }
        .chart-bar { flex: 1; background: linear-gradient(to top, #0f3460, #00d9ff); border-radius: 4px 4px 0 0; min-height: 10px; transition: height 0.3s; position: relative; }
        .chart-bar:hover::after { content: attr(data-value); position: absolute; top: -25px; left: 50%; transform: translateX(-50%); background: #000; padding: 4px 8px; border-radius: 4px; font-size: 0.8em; white-space: nowrap; }
        .block-reason { max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #ff6b6b; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🛡️ Agent WAF Dashboard</h1>
        
        <div class="refresh-indicator pulse">Auto-refreshing every 2s</div>
        
        <div class="stats-grid">
            <div class="stat-card total">
                <div class="stat-label">Total Calls</div>
                <div class="stat-value" id="total-calls">0</div>
            </div>
            <div class="stat-card allowed">
                <div class="stat-label">Allowed</div>
                <div class="stat-value" id="allowed-calls">0</div>
            </div>
            <div class="stat-card blocked">
                <div class="stat-label">Blocked</div>
                <div class="stat-value" id="blocked-calls">0</div>
            </div>
            <div class="stat-card shadow">
                <div class="stat-label">Shadow Blocked</div>
                <div class="stat-value" id="shadow-calls">0</div>
            </div>
        </div>
        
        <div class="section">
            <h2>📊 Calls by Tool</h2>
            <div class="chart-container" id="tool-chart"></div>
        </div>
        
        <div class="section">
            <h2>🚫 Block Reasons</h2>
            <div class="chart-container" id="block-chart"></div>
        </div>
        
        <div class="section">
            <h2>📋 Recent Tool Calls</h2>
            <table>
                <thead>
                    <tr>
                        <th>Time</th>
                        <th>Agent</th>
                        <th>Tool</th>
                        <th>Status</th>
                        <th>Block Reason</th>
                    </tr>
                </thead>
                <tbody id="recent-calls">
                </tbody>
            </table>
        </div>
    </div>
    
    <script>
        async function fetchDashboardData() {
            try {
                const response = await fetch('/api/stats');
                const data = await response.json();
                updateDashboard(data);
            } catch (error) {
                console.error('Failed to fetch dashboard data:', error);
            }
        }
        
        function updateDashboard(data) {
            // Update stats
            document.getElementById('total-calls').textContent = data.stats.total_calls;
            document.getElementById('allowed-calls').textContent = data.stats.allowed;
            document.getElementById('blocked-calls').textContent = data.stats.blocked;
            document.getElementById('shadow-calls').textContent = data.stats.shadow_blocked;
            
            // Update tool chart
            const toolChart = document.getElementById('tool-chart');
            toolChart.innerHTML = '';
            const tools = data.stats.by_tool || {};
            const maxToolCalls = Math.max(...Object.values(tools), 1);
            for (const [tool, count] of Object.entries(tools)) {
                const bar = document.createElement('div');
                bar.className = 'chart-bar';
                bar.style.height = (count / maxToolCalls * 150 + 10) + 'px';
                bar.setAttribute('data-value', `${tool}: ${count}`);
                bar.title = tool;
                toolChart.appendChild(bar);
            }
            
            // Update block reasons chart
            const blockChart = document.getElementById('block-chart');
            blockChart.innerHTML = '';
            const blocks = data.stats.block_reasons || {};
            const maxBlocks = Math.max(...Object.values(blocks), 1);
            for (const [reason, count] of Object.entries(blocks)) {
                const bar = document.createElement('div');
                bar.className = 'chart-bar';
                bar.style.height = (count / maxBlocks * 150 + 10) + 'px';
                bar.style.background = 'linear-gradient(to top, #4a0000, #ff4757)';
                bar.setAttribute('data-value', `${reason}: ${count}`);
                bar.title = reason;
                blockChart.appendChild(bar);
            }
            
            // Update recent calls table
            const tbody = document.getElementById('recent-calls');
            tbody.innerHTML = '';
            const recentCalls = data.recent_calls || [];
            recentCalls.slice(-20).reverse().forEach(call => {
                const row = document.createElement('tr');
                const time = new Date(call.timestamp).toLocaleTimeString();
                const statusClass = call.disposition === 'ALLOWED' ? 'status-allowed' : 
                                   call.disposition === 'BLOCKED' ? 'status-blocked' : 'status-shadow';
                row.innerHTML = `
                    <td>${time}</td>
                    <td>${call.agent_id}</td>
                    <td><span class="tool-tag">${call.tool_name}</span></td>
                    <td class="${statusClass}">${call.disposition}</td>
                    <td class="block-reason">${call.blocking_rule || '-'}</td>
                `;
                tbody.appendChild(row);
            });
        }
        
        // Initial load and auto-refresh
        fetchDashboardData();
        setInterval(fetchDashboardData, 2000);
    </script>
</body>
</html>"""
        
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(html.encode())


class Dashboard:
    """Main Dashboard class that coordinates data and HTTP server"""
    
    def __init__(self, logger: WAFLogger, port: int = 8080):
        self.logger = logger
        self.port = port
        self.data = DashboardData(logger)
        self._server: Optional[HTTPServer] = None
        self._server_thread: Optional[threading.Thread] = None
        self._running = False
        
        # Set global reference for HTTP handler
        global _dashboard_data
        _dashboard_data = self.data
        
        # Subscribe to logger updates
        self.logger.add_listener(lambda log: self.data.refresh())
    
    def start(self, blocking: bool = False):
        """Start the dashboard HTTP server"""
        if self._running:
            return
        
        self._server = HTTPServer(('0.0.0.0', self.port), DashboardHTTPHandler)
        self._running = True
        
        if blocking:
            self._server.serve_forever()
        else:
            self._server_thread = threading.Thread(target=self._server.serve_forever)
            self._server_thread.daemon = True
            self._server_thread.start()
    
    def stop(self):
        """Stop the dashboard HTTP server"""
        if self._server:
            self._server.shutdown()
            self._running = False
            if self._server_thread:
                self._server_thread.join(timeout=5)
    
    def is_running(self) -> bool:
        """Check if dashboard is running"""
        return self._running
    
    def get_url(self) -> str:
        """Get the dashboard URL"""
        return f"http://localhost:{self.port}"
