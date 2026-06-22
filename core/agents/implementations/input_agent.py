import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider, LLMResponse


@AgentFactory.register("input")
class InputAgent(BaseAgent):
    """Passes through user input. No LLM call needed."""

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        super().__init__(config, llm_provider)
        self.state = AgentState.IDLE

    def execute(self, inputs: dict) -> dict:
        self.state = AgentState.RUNNING
        self.logger.info("InputAgent processing user input...")
        start_time = time.time()

        query = inputs.get("query", "")

        self.execution_time = time.time() - start_time
        self.state = AgentState.COMPLETED
        self.logger.info(f"InputAgent completed in {self.execution_time:.3f}s")
        return {"query": query}
