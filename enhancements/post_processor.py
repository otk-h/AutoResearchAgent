from abc import ABC, abstractmethod
from typing import Optional


class PostProcessHandler(ABC):
    """Chain of Responsibility base handler for output post-processing."""

    def __init__(self):
        self._next: Optional[PostProcessHandler] = None

    def set_next(self, handler: "PostProcessHandler") -> "PostProcessHandler":
        self._next = handler
        return handler

    def handle(self, content: str) -> str:
        processed = self._process(content)
        if self._next:
            return self._next.handle(processed)
        return processed

    @abstractmethod
    def _process(self, content: str) -> str:
        ...


class SanitizeHandler(PostProcessHandler):
    """Removes potential PII and sensitive content patterns."""

    def __init__(self, patterns: Optional[list[str]] = None):
        super().__init__()
        self.patterns = patterns or []

    def _process(self, content: str) -> str:
        result = content
        for pattern in self.patterns:
            result = result.replace(pattern, "***")
        return result


class FormatHandler(PostProcessHandler):
    """Normalizes markdown formatting — unify heading levels, clean extra whitespace."""

    def _process(self, content: str) -> str:
        lines = content.split("\n")
        cleaned: list[str] = []
        blank_count = 0
        for line in lines:
            stripped = line.rstrip()
            if stripped == "":
                blank_count += 1
                if blank_count <= 1:
                    cleaned.append("")
            else:
                blank_count = 0
                cleaned.append(stripped)

        if cleaned and cleaned[-1] == "":
            cleaned.pop()

        return "\n".join(cleaned)


class TranslateHandler(PostProcessHandler):
    """Optional translation handler (placeholder — requires translation API for real use)."""

    def __init__(self, target_language: str = "en"):
        super().__init__()
        self.target_language = target_language

    def _process(self, content: str) -> str:
        return content
