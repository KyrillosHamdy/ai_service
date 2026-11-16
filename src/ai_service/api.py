from fastapi import FastAPI

from .chains import extract_tasks
from .schemas import TaskExtraction, ExtractRequest

app = FastAPI(title="AI Service API")

@app.post("/extract_tasks", response_model=TaskExtraction)
def extract_tasks_endpoint(request: ExtractRequest):
    return extract_tasks(request.text)

@app.get("/health")
def health_check():
    return {"status": "healthy"}