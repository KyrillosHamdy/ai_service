from typing import Any

from .decision_maker import DecisionMaker, OpenAIDecisionMaker
from .prompts import FilePromptLoader, PromptLoader
from .schemas import DecisionResponse
from .config import LLMSettings


class DecisionMakingService:
    def __init__(self, decision_maker: DecisionMaker, prompt_loader: PromptLoader) -> None:
        self._decision_maker = decision_maker
        self._prompt_loader = prompt_loader
    
    def make_decision(self, decision_input: dict[str, Any]) -> DecisionResponse:
        system_prompt = self._prompt_loader.load("decision_making_V01")
        return self._decision_maker.make_decision(system_prompt, decision_input)

def create_decision_making_service() -> DecisionMakingService:
    return DecisionMakingService(
        OpenAIDecisionMaker(LLMSettings.from_environment()), FilePromptLoader()
    )

def make_decision(
    decision_input: dict[str, Any], service: DecisionMakingService | None = None
) -> DecisionResponse:
    return (service or create_decision_making_service()).make_decision(decision_input)
