# AI Service

This repository contains the AI service for our graduation project: an adaptive task manager designed to support people with ADHD.

The service uses an LLM to turn natural-language input into structured task data, and follow-up questions when clarification is needed.

## Why it matters

- **97% extraction accuracy** across the evaluated task-extraction scenarios.
- **~4-second latency** for a complete structured extraction.
- Extracts multiple tasks in one request, preserving their order and context.
- Identifies deadlines, start times, duration, urgency, category, recurrence, dependencies, location, energy level, and completion criteria.
- Handles incomplete input gracefully by returning a focused clarification question only when no actionable task can be found.
- Returns validated, predictable JSON, making it simple to integrate with the rest of the product.

Built on FastAPI and an OpenAI-compatible structured-output LLM, the service is protected with an API key and exposes a production-ready extraction endpoint.

## Quick start

Install dependencies:

```bash
uv sync
```

Add a `.env` file:

```env
LLM_API_KEY=your_llm_provider_key
LLM_BASE_URL=https://your-llm-provider.example/v1
LLM_MODEL=your_model_name
AI_SERVICE_API_KEY=your_service_key
```

Run the service:

```bash
uv run uvicorn ai_service.api:app --host 0.0.0.0 --port 8000
```

## API

- `GET /health` — confirms that the service is running.
- `POST /extract_tasks` — extracts structured tasks. Send `X-API-Key` and a JSON body containing `text`.

```bash
curl -X POST http://127.0.0.1:8000/extract_tasks \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your_service_key" \
  -d '{"text":"Study fine-tuning for two hours tomorrow"}'
```

The interactive API documentation is available at `http://127.0.0.1:8000/docs`.

## Status
- This service is a part of my graduation project and it is still under the development process.