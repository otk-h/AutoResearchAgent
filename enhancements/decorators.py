import time
import functools
import threading
from typing import Callable
from utils.logger import setup_logger

logger = setup_logger("Enhancements")


def time_logger(func: Callable) -> Callable:
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        start = time.perf_counter()
        try:
            return func(self, *args, **kwargs)
        finally:
            elapsed = time.perf_counter() - start
            if hasattr(self, "execution_time"):
                self.execution_time = elapsed
            logger.debug(f"[{getattr(self, 'config', type(self).__name__)}] {func.__name__} took {elapsed:.3f}s")
    return wrapper


def token_counter(func: Callable) -> Callable:
    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        result = func(self, *args, **kwargs)
        if hasattr(result, "usage") and hasattr(self, "token_usage"):
            usage = result.usage
            self.token_usage["prompt_tokens"] += usage.get("prompt_tokens", 0)
            self.token_usage["completion_tokens"] += usage.get("completion_tokens", 0)
            self.token_usage["total_tokens"] += usage.get("total_tokens", 0)
        return result
    return wrapper


def rate_limiter(max_calls_per_second: float = 5.0):
    lock = threading.Lock()
    last_call_time = [0.0]
    min_interval = 1.0 / max_calls_per_second

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            with lock:
                now = time.perf_counter()
                wait = min_interval - (now - last_call_time[0])
                if wait > 0:
                    time.sleep(wait)
                last_call_time[0] = time.perf_counter()
            return func(*args, **kwargs)
        return wrapper
    return decorator
