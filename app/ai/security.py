import json
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any


def generate_nonce() -> str:
    return secrets.token_hex(4)


_UNTRUSTED_TAG_RE = re.compile(r"</?untrusted_data(?:_[a-f0-9]+)?[^>]*>", re.IGNORECASE)


def wrap_untrusted_data(data: Any, *, source: str, nonce: str) -> str:
    text = data
    if not isinstance(data, str):
        text = json.dumps(data, ensure_ascii=False)
    sanitized = _UNTRUSTED_TAG_RE.sub("[neutralized_tag]", text)

    tag = f"untrusted_data_{nonce}"
    return f'<{tag} source="{source}">\n{sanitized}\n</{tag}>'


@dataclass(frozen=True)
class PendingConfirmation:
    id: str
    user_id: int
    conversation_id: str
    tool_name: str
    arguments: dict[str, Any]
    summary: str
    created_at: float


def build_confirmation_summary(tool_name: str, arguments: dict[str, Any]) -> str:
    if tool_name == "permanent_delete_item":
        return f"Permanently delete task #{arguments.get('item_id')}? This cannot be undone."
    elif tool_name == "delete_project":
        return f"Delete project #{arguments.get('project_id')}? Tasks inside it will be unassigned and this cannot be undone."
    elif tool_name == "delete_item":
        return f"Move task #{arguments.get('item_id')} to Trash (additional delete in the same turn)?"
    else:
        return f"Execute destructive action '{tool_name}' with arguments {arguments}?"


class ConfirmationStore:
    def __init__(self, ttl_seconds: float = 300.0, max_entries: int = 500):
        self._entries: dict[str, PendingConfirmation] = {}
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries

    def _prune(self, now: float) -> None:
        expired_keys = [
            key
            for key, entry in self._entries.items()
            if now - entry.created_at > self._ttl_seconds
        ]

        for key in expired_keys:
            del self._entries[key]

    def create(
        self,
        *,
        user_id: int,
        conversation_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> PendingConfirmation:
        now = time.monotonic()
        self._prune(now)

        while self._entries and len(self._entries) >= self._max_entries:
            oldest_key = next(iter(self._entries))
            self._entries.pop(oldest_key)

        summary = build_confirmation_summary(tool_name, arguments)

        entry = PendingConfirmation(
            id=str(uuid.uuid4()),
            user_id=user_id,
            conversation_id=conversation_id,
            tool_name=tool_name,
            arguments=dict(arguments),
            summary=summary,
            created_at=now,
        )
        self._entries[entry.id] = entry

        return entry

    def consume(self, confirmation_id: str, user_id: int) -> PendingConfirmation | None:
        now = time.monotonic()
        self._prune(now)

        entry = self._entries.get(confirmation_id)
        if entry is None or entry.user_id != user_id:
            return None

        self._entries.pop(confirmation_id)
        return entry

    def clear(self) -> None:  # Meant for tests only, not prod
        self._entries.clear()


confirmation_store = ConfirmationStore()
