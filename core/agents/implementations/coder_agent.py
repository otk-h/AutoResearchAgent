import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider


@AgentFactory.register("coder")
class CoderAgent(BaseAgent):
    """CoderAgent — generates Python code based on requirements.

    State lifecycle: WAITING -> RUNNING -> COMPLETED

    Expects inputs dict with keys such as:
        - task / query: the coding task description
        - specification: detailed specification or requirements
        - constraints: any constraints to respect (e.g. libraries, style)
        - review_feedback: feedback from a review agent for retry/correction loops

    Returns:
        {"code": python_code_string}
    """

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        from prompts import load_prompt
        if not config.system_prompt or config.system_prompt == load_prompt("default"):
            config.system_prompt = load_prompt("coder")
        super().__init__(config, llm_provider)

    def execute(self, inputs: dict) -> dict:
        try:
            self.state = AgentState.RUNNING
            start_time = time.time()
            self.logger.info("CoderAgent execution started.")

            task = inputs.get("task", inputs.get("query", ""))
            specification = inputs.get("specification", "")
            constraints = inputs.get("constraints", "")
            review_feedback = inputs.get("review_feedback", "")

            # Build the user message from the available inputs
            parts = []
            if task:
                parts.append(f"**Coding Task:**\n{task}")
            if specification:
                parts.append(f"**Specification:**\n{specification}")
            if constraints:
                parts.append(f"**Constraints:**\n{constraints}")

            # If review feedback is provided, incorporate it so the LLM can revise the code.
            # The chat_history preserves previous exchanges, enabling a retry loop with
            # the external reviewer.
            if review_feedback:
                parts.append(
                    f"**Review Feedback (please revise the code to address the following):**\n{review_feedback}"
                )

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
            self.logger.info("CoderAgent execution completed successfully.")
            return {"code": response.content}

        except Exception as e:
            self.execution_time = time.time() - start_time
            self.state = AgentState.FAILED
            self.logger.error(f"CoderAgent execution failed: {e}")
            return {"code": "", "error": str(e)}
