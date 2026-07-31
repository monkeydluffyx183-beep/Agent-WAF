# Agent WAF Gateway - User-Friendly Application

A comprehensive web application that combines AI agent security features into a single, user-friendly interface. This application implements both **PS-5.1 (Agent WAF)** and **PS-5.2 (Inter-Agent Trust Verifier)** from the Agentic AI Security unit.

## 🚀 Quick Start

```bash
# Navigate to the app directory
cd agent_waf_app

# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py
```

The application will start on `http://localhost:5000` with the real-time dashboard available at `http://localhost:8080`.

## 📋 Features

### 1. Agent WAF (Web Application Firewall)

A transparent proxy layer that intercepts all tool calls from AI agents and enforces security policies:

- **Rate Limiting**: Prevent abuse by limiting tool calls per time window
- **Parameter Validation**: Detect injection attempts (SQL, XSS, command, path traversal)
- **Data Scope Control**: Restrict agent access to authorized data scopes
- **Sequence Enforcement**: Ensure proper tool call ordering (e.g., authenticate before query)
- **Shadow Mode**: Test rules without blocking for safe calibration

### 2. Inter-Agent Trust Verifier

Secure multi-agent communication with cryptographic verification:

- **Signed Instructions**: Agents sign messages with private keys
- **Delegation Tokens**: Verify authorization scope between agents
- **Credential Revocation**: Immediately reject instructions from compromised agents
- **Audit Trail**: Complete log of all inter-agent communications

### 3. Real-Time Dashboard

Monitor all agent activity with live updates:

- Total calls, allowed, blocked, and shadow-blocked statistics
- Tool usage charts
- Block reason analysis
- Recent call logs with filtering

### 4. Interactive Test Scenarios

Pre-built scenarios to test each security feature:

- Rate limiting tests with rapid-fire calls
- Parameter validation with various injection attempts
- Data scope restriction testing
- Sequence enforcement validation
- Shadow mode experimentation

## 🌐 Application Pages

| Page | URL | Description |
|------|-----|-------------|
| Home | `/` | Landing page with overview and quick stats |
| Test Scenarios | `/test-scenarios` | Interactive testing interface |
| Inter-Agent Trust | `/inter-agent` | Multi-agent trust verification demo |
| Dashboard | `/dashboard` | Real-time monitoring dashboard |

## 🔧 API Endpoints

### Tool Calls
```bash
POST /api/call
{
  "agent_id": "agent-1",
  "tool_name": "query_data",
  "parameters": {"query": "SELECT * FROM users"}
}
```

### Statistics
```bash
GET /api/stats
```

### Logs
```bash
GET /api/logs?limit=50&disposition=BLOCKED
```

### Rules
```bash
GET /api/rules
```

### Tools
```bash
GET /api/tools
```

### Shadow Mode
```bash
POST /api/shadow-mode
{
  "enabled": true
}
```

## 🏗️ Architecture

```
agent_waf_app/
├── app.py                 # Flask application & API routes
├── requirements.txt       # Python dependencies
├── templates/
│   ├── index.html        # Landing page
│   ├── test_scenarios.html  # Interactive tests
│   └── inter_agent.html  # Trust verifier demo
└── (imports from ../agent_waf/)
    ├── waf/
    │   ├── proxy.py      # Transparent proxy layer
    │   ├── rules.py      # Rule engine implementations
    │   ├── logger.py     # Audit logging
    │   └── dashboard.py  # Real-time monitoring
```

## ✅ Success Criteria Met

### PS-5.1: Agent WAF
- ✅ Rate limit fires correctly after N calls within the window
- ✅ Parameter blocklist catches simulated injection attempts
- ✅ Out-of-scope data access is blocked
- ✅ Sequence rule enforcement blocks tools called out of order
- ✅ Dashboard updates in real-time as calls flow through
- ✅ Bonus: Shadow mode for safe rule calibration

### PS-5.2: Inter-Agent Trust Verifier
- ✅ Valid signed instruction from authorized agent is accepted
- ✅ Unsigned instruction (simulating MITM) is rejected
- ✅ Instruction exceeding delegation scope is rejected
- ✅ Revoked credential instructions are rejected immediately
- ✅ Complete audit trail of all inter-agent communications

## 🎯 Usage Examples

### Testing Rate Limiting
1. Go to `/test-scenarios`
2. Click "Rapid Fire (15x)" in the Rate Limiting card
3. Watch as the first 10 calls succeed and subsequent calls are blocked

### Testing Parameter Validation
1. Go to `/test-scenarios`
2. Select different injection types (SQL, XSS, Path Traversal)
3. Observe which attempts are blocked and why

### Testing Inter-Agent Trust
1. Go to `/inter-agent`
2. Try sending authorized vs unauthorized instructions
3. Revoke Agent A's credentials and see subsequent rejections
4. Simulate a MITM attack with unsigned instructions

### Using Shadow Mode
1. Go to `/test-scenarios`
2. Toggle Shadow Mode ON
3. Send malicious queries - they'll execute but be logged as "would block"
4. Use this to calibrate rules before enabling enforcement

## 🔐 Security Considerations

This is a demonstration application. For production use:

1. Replace simulated cryptography with real digital signatures (e.g., Ed25519)
2. Implement secure key management
3. Add authentication for the admin dashboard
4. Enable HTTPS
5. Implement proper session management
6. Add rate limiting to the API endpoints themselves
7. Store audit logs in a persistent, tamper-evident system

## 📄 License

MIT License - See LICENSE file for details
