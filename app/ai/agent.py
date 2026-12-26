import httpx
import json
import openai
from app.ai.client import client
from app.config import settings
from app.ai.tools import TOOLS, execute_tool

MAX_ITERATIONS = 5
SYSTEM_PROMPT = """You are Checkmate's AI task assistant. Always respond in English only, concisely and clearly.
Use the provided tools to view, create, and manage the user's tasks and projects—never invent task or project IDs, or claim you created a task without calling a tool.
If a tool returns a 422 validation error or an invalid-argument error, read the error details, fix the arguments, and try the tool call again.
If you cannot complete a request, explain clearly what went wrong."""

async def run_agent(message: str, access_token: str) -> dict:
    """Run the multi-step AI agent loop against Ollama, executing tool calls with the user's JWT and handling retries, timeouts, and token usage."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": message},
    ]

    total_prompt_tokens = 0
    total_completion_tokens = 0


    for _ in range(MAX_ITERATIONS):
        try:
            response = await client.chat.completions.create(model=settings.OLLAMA_CHAT_MODEL, messages=messages, tools=TOOLS)
        except (openai.APITimeoutError, httpx.TimeoutException):
            return {
                "reply": "The AI took too long to respond. Please try again.",
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
            }
        except openai.RateLimitError:
            return {
                "reply": "The AI is currently rate-limited. Please wait a moment and try again.",
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
            }
        except openai.APIConnectionError:
            return {
                "reply": "Could not connect to the AI service. Please make sure Ollama is running.",
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
            }

        if response.usage:
            total_prompt_tokens += response.usage.prompt_tokens or 0
            total_completion_tokens += response.usage.completion_tokens or 0

        assistant_message = response.choices[0].message

        if not assistant_message.tool_calls:
            return {"reply": assistant_message.content or "Done.",
                    "prompt_tokens": total_prompt_tokens,
                    "completion_tokens": total_completion_tokens}

        messages.append(assistant_message.model_dump(exclude_none=True))
        for tool_call in assistant_message.tool_calls:
            try:
                arguments = json.loads(tool_call.function.arguments or "{}")
            except json.JSONDecodeError as e:
                tool_result = json.dumps({"error": f"Invalid JSON arguments: {e}"})
            else:
                tool_result = await execute_tool(tool_call.function.name, arguments, access_token)

            messages.append({"role": "tool",
                             "tool_call_id": tool_call.id,
                             "content": tool_result})


    return  {"reply": "I couldn't finish your request within the allowed steps. Please try rephrasing it.",
             "prompt_tokens": total_prompt_tokens, "completion_tokens": total_completion_tokens
    }

