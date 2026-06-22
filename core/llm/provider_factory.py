from .adapter_base import ILLMProvider
from .deepseek_adapter import DeepSeekAdapter
from .qwen_adapter import QwenAdapter
from utils.config import AppConfig
from utils.logger import setup_logger

logger = setup_logger(__name__)


class LLMProviderFactory:
    @staticmethod
    def create_provider(provider_type: str = "", **kwargs) -> ILLMProvider:
        ptype = provider_type or AppConfig.LLM_PROVIDER
        if ptype == "deepseek":
            return DeepSeekAdapter(**kwargs)
        elif ptype == "qwen":
            return QwenAdapter(**kwargs)
        else:
            logger.warning(f"Unknown provider '{ptype}', falling back to DeepSeek")
            return DeepSeekAdapter(**kwargs)

    @staticmethod
    def auto_detect() -> ILLMProvider:
        if AppConfig.QWEN_API_KEY:
            logger.info("Using QwenAdapter")
            return QwenAdapter()
        elif AppConfig.DEEPSEEK_API_KEY:
            logger.info("Using DeepSeekAdapter")
            return DeepSeekAdapter()
        else:
            logger.warning("No LLM API key found. Set QWEN_API_KEY or DEEPSEEK_API_KEY in .env")
            return DeepSeekAdapter()
