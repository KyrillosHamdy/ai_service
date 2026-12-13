import hmac
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request, HTTPException, status
from fastapi.security import APIKeyHeader

from .extraction_service import TaskExtractionService, create_task_extraction_service, resolve_date
from .schemas import TaskExtraction, ExtractRequest
from .config import LLMSettings

logger = logging.getLogger(__name__)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = LLMSettings.from_environment()
    if not settings.service_api_key:
        raise RuntimeError("Missing required environment variable: AI_SERVICE_API_KEY")
    app.state.service_api_key = settings.service_api_key
    app.state.task_extraction_service = create_task_extraction_service()
    yield

app = FastAPI(title="AI Service API", lifespan=lifespan)

async def verify_api_key(
    request: Request,
    api_key: str | None = Depends(api_key_header),
) -> None:
    expected = request.app.state.service_api_key
    if not api_key or not hmac.compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

def get_task_extraction_service(request: Request) -> TaskExtractionService:
    return request.app.state.task_extraction_service

@app.post(
    "/extract_tasks",
    response_model=TaskExtraction,
    dependencies=[Depends(verify_api_key)],
)
def extract_tasks_endpoint(
    body: ExtractRequest,
    service: TaskExtractionService = Depends(get_task_extraction_service),
):
    try:
        extracted_tasks = service.extract(body.text)
        for task in extracted_tasks.tasks:
            if task.deadline_text:
                task.deadline_text = resolve_date(task.deadline_text)
        return extracted_tasks
    
    except Exception:
        logger.exception("Task extraction failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Task extraction failed",
        )


@app.get("/health")
def health_check():
    return {"status": "healthy"}