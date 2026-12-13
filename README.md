# AI Service

This repository contains the AI service for our graduation project: an adaptive task manager designed to support people with ADHD.

The service uses an LLM to turn natural-language input into structured task data, ask follow-up questions when clarification is needed, and evaluate extracted tasks using schedule and user context.

## Why it matters

- **97% extraction accuracy** across the evaluated task-extraction scenarios.
- **~4-second latency** for a complete structured extraction.
- Extracts multiple tasks in one request, preserving their order and context.
- Identifies deadlines, start times, duration, urgency, category, recurrence, dependencies, location, energy level, and completion criteria.
- Handles ambiguous inputs gracefully by returning a focused clarification question.
- Evaluates newly inserted tasks for urgency and estimated duration using the current schedule, productivity analysis, and user preferences.
- Can infer a missing category and add or refine deadline when they are not explictly mentioned depending on user preferences.
- Returns validated, predictable JSON, making it simple to integrate with the rest of the product.

Built on FastAPI and an OpenAI-compatible structured-output LLM, the service is protected with an API key and exposes extraction and decision-making endpoints.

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

Run the extraction service:

```bash
uv run uvicorn ai_service.extraction_endpoint:app --host 0.0.0.0 --port 8000
```

To run the decision-making service instead:

```bash
uv run uvicorn ai_service.decision_endpoint:app --host 0.0.0.0 --port 8000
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

### Decision making

When running the decision-making service, use `POST /make_decision` with the `DecisionMaking-API-Key` header. The request includes existing schedule context and newly extracted tasks. The response contains only the evaluated new tasks.

For every new task, the decision layer re-estimates `urgency` and `estimated_duration_minutes`. It can also set or refine `category` and `deadline_text`.

```bash
curl -X POST http://127.0.0.1:8000/make_decision \
  -H "Content-Type: application/json" \
  -H "DecisionMaking-API-Key: your_service_key" \
  -d '{
    "current_schedule": [],
    "new_extracted_tasks": [
      {"title": "Submit the machine-learning assignment"}
    ],
    "productivity_analysis": "Focus is strongest in the morning.",
    "user_preferences": ["Prefer finishing assignments before their due date."]
  }'
```

## Status
This service is under active development as part of the graduation project.
