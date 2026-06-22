from abc import ABC, abstractmethod
from copy import deepcopy
from pydantic import BaseModel, Field
from enum import Enum
from core.llm import ILLMProvider, LLMResponse
from prompts import load_prompt
from utils.logger import setup_logger


class AgentState(str, Enum):
    IDLE = "idle"
    WAITING = "waiting"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentConfig(BaseModel):
    name: str = "BaseAgent"
    description: str = ""
    system_prompt: str = load_prompt("default")
    model: str = ""
    temperature: float = 0.7
    max_tokens: int = 2048
    skill_config: dict = Field(default_factory=dict)
    retry_count: int = 3


class BaseAgent(ABC):
    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        self.config = config
        self.llm_provider = llm_provider
        self.chat_history: list[dict] = []
        self.state = AgentState.IDLE
        self.execution_time: float = 0.0
        self.token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        self.logger = setup_logger(f"Agent.{config.name}")

    def _call_llm(self, messages: list[dict], **kwargs) -> LLMResponse:
        response = self.llm_provider.chat(messages, **kwargs)
        self.token_usage["prompt_tokens"] += response.usage.get("prompt_tokens", 0)
        self.token_usage["completion_tokens"] += response.usage.get("completion_tokens", 0)
        self.token_usage["total_tokens"] += response.usage.get("total_tokens", 0)
        return response

    def _build_messages(self, user_input: str) -> list[dict]:
        return [
            {"role": "system", "content": self.config.system_prompt},
            *self.chat_history,
            {"role": "user", "content": user_input},
        ]

    def add_to_history(self, role: str, content: str):
        self.chat_history.append({"role": role, "content": content})

    def create_snapshot(self) -> "AgentMemento":
        from core.memory.memento import AgentMemento
        return AgentMemento(
            state=deepcopy(self.state),
            config=deepcopy(self.config),
            chat_history=deepcopy(self.chat_history),
            token_usage=deepcopy(self.token_usage),
        )

    def restore_from_snapshot(self, memento: "AgentMemento"):
        self.state = deepcopy(memento.state)
        self.config = deepcopy(memento.config)
        self.chat_history = deepcopy(memento.chat_history)
        self.token_usage = deepcopy(memento.token_usage)

    @abstractmethod
    def execute(self, inputs: dict) -> dict:
        ...
