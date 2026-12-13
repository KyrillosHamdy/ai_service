import hmac
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, Request, HTTPException, status
from fastapi.security import APIKeyHeader

from .decision_service import DecisionMakingService, create_decision_making_service
from .schemas import DecisionRequest, DecisionResponse
from .config import LLMSettings

logger = logging.getLogger(__name__)
api_key_header = APIKeyHeader(name="DecisionMaking-API-Key", auto_error=False)

@asynccontextmanager
async def lifespan(app: FastAPI):
    config = LLMSettings.from_environment()
    if not config.service_api_key:
        raise RuntimeError("Missing required environment variable: AI_SERVICE_API_KEY")
    app.state.service_api_key = config.service_api_key
    app.state.decision_making_service = create_decision_making_service()
    yield

app = FastAPI(title="Decision Making Service", lifespan=lifespan)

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

def get_decision_making_service(request: Request) -> DecisionMakingService:
    return request.app.state.decision_making_service

@app.post(
    "/make_decision",
    response_model=DecisionResponse,
    dependencies=[Depends(verify_api_key)]
)
def make_decision_endpoint(
    body: DecisionRequest,
    service: DecisionMakingService = Depends(get_decision_making_service),
):
    try:
        return service.make_decision(body.model_dump())
    except Exception:
        logger.exception("Decision making failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Decision making failed",
        )

@app.get("/health")
def health_check():
    return {"status": "healthy"}
