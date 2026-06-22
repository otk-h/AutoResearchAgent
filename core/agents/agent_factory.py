from typing import Type
from .base_agent import BaseAgent, AgentConfig
from core.llm import ILLMProvider
from utils.logger import setup_logger

logger = setup_logger(__name__)


class AgentFactory:
    _registry: dict[str, Type[BaseAgent]] = {}

    @classmethod
    def register(cls, agent_type: str):
        def decorator(subclass: Type[BaseAgent]):
            cls._registry[agent_type] = subclass
            logger.debug(f"Registered agent type: {agent_type} -> {subclass.__name__}")
            return subclass
        return decorator

    @classmethod
    def create_agent(cls, agent_type: str, config: AgentConfig, llm_provider: ILLMProvider) -> BaseAgent:
        if agent_type not in cls._registry:
            raise ValueError(f"Unknown agent type: {agent_type}. Available: {list(cls._registry.keys())}")
        return cls._registry[agent_type](config=config, llm_provider=llm_provider)

    @classmethod
    def get_registered_types(cls) -> list[str]:
        return list(cls._registry.keys())
