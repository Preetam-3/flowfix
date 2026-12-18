from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.client import LLMOutputError

T = TypeVar("T", bound=BaseModel)


class FakeLLMClient:
    """A stand-in for GroqClient that never touches the network.

    Give it the replies you want, in order. Each reply is either:
      - a JSON string: it is validated against the schema, just like the real client
      - an Exception: it is raised, so you can test failures

    Every call is recorded in `calls`, so a test can check what was sent.
    """

    def __init__(self, replies: list[str | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[dict[str, str]] = []

    def generate_json(self, *, system: str, user: str, schema: type[T]) -> T:
        self.calls.append({"system": system, "user": user})

        if not self._replies:
            # AssertionError on purpose, not LLMError: code that catches LLMError
            # (the retry logic) would hide the fact that the test queued too few replies.
            raise AssertionError("FakeLLMClient has no replies left")

        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply

        try:
            return schema.model_validate_json(reply)
        except ValidationError as exc:
            raise LLMOutputError(
                f"Fake reply did not match {schema.__name__}: {exc}"
            ) from exc
