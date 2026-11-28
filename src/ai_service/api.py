from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request

from .chains import TaskExtractionService, create_task_extraction_service
from .schemas import TaskExtraction, ExtractRequest

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.task_extraction_service = create_task_extraction_service()
    yield

app = FastAPI(title="AI Service API", lifespan=lifespan)

def get_task_extraction_service(request: Request) -> TaskExtractionService:
    return request.app.state.task_extraction_service

@app.post("/extract_tasks", response_model=TaskExtraction)
def extract_tasks_endpoint(
    request: ExtractRequest,
    service: TaskExtractionService = Depends(get_task_extraction_service)
):
    return service.extract(request.text)

@app.get("/health")
def health_check():
    return {"status": "healthy"}