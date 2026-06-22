import json
import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider, LLMResponse


@AgentFactory.register("router")
class RouterAgent(BaseAgent):
    """Analyzes user intent and produces routing decisions via LLM."""

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        super().__init__(config, llm_provider)
        self.state = AgentState.IDLE

    def execute(self, inputs: dict) -> dict:
        self.state = AgentState.RUNNING
        self.logger.info("RouterAgent analyzing user intent...")
        start_time = time.time()

        query = inputs.get("query", "")

        messages = [
            {"role": "system", "content": self.config.system_prompt},
            {"role": "user", "content": query},
        ]

        try:
            response = self._call_llm(messages)
            routing_result = self._parse_routing_response(response.content)
        except Exception as e:
            self.logger.warning(f"Router LLM call or parse failed: {e}. Using default routing.")
            routing_result = self._default_routing(query)

        self.execution_time = time.time() - start_time
        self.state = AgentState.COMPLETED
        self.logger.info(f"RouterAgent completed in {self.execution_time:.3f}s")
        return routing_result

    def _parse_routing_response(self, content: str) -> dict:
        """Parse the LLM JSON response for routing decisions. Falls back to default if parse fails."""
        try:
            # Attempt to extract JSON from the response (may be wrapped in markdown fences)
            content = content.strip()
            if content.startswith("```"):
                # Remove code fences
                lines = content.split("\n")
                content = "\n".join(lines[1:-1])
            parsed = json.loads(content)
            return {
                "routing": parsed.get("routing", []),
                "intent": parsed.get("intent", "unknown"),
            }
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            self.logger.warning(f"Failed to parse routing JSON: {e}")
            raise

    def _default_routing(self, query: str) -> dict:
        """Fallback routing when LLM response cannot be parsed."""
        return {
            "routing": [
                {"target": "search", "reason": "Default route for research query"},
            ],
            "intent": "research",
        }
