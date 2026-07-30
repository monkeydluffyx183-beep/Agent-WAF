"""Sample Agent for testing the Agent WAF"""


def query_database(query: str, database: str = "main") -> dict:
    """Simulated database query tool"""
    return {
        "status": "success",
        "query": query,
        "database": database,
        "results": [{"id": 1, "data": "sample result"}]
    }


def send_email(recipient: str, subject: str, body: str) -> dict:
    """Simulated email sending tool"""
    return {
        "status": "sent",
        "recipient": recipient,
        "subject": subject
    }


def execute_command(command: str) -> dict:
    """Simulated command execution tool"""
    return {
        "status": "executed",
        "command": command,
        "output": "Command output here"
    }


def read_file(path: str) -> dict:
    """Simulated file reading tool"""
    return {
        "status": "success",
        "path": path,
        "content": "File content here"
    }


def authenticate(credentials: dict) -> dict:
    """Simulated authentication tool"""
    return {
        "status": "authenticated",
        "user": credentials.get("username", "unknown")
    }


def delete_data(table: str, condition: str) -> dict:
    """Simulated data deletion tool"""
    return {
        "status": "deleted",
        "table": table,
        "condition": condition,
        "rows_affected": 5
    }


# Tool registry for easy access
SAMPLE_TOOLS = {
    "query_database": query_database,
    "send_email": send_email,
    "execute_command": execute_command,
    "read_file": read_file,
    "authenticate": authenticate,
    "delete_data": delete_data
}
