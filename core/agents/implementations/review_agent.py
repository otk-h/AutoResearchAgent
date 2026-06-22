import json
import time
from core.agents.base_agent import BaseAgent, AgentConfig, AgentState
from core.agents.agent_factory import AgentFactory
from core.llm import ILLMProvider


@AgentFactory.register("review")
class ReviewAgent(BaseAgent):
    """ReviewAgent — reviews code or text and provides structured feedback.

    State lifecycle: WAITING -> RUNNING -> COMPLETED

    Expects inputs dict with keys such as:
        - content / code / report: the content to review
        - review_type: "code", "text", or "general" (hint for the reviewer's focus)

    Returns:
        {
            "review": full_review_text,
            "status": "pass" | "fail",
            "issues": [...list of identified issues...]
        }

    Attempts to parse a JSON block from the LLM response for a structured review.
    Falls back to plain-text review when JSON parsing is not possible.
    """

    def __init__(self, config: AgentConfig, llm_provider: ILLMProvider):
        from prompts import load_prompt
        if not config.system_prompt or config.system_prompt == load_prompt("default"):
            config.system_prompt = load_prompt("review")
        super().__init__(config, llm_provider)

    def execute(self, inputs: dict) -> dict:
        try:
            self.state = AgentState.RUNNING
            start_time = time.time()
            self.logger.info("ReviewAgent execution started.")

            # Extract the content to review — supports multiple key names
            content_to_review = inputs.get(
                "content",
                inputs.get("code", inputs.get("report", "")),
            )
            review_type = inputs.get("review_type", "general")

            # Build the user message
            user_message = f"Please review the following content:\n\n{content_to_review}"
            if review_type:
                user_message += (
                    f"\n\n**Review focus area:** {review_type}. "
                    "Tailor your review criteria accordingly."
                )

            # Record the user message in the conversation history
            self.add_to_history("user", user_message)

            # Build messages (system prompt + history + current input) and call the LLM
            messages = self._build_messages(user_message)
            response = self._call_llm(messages)

            # Record the assistant response
            self.add_to_history("assistant", response.content)

            review_text = response.content
            status = "pass"
            issues = []

            # --- Attempt to parse a structured JSON review from the LLM response ---
            try:
                content_stripped = review_text.strip()
                if "{" in content_stripped and "}" in content_stripped:
                    start = content_stripped.find("{")
                    end = content_stripped.rfind("}") + 1
                    json_str = content_stripped[start:end]
                    parsed = json.loads(json_str)
                    status = parsed.get("status", "pass")
                    issues = parsed.get("issues", [])
                    # Ensure issues is a list
                    if not isinstance(issues, list):
                        issues = [str(issues)]
                    self.logger.debug("Successfully parsed structured JSON review from LLM response.")
            except (json.JSONDecodeError, ValueError, AttributeError) as parse_err:
                self.logger.debug(
                    f"Could not parse JSON from review response — falling back to plain text. "
                    f"Reason: {parse_err}"
                )

            self.execution_time = time.time() - start_time
            self.state = AgentState.COMPLETED
            self.logger.info(
                f"ReviewAgent execution completed. Status: {status}, Issues: {len(issues)}"
            )
            return {
                "review": review_text,
                "status": status,
                "issues": issues,
            }

        except Exception as e:
            self.execution_time = time.time() - start_time
            self.state = AgentState.FAILED
            self.logger.error(f"ReviewAgent execution failed: {e}")
            return {
                "review": "",
                "status": "fail",
                "issues": [str(e)],
                "error": str(e),
            }
