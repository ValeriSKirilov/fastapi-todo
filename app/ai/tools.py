import json

import httpx
from openai.types.chat import ChatCompletionToolParam

from app.config import settings

_http_client: httpx.AsyncClient | None = None


def _get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            base_url=settings.INTERNAL_API_BASE_URL,
            timeout=settings.OLLAMA_EMBED_TIMEOUT_SECONDS + 5,
        )
    return _http_client


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None and not _http_client.is_closed:
        await _http_client.aclose()
    _http_client = None


def _format_response(response: httpx.Response) -> dict:
    """Extract the status code and JSON (or text fallback) body from an httpx response without raising on 4xx/5xx."""
    try:
        body = response.json()
    except ValueError:
        body = response.text

    return {"status_code": response.status_code, "data": body}


async def _request(
    method: str,
    path: str,
    access_token: str,
    *,
    params: dict | None = None,
    json: dict | None = None,
) -> dict:
    headers = {"Authorization": f"Bearer {access_token}"}
    client = _get_http_client()

    try:
        response = await client.request(
            method, path, headers=headers, params=params, json=json
        )
    except httpx.TimeoutException:
        return {
            "status_code": 504,
            "data": {"error": "Internal API request timed out"},
        }
    except httpx.RequestError:
        return {
            "status_code": 503,
            "data": {"error": "Internal API request failed"},
        }

    return _format_response(response)


async def list_items(access_token: str, limit: int | None = None) -> dict:
    """Fetch the logged-in user's tasks from GET /items using their JWT token."""
    params = {"limit": limit} if limit is not None else None
    return await _request("GET", "/items", access_token, params=params)


async def create_item(
    access_token: str,
    title: str,
    description: str | None = None,
    is_important: bool | None = None,
    due_date: str | None = None,
    parent_id: int | None = None,
    project_id: int | None = None,
) -> dict:
    """Create a new task or subtask via POST /items, omitting any unset (None) fields."""
    raw_payload = {
        "title": title,
        "description": description,
        "is_important": is_important,
        "due_date": due_date,
        "parent_id": parent_id,
        "project_id": project_id,
    }

    payload = {k: v for k, v in raw_payload.items() if v is not None}

    return await _request("POST", "/items", access_token, json=payload)


async def update_item(
    access_token: str,
    item_id: int,
    title: str | None = None,
    description: str | None = None,
    is_done: bool | None = None,
    is_important: bool | None = None,
    is_archived: bool | None = None,
    due_date: str | None = None,
    project_id: int | None = None,
) -> dict:
    """Partially update an existing task (PUT /items/{item_id}), sending only non-None fields."""
    raw_payload = {
        "title": title,
        "description": description,
        "is_done": is_done,
        "is_important": is_important,
        "is_archived": is_archived,
        "due_date": due_date,
        "project_id": project_id,
    }

    payload = {k: v for k, v in raw_payload.items() if v is not None}

    return await _request("PUT", f"/items/{item_id}", access_token, json=payload)


async def delete_item(access_token: str, item_id: int) -> dict:
    return await _request("DELETE", f"/items/{item_id}", access_token)


async def list_projects(
    access_token: str,
    limit: int | None = None,
) -> dict:
    """Fetch the logged-in user's projects (GET /projects), with an optional result limit."""
    params = {"limit": limit} if limit is not None else None
    return await _request("GET", "/projects", access_token, params=params)


async def create_project(
    access_token: str,
    name: str,
) -> dict:
    """Create a new project folder for the logged-in user (POST /projects)."""
    payload = {"name": name}
    return await _request("POST", "/projects", access_token, json=payload)


async def update_project(
    access_token: str,
    project_id: int,
    name: str,
) -> dict:
    """Rename or update an existing project (PUT /projects/{project_id})."""
    payload = {"name": name}
    return await _request("PUT", f"/projects/{project_id}", access_token, json=payload)


async def permanent_delete_item(access_token: str, item_id: int) -> dict:
    """Permanently erase an already soft-deleted task from Trash (DELETE /items/{item_id}/permanent)."""
    return await _request("DELETE", f"/items/{item_id}/permanent", access_token)


async def delete_project(access_token: str, project_id: int) -> dict:
    """Permanently delete a project folder; its tasks remain intact with project_id cleared (DELETE /projects/{project_id})."""
    return await _request("DELETE", f"/projects/{project_id}", access_token)


async def restore_item(access_token: str, item_id: int) -> dict:
    """Restore a soft-deleted task from Trash back to the active task list (POST /items/{item_id}/restore)."""
    return await _request("POST", f"/items/{item_id}/restore", access_token)


async def reorder_item(
    access_token: str,
    item_id: int,
    parent_id: int | None = None,
    before_id: int | None = None,
    after_id: int | None = None,
) -> dict:
    """Move an active task to a new position or parent via PATCH /items/{item_id}/reorder."""
    raw_payload = {
        "parent_id": parent_id,
        "before_id": before_id,
        "after_id": after_id,
    }
    payload = {k: v for k, v in raw_payload.items() if v is not None}
    return await _request(
        "PATCH", f"/items/{item_id}/reorder", access_token, json=payload
    )


async def search_past_tasks(
    access_token: str,
    query: str,
    is_done: bool | None = None,
    is_archived: bool | None = None,
    is_deleted: bool | None = False,
    is_important: bool | None = None,
    project_id: int | None = None,
    due_after: str | None = None,
    due_before: str | None = None,
    updated_after: str | None = None,
    updated_before: str | None = None,
    limit: int | None = None,
) -> dict:
    """Semantically search the logged-in user's tasks via GET /items/search with optional SQL filters."""
    raw_params = {
        "q": query,
        "is_done": is_done,
        "is_archived": is_archived,
        "is_deleted": is_deleted,
        "is_important": is_important,
        "project_id": project_id,
        "due_after": due_after,
        "due_before": due_before,
        "updated_after": updated_after,
        "updated_before": updated_before,
        "limit": limit,
    }
    params = {k: v for k, v in raw_params.items() if v is not None}

    return await _request("GET", "/items/search", access_token, params=params)


TOOL_REGISTRY = {
    "list_items": list_items,
    "create_item": create_item,
    "update_item": update_item,
    "delete_item": delete_item,
    "permanent_delete_item": permanent_delete_item,
    "restore_item": restore_item,
    "reorder_item": reorder_item,
    "list_projects": list_projects,
    "create_project": create_project,
    "update_project": update_project,
    "search_past_tasks": search_past_tasks,
    "delete_project": delete_project,
}

MUTATING_ITEM_TOOLS = frozenset(
    {
        "create_item",
        "update_item",
        "delete_item",
        "permanent_delete_item",
        "restore_item",
        "reorder_item",
    }
)

MUTATING_PROJECT_TOOLS = frozenset(
    {"create_project", "update_project", "delete_project"}
)

DESTRUCTIVE_TOOLS = frozenset({"permanent_delete_item", "delete_project"})

UNTRUSTED_OUTPUT_TOOLS = frozenset(
    {
        "list_items",
        "list_projects",
        "search_past_tasks",
        "create_item",
        "update_item",
        "restore_item",
        "reorder_item",
        "create_project",
        "update_project",
    }
)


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


TOOLS: list[ChatCompletionToolParam] = [
    {
        "type": "function",
        "function": {
            "name": "search_past_tasks",
            "description": (
                "Semantically search the logged-in user's tasks by topic or meaning, "
                "combined with optional filters for status (done, archived, deleted, important), "
                "project_id, due date range, or last updated/completed date range. "
                "Prefer this over list_items whenever the user asks to find specific tasks, "
                "past/completed/archived work, or tasks matching a topic."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural-language topic or keywords describing the task to search for.",
                    },
                    "is_done": {
                        "type": "boolean",
                        "description": "Filter by completion status: true for completed tasks, false for active tasks. Omit to search both.",
                    },
                    "is_archived": {
                        "type": "boolean",
                        "description": "Filter by archive status: true for archived tasks, false for non-archived tasks. Omit to search both.",
                    },
                    "is_deleted": {
                        "type": "boolean",
                        "description": "Filter by soft-delete (Trash) status. Omit or set false normally; only set true when the user explicitly asks about deleted/trash tasks.",
                    },
                    "is_important": {
                        "type": "boolean",
                        "description": "Filter by importance flag: true for important tasks only, false for non-important tasks.",
                    },
                    "project_id": {
                        "type": "integer",
                        "description": "Optional ID of a project to restrict the search to.",
                    },
                    "due_after": {
                        "type": "string",
                        "description": "Only return tasks with due_date on or after this ISO-8601 timestamp (e.g., '2026-12-01T00:00:00Z').",
                    },
                    "due_before": {
                        "type": "string",
                        "description": "Only return tasks with due_date on or before this ISO-8601 timestamp (e.g., '2026-12-31T23:59:59Z').",
                    },
                    "updated_after": {
                        "type": "string",
                        "description": "Only return tasks updated or created on or after this ISO-8601 timestamp (useful for 'completed last month').",
                    },
                    "updated_before": {
                        "type": "string",
                        "description": "Only return tasks updated or created on or before this ISO-8601 timestamp.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Optional maximum number of matching tasks to return (1 to 20, defaults to 5).",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_items",
            "description": (
                "Fetch a general overview of all the logged-in user's tasks. "
                "Use ONLY when the user asks to see all their tasks or a broad overview. "
                "Do NOT use this to find specific tasks by topic, keyword, status, or date—use search_past_tasks instead."
            ),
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
    {
        "type": "function",
        "function": {
            "name": "permanent_delete_item",
            "description": (
                "Permanently and irreversibly erase a task from the database. "
                "IMPORTANT: This ONLY works on tasks that are already soft-deleted in Trash (is_deleted must be true). "
                "If a task is still active, you must call delete_item first, or inform the user it is not in Trash. "
                "Never use this for normal deletion."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "integer",
                        "description": "ID of the soft-deleted task in Trash to permanently delete.",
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
            "name": "delete_project",
            "description": (
                "Permanently delete an existing project folder for the logged-in user. "
                "Tasks assigned to this project are not deleted, but they will be unassigned from the project (project_id becomes null). "
                "Always call list_projects first if you do not know the exact project_id."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "project_id": {
                        "type": "integer",
                        "description": "ID of the project to permanently delete.",
                    },
                },
                "required": ["project_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "restore_item",
            "description": (
                "Restore a previously soft-deleted task from Trash back to the user's active task list "
                "(and restore its subtasks if applicable). Only works on tasks that are currently soft-deleted."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "integer",
                        "description": "ID of the soft-deleted task to restore from Trash.",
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
            "name": "reorder_item",
            "description": (
                "Move a task to a new position in the task list or change its parent task "
                "(e.g., turn a top-level task into a subtask, or place a task before/after a sibling task). "
                "Only works on active tasks (not deleted or archived). Always call list_items first to get exact item and neighbor IDs."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "integer",
                        "description": "ID of the active task to move or reorder.",
                    },
                    "parent_id": {
                        "type": "integer",
                        "description": "Optional ID of the new parent task if moving this item under a parent.",
                    },
                    "before_id": {
                        "type": "integer",
                        "description": "Optional ID of the sibling task to place this task immediately before.",
                    },
                    "after_id": {
                        "type": "integer",
                        "description": "Optional ID of the sibling task to place this task immediately after.",
                    },
                },
                "required": ["item_id"],
                "additionalProperties": False,
            },
        },
    },
]
