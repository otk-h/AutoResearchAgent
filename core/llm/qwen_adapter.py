from .adapter_base import ILLMProvider, LLMResponse
from utils.config import AppConfig
from utils.logger import setup_logger

logger = setup_logger(__name__)


class QwenAdapter(ILLMProvider):
    """Adapter for Alibaba Cloud Tongyi Qianwen (Qwen) via DashScope OpenAI-compatible API.

    Uses the DashScope endpoint: https://dashscope.aliyuncs.com/compatible-mode/v1
    """

    def __init__(self, api_key: str = "", base_url: str = "", model: str = ""):
        self.api_key = api_key or AppConfig.QWEN_API_KEY
        self.base_url = base_url or AppConfig.QWEN_BASE_URL
        self.model = model or AppConfig.QWEN_MODEL

    def chat(self, messages: list[dict], **kwargs) -> LLMResponse:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.api_key, base_url=self.base_url)
            response = client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=kwargs.get("temperature", AppConfig.DEFAULT_TEMPERATURE),
                max_tokens=kwargs.get("max_tokens", AppConfig.DEFAULT_MAX_TOKENS),
            )
            choice = response.choices[0]
            return LLMResponse(
                content=choice.message.content or "",
                model=self.model,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                    "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                    "total_tokens": response.usage.total_tokens if response.usage else 0,
                },
                raw_response=response,
            )
        except Exception as e:
            logger.error(f"Qwen API call failed: {e}")
            raise
