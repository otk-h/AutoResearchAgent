import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider


@AgentFactory.register("research")
class ResearchAgent(BaseAgent):
    """ResearchAgent — performs deep analysis and synthesis of research materials.

    State lifecycle: WAITING -> RUNNING -> COMPLETED

    Unlike WriterAgent which produces polished, publication-ready prose, ResearchAgent
    focuses on analytical depth: identifying patterns, extracting insights, comparing
    perspectives, and synthesizing information from multiple sources.

    Expects inputs dict with keys such as:
        - query: the research question
        - search_results: raw search results or materials to analyze (str or list)
        - content: additional materials or context

    Returns:
        {"analysis": analysis_text}
    """

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        from prompts import load_prompt
        if not config.system_prompt or config.system_prompt == load_prompt("default"):
            config.system_prompt = load_prompt("research")
        super().__init__(config, llm_provider)

    def execute(self, inputs: dict) -> dict:
        try:
            self.state = AgentState.RUNNING
            start_time = time.time()
            self.logger.info("ResearchAgent execution started.")

            query = inputs.get("query", "")
            search_results = inputs.get("search_results", "")
            additional = inputs.get("content", "")

            # Build the user message from the available inputs
            parts = []
            if query:
                parts.append(f"**Research Question:**\n{query}")
            if search_results:
                if isinstance(search_results, list):
                    search_results_str = "\n\n---\n\n".join(str(r) for r in search_results)
                else:
                    search_results_str = str(search_results)
                parts.append(f"**Source Materials:**\n{search_results_str}")
            if additional:
                parts.append(f"**Additional Context:**\n{additional}")

            if not parts:
                parts.append(f"**Input:**\n{str(inputs)}")

            user_message = "\n\n".join(parts)

            # Record the user message in the conversation history
            self.add_to_history("user", user_message)

            # Build messages (system prompt + history + current input) and call the LLM
            messages = self._build_messages(user_message)
            response = self._call_llm(messages)

            # Record the assistant response
            self.add_to_history("assistant", response.content)

            self.execution_time = time.time() - start_time
            self.state = AgentState.COMPLETED
            self.logger.info("ResearchAgent execution completed successfully.")
            return {"analysis": response.content}

        except Exception as e:
            self.execution_time = time.time() - start_time
            self.state = AgentState.FAILED
            self.logger.error(f"ResearchAgent execution failed: {e}")
            return {"analysis": "", "error": str(e)}
