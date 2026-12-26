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

async def update_item(
    access_token: str,
    item_id: int,
    title: str| None = None,
    description: str| None = None,
    is_done: bool| None = None,
    is_important: bool| None = None,
    is_archived: bool| None = None,
    due_date: str| None = None,
    project_id: int| None = None,
)->dict:
    """Partially update an existing task (PUT /items/{item_id}), sending only non-None fields."""
    headers = {"Authorization": f"Bearer {access_token}"}

    raw_payload = {
        "title": title,
        "description": description,
        "is_done": is_done,
        "is_important": is_important,
        "is_archived": is_archived,
        "due_date": due_date,
        "project_id": project_id,
    }

    payload = {}
    for k, v in raw_payload.items():
        if v is not None:
            payload[k] = v

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.put(f"/items/{item_id}", headers=headers, json=payload)

    return _format_response(response)

async def delete_item(
    access_token: str,
    item_id: int,
)->dict:
    """Soft-delete a task (DELETE /items/{item_id}), moving it to the Deleted/trash view."""
    headers = {"Authorization": f"Bearer {access_token}"}

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.delete(f"/items/{item_id}", headers=headers)

    return _format_response(response)

async def list_projects(
    access_token: str,
    limit: int | None = None,
)->dict:
    """Fetch the logged-in user's projects (GET /projects), with an optional result limit."""
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {}
    if limit is not None:
        params["limit"] = limit

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.get("/projects", headers=headers, params=params)

    return _format_response(response)

async def create_project(
    access_token: str,
    name: str,
)->dict:
    """Create a new project folder for the logged-in user (POST /projects)."""
    headers = {"Authorization": f"Bearer {access_token}"}
    payload = {"name": name}

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.post("/projects", headers=headers, json=payload)

    return _format_response(response)

async def update_project(
    access_token: str,
    project_id: int,
    name: str,
)->dict:
    """Rename or update an existing project (PUT /projects/{project_id})."""
    headers = {"Authorization": f"Bearer {access_token}"}
    payload= {"name": name}

    async with httpx.AsyncClient(base_url=settings.INTERNAL_API_BASE_URL, timeout=15.0) as client:
        response = await client.put(f"/projects/{project_id}", headers=headers, json=payload)

    return _format_response(response)

TOOL_REGISTRY = {
    "list_items": list_items,
    "create_item": create_item,
    "update_item": update_item,
    "delete_item": delete_item,
    "list_projects": list_projects,
    "create_project": create_project,
    "update_project": update_project,
}
async def execute_tool(name: str, arguments: dict, access_token: str) -> str:
    """Run a registered tool by name and return the result (or error) as a JSON string."""
    func = TOOL_REGISTRY.get(name)
    if func is None:
        return json.dumps({"error": f"Unknown tool: {name}"})

    arguments = arguments or {}

    try:
        result = await func(access_token=access_token, **arguments)
    except TypeError as e:
        return json.dumps({"error": f"Invalid arguments for {name}: {e}"})

    return json.dumps(result)



TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_items",
            "description": "Retrieve the logged-in user's tasks. Use this when the user asks to see their tasks or when you need a task's ID before updating, deleting, or adding a subtask.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Optional maximum number of tasks to return.",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_item",
            "description": "Create a new task for the logged-in user, or create a subtask by providing parent_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "string",
                        "description": "Task title (1 to 255 characters).",
                    },
                    "description": {
                        "type": "string",
                        "description": "Optional detailed description of the task.",
                    },
                    "is_important": {
                        "type": "boolean",
                        "description": "Whether the task is marked as important.",
                    },
                    "due_date": {
                        "type": "string",
                        "description": "Optional due date in ISO-8601 format (e.g., '2026-12-26T18:00:00Z').",
                    },
                    "parent_id": {
                        "type": "integer",
                        "description": "Optional ID of a parent task to create this item as a subtask.",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Optional ID of the project to assign this task to.",
                    },
                },
                "required": ["title"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_item",
            "description": "Update fields on an existing task for the logged-in user. Only include the fields you want to change.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "integer",
                        "description": "ID of the task to update.",
                    },
                    "title": {
                        "type": "string",
                        "description": "Updated task title (1 to 255 characters).",
                    },
                    "description": {
                        "type": "string",
                        "description": "Updated task description.",
                    },
                    "is_done": {
                        "type": "boolean",
                        "description": "Mark the task as completed (true) or active (false).",
                    },
                    "is_important": {
                        "type": "boolean",
                        "description": "Mark the task as important (true) or normal (false).",
                    },
                    "is_archived": {
                        "type": "boolean",
                        "description": "Archive (true) or unarchive (false) the task.",
                    },
                    "due_date": {
                        "type": "string",
                        "description": "Updated due date in ISO-8601 format (e.g., '2026-12-26T18:00:00Z').",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "ID of the project to assign this task to.",
                    },
                },
                "required": ["item_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_item",
            "description": "Soft-delete a task for the logged-in user, moving it to the Deleted/trash view (reversible, not permanent deletion).",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "integer",
                        "description": "ID of the task to soft-delete.",
                    },
                },
                "required": ["item_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_projects",
            "description": "Retrieve the logged-in user's projects. Use this when the user asks to see their projects or when you need a project's ID before updating a project or assigning a task to it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {
                        "type": "integer",
                        "description": "Optional maximum number of projects to return.",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_project",
            "description": "Create a new project folder for the logged-in user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Name of the new project.",
                    },
                },
                "required": ["name"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_project",
            "description": "Rename or update an existing project for the logged-in user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "ID of the project to update.",
                    },
                    "name": {
                        "type": "string",
                        "description": "New name for the project.",
                    },
                },
                "required": ["project_id", "name"],
                "additionalProperties": False,
            },
        },
    },
]
