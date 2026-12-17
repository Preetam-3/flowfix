from typing import TypeVar

from groq import APIError, Groq
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The request to the language model failed."""


class LLMOutputError(LLMError):
    """The language model returned an unusable reply."""


class GroqClient:
    def __init__(
        self,
        model: str = "openai/gpt-oss-20b",
        sdk: Groq | None = None,
    ) -> None:
        self.model = model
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
        except APIError as exc:
            raise LLMError("Groq request failed") from exc

        if not response.choices:
            raise LLMOutputError("Groq returned no choices")

        content = response.choices[0].message.content
        if content is None or not content.strip():
            raise LLMOutputError("Groq returned an empty reply")

        try:
            return schema.model_validate_json(content)
        except ValidationError as exc:
            raise LLMOutputError(f"Groq reply did not match {schema.__name__}") from exc
