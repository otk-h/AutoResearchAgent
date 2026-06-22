import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider, LLMResponse


@AgentFactory.register("output")
class OutputAgent(BaseAgent):
    """Collects all upstream results and aggregates them into a final output."""

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        super().__init__(config, llm_provider)
        self.state = AgentState.WAITING

    def execute(self, inputs: dict) -> dict:
        self.state = AgentState.RUNNING
        self.logger.info("OutputAgent aggregating upstream results...")
        start_time = time.time()

        # Build a concatenated summary from all accumulated data
        summary_parts = []

        for key, value in inputs.items():
            if key == "query":
                summary_parts.append(f"Original query: {value}")
            elif key == "search_results" and isinstance(value, list):
                paper_titles = [
                    paper.get("title", "Untitled") for paper in value
                ]
                summary_parts.append(f"Found {len(value)} papers: {', '.join(paper_titles)}")
            elif key == "routing" and isinstance(value, list):
                targets = [r.get("target", "unknown") for r in value]
                summary_parts.append(f"Routed to: {', '.join(targets)}")
            elif isinstance(value, str):
                summary_parts.append(f"{key}: {value}")

        final_output = "\n".join(summary_parts) if summary_parts else "No results collected."

        result = dict(inputs)
        result["final_output"] = final_output

        self.execution_time = time.time() - start_time
        self.state = AgentState.COMPLETED
        self.logger.info(f"OutputAgent completed in {self.execution_time:.3f}s")
        return result
