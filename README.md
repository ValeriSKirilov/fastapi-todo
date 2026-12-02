# Checkmate – AI-Powered Task Management

## Предложение (Project Proposal)

**Scope & Objective:** This project upgrades the existing **Checkmate** FastAPI/VanillaJS task management application into an AI-driven productivity suite. The focus is on depth, reliability, and error handling by integrating an autonomous agent directly with the existing backend API.

### Existing Baseline vs. New Coursework
* **Pre-existing (Not for evaluation):** Core CRUD backend endpoints (FastAPI, SQLAlchemy, Pydantic), PostgreSQL/SQLite setup, VanillaJS frontend UI, authentication, and the existing Pytest suite.
* **New for this course:** Autonomous AI agent with Tool Calling, Structured Outputs with error recovery, Vision-to-Subtasks pipeline, Speech-to-Text (STT) input, Hybrid RAG (SQL metadata filtering + embeddings), indirect prompt injection defenses with confirmation flows, and real-time token/cost tracking in the UI.

### Team Responsibilities
* **Виктор Иванов:** Autonomous agent orchestration, Tool Calling integration with FastAPI endpoints, Structured Outputs & error handling (retries, timeouts, rate limits), and Hybrid RAG (SQL filters + embeddings).
* **Валери Кирилов:** Multimodality pipeline (Vision -> nested subtasks extraction & STT audio input), security controls (user-scoped permissions, confirmation flow for destructive actions, indirect prompt injection mitigation), and UI token/cost tracking.

*(Коригирай разпределението на задачите между вас двамата, ако сте ги разделили по друг начин.)*

### Core Use Case / Demo Scenario
A user logs into Checkmate and uses the voice interface (STT) to request a schedule overview. Next, the user uploads a photo of a handwritten whiteboard plan; the AI agent analyzes the image, extracts the goals, and automatically invokes the FastAPI endpoints to create a new project with nested subtasks. Finally, the user asks the agent to find a specific task completed "sometime last month," combining SQL metadata filters (status and date range) with semantic search over embeddings to retrieve the relevant record.

### AI Techniques & Integration (Course Requirements)
* **Autonomous Agent & Tool Calling:** The AI acts as an autonomous agent using standard Tool Calling. All actions route strictly through the existing FastAPI endpoints (e.g., `createItem`, `updateItem`) rather than accessing PostgreSQL directly, preserving built-in authentication, authorization, and Pydantic validation. *(MCP is intentionally omitted since the tools are not exposed to external clients.)*
* **Structured Outputs & Error Handling:** All state-mutating agent calls are validated against existing Pydantic schemas (e.g., `ItemCreate`, `ItemUpdate`). Because structured outputs do not eliminate runtime failures, the pipeline includes explicit recovery logic:
  * **Validation errors:** Automatically retries the LLM call with the Pydantic validation error appended to the context.
  * **Timeouts & rate limits:** Handled gracefully with clear, user-facing error messages in the UI.
* **Multimodality (Vision & Audio):**
  * **Vision -> Subtasks:** Parses uploaded images (e.g., whiteboards, meeting notes) and converts them into structured Parent/Child tasks and subtasks.
  * **Audio (STT):** Speech-to-Text support for hands-free voice commands. *(Streaming TTS is omitted to focus effort on agent reliability and Vision-to-Subtasks.)*
* **Hybrid RAG (SQL Metadata Filtering + Embeddings):** Combines deterministic SQL filters (status, completion date, project ID) with vector embeddings for semantic search across archived, completed, or soft-deleted tasks. *(Re-ranking is omitted to keep scope focused.)*
* **Security & Access Control:**
  * **Least Privilege:** Every tool executes strictly with the authenticated user's permissions. Destructive account endpoints (e.g., `/users/me` deletion) are never exposed as agent tools.
  * **Human-in-the-Loop:** Legitimate but destructive user requests (e.g., deleting projects or bulk tasks) require explicit user confirmation before execution.
  * **Indirect Prompt Injection Defense:** Untrusted content extracted from uploaded images (Vision) or retrieved historical tasks (RAG) is treated strictly as data, preventing embedded instructions from hijacking agent tool calls.
* **Cost Management:** The UI tracks input/output tokens per session and displays the accumulated cost (in USD) in real time.

---

## Стартиране (How to Run)

The application is fully containerized. To run the project locally, follow these steps:

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/ValeriSKirilov/fastapi-todo.git](https://github.com/ValeriSKirilov/fastapi-todo.git)
   cd fastapi-todo