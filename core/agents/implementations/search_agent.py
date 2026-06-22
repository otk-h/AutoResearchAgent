import json
import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider, LLMResponse


@AgentFactory.register("search")
class SearchAgent(BaseAgent):
    """Performs research/search by calling the LLM to generate query-relevant results."""

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        from prompts import load_prompt
        if not config.system_prompt or config.system_prompt == load_prompt("default"):
            config.system_prompt = load_prompt("search")
        super().__init__(config, llm_provider)
        self.state = AgentState.IDLE

    def execute(self, inputs: dict) -> dict:
        self.state = AgentState.RUNNING
        self.logger.info("SearchAgent performing research...")
        start_time = time.time()

        query = inputs.get("query", "")
        if not query:
            self.state = AgentState.FAILED
            return {"search_results": [], "error": "No query provided"}

        messages = [
            {"role": "system", "content": self.config.system_prompt},
            {"role": "user", "content": query},
        ]

        try:
            response = self._call_llm(messages)
            results = self._parse_response(response.content, query)
        except Exception as e:
            self.logger.error(f"SearchAgent failed: {e}")
            self.state = AgentState.FAILED
            return {"search_results": [], "error": str(e)}

        self.execution_time = time.time() - start_time
        self.state = AgentState.COMPLETED
        self.logger.info(f"SearchAgent completed in {self.execution_time:.3f}s — {len(results)} results")
        return {"search_results": results}

    def _parse_response(self, content: str, query: str) -> list[dict]:
        try:
            data = json.loads(content)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "results" in data:
                return data["results"]
            return [{"title": "Search Results", "content": content}]
        except json.JSONDecodeError:
            return [{"title": f"Results for: {query[:80]}", "content": content}]
