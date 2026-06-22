import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider


@AgentFactory.register("writer")
class WriterAgent(BaseAgent):
    """WriterAgent — generates Markdown reports/articles based on research input.

    State lifecycle: WAITING -> RUNNING -> COMPLETED

    Expects inputs dict with keys such as:
        - query: the topic or question
        - search_results: raw research materials (str or list)
        - content: additional context to incorporate

    Returns:
        {"report": markdown_string}
    """

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        from prompts import load_prompt
        if not config.system_prompt or config.system_prompt == load_prompt("default"):
            config.system_prompt = load_prompt("writer")
        super().__init__(config, llm_provider)

    def execute(self, inputs: dict) -> dict:
        try:
            self.state = AgentState.RUNNING
            start_time = time.time()
            self.logger.info("WriterAgent execution started.")

            query = inputs.get("query", "")
            search_results = inputs.get("search_results", "")
            additional = inputs.get("content", "")

            # Build the user message from the available inputs
            parts = []
            if query:
                parts.append(f"**Topic / Query:**\n{query}")
            if search_results:
                if isinstance(search_results, list):
                    search_results_str = "\n\n---\n\n".join(str(r) for r in search_results)
                else:
                    search_results_str = str(search_results)
                parts.append(f"**Research Materials:**\n{search_results_str}")
            if additional:
                parts.append(f"**Additional Context:**\n{additional}")

            user_message = "\n\n".join(parts) if parts else str(inputs)

            # Record the user message in the conversation history
            self.add_to_history("user", user_message)

            # Build messages (system prompt + history + current input) and call the LLM
            messages = self._build_messages(user_message)
            response = self._call_llm(messages)

            # Record the assistant response
            self.add_to_history("assistant", response.content)

            self.execution_time = time.time() - start_time
            self.state = AgentState.COMPLETED
            self.logger.info("WriterAgent execution completed successfully.")
            return {"report": response.content}

        except Exception as e:
            self.execution_time = time.time() - start_time
            self.state = AgentState.FAILED
            self.logger.error(f"WriterAgent execution failed: {e}")
            return {"report": "", "error": str(e)}
