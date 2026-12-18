from typing import Protocol, TypeVar

from groq import APIError, BadRequestError, Groq
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The request to the language model failed."""


class LLMOutputError(LLMError):
    """The language model returned an unusable reply."""


class LLMClient(Protocol):
    """Anything that can turn two prompts into a validated object.

    GroqClient and FakeLLMClient both fit this shape, so other code can
    type-hint LLMClient and never care which one it receives.
    """

    def generate_json(self, *, system: str, user: str, schema: type[T]) -> T: ...


class GroqClient:
    def __init__(
        self,
        model: str = "openai/gpt-oss-20b",
        sdk: Groq | None = None,
        temperature: float = 0.0,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.sdk = sdk if sdk is not None else Groq()

    def generate_json(
        self,
        *,
        system: str,
        user: str,
        schema: type[T],
        strict: bool = False,
    ) -> T:
        try:
            response = self.sdk.chat.completions.create(
                model=self.model,
                temperature=self.temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "schema": schema.model_json_schema(),
                        "strict": strict,
                    },
                },
            )
        # Order matters: BadRequestError is a kind of APIError, and the FIRST
        # matching except wins. In best-effort mode Groq answers a schema miss with
        # a 400, so that counts as an unusable reply (Step 4 retries those).
        except BadRequestError as exc:
            raise LLMOutputError(
                f"Groq rejected the request or its JSON: {exc}"
            ) from exc
        except APIError as exc:
            raise LLMError(f"Groq request failed: {exc}") from exc

        if not response.choices:
            raise LLMOutputError("Groq returned no choices")

        content = response.choices[0].message.content
        if content is None or not content.strip():
            raise LLMOutputError("Groq returned an empty reply")

        try:
            return schema.model_validate_json(content)
        except ValidationError as exc:
            # Keep the details: Step 4 sends this text back to the model on retry.
            raise LLMOutputError(
                f"Groq reply did not match {schema.__name__}: {exc}"
            ) from exc
