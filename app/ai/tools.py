import httpx
import json
from app.config import settings

def _format_response(response: httpx.Response) -> dict:
    """Extract the status code and JSON (or text fallback) body from an httpx response without raising on 4xx/5xx."""
    try:
        body = response.json()
    except ValueError:
        body = response.text

    return {"status_code": response.status_code, "data": body}

async def list_items(access_token: str, limit: int | None = None)-> dict:
    """Fetch the logged-in user's tasks from GET /items using their JWT token."""
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {}
    if limit is not None:
        params["limit"] = limit

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.get("/items", headers=headers, params=params)

    return _format_response(response)

async def create_item(
    access_token: str,
    title: str,
    description: str | None = None,
    is_important: bool | None = None,
    due_date: str | None = None,
    parent_id: int | None = None,
    project_id: int | None = None,
)-> dict:
    """Create a new task or subtask via POST /items, omitting any unset (None) fields."""
    headers = {"Authorization": f"Bearer {access_token}"}

    raw_payload = {
        "title": title,
        "description": description,
        "is_important": is_important,
        "due_date": due_date,
        "parent_id": parent_id,
        "project_id": project_id,
    }

    payload = {}
    for k,v in raw_payload.items():
        if v is not None:
            payload[k] = v

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.post("/items", headers=headers, json=payload)

    return _format_response(response)



async def execute_tool(name: str, arguments: dict, access_token: str) -> str:
    """Run a registered tool by name and return the result (or error) as a JSON string."""
    func = TOOL_REGISTRY.get(name)
    if func is None:
        return json.dumps({"error": f"Unknown tool: {name}"})

    try:
        result = await func(access_token=access_token, **arguments)
    except TypeError as e:
        return json.dumps({"error": f"Invalid arguments for {name}: {e}"})

    return json.dumps(result)

TOOL_REGISTRY = {
    "list_items": list_items,
    "create_item": create_item,
    }

TOOLS = [
    {
        "type": "function",
        "function":
            {"name": "list_items",
            "description": "Retrieve the logged-in user's tasks. Use this when the user asks to see their tasks or when you need a task's ID before updating, deleting, or adding a subtask.",
            "parameters":{
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Optional maximum number of tasks to return.",
                    }
                },
                "required": [],
                "additionalProperties": False,
            }
        },
    },
    {
        "type": "function",
        "function":
        {"name": "create_item",
            "description": "Create a new task for the logged-in user, or create a subtask by providing parent_id.",
            "parameters":{
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "is_important": {"type": "boolean"},
                    "due_date": {"type": "string"},
                    "parent_id": {"type": "integer"},
                    "project_id": {"type": "integer"},
                },
                "required": ["title"],
                "additionalProperties": False,
            },

        },
    },
]
