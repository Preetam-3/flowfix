from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from groq import APIConnectionError, BadRequestError
from pydantic import BaseModel

from app.llm.client import GroqClient, LLMError, LLMOutputError

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class DemoDiagnosis(BaseModel):
    category: str
    cause: str


SYSTEM_PROMPT = "Classify the CI failure."
USER_PROMPT = "ModuleNotFoundError: No module named 'fastapi'"


def sdk_with(create_completion):
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create_completion))
    )


def completion_with(content):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def ask(client):
    return client.generate_json(
        system=SYSTEM_PROMPT, user=USER_PROMPT, schema=DemoDiagnosis
    )


@pytest.fixture
def create_completion():
    return Mock()


@pytest.fixture
def client(create_completion):
    return GroqClient(model="test-model", sdk=sdk_with(create_completion))


def test_returns_validated_model_and_sends_expected_request(client, create_completion):
    create_completion.return_value = completion_with(
        '{"category":"dependency","cause":"FastAPI is missing."}'
    )

    result = ask(client)

    assert isinstance(result, DemoDiagnosis)
    assert result.category == "dependency"
    assert result.cause == "FastAPI is missing."
    create_completion.assert_called_once_with(
        model="test-model",
        temperature=0.0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "DemoDiagnosis",
                "schema": DemoDiagnosis.model_json_schema(),
                "strict": False,
            },
        },
    )


def test_custom_temperature_is_sent(create_completion):
    create_completion.return_value = completion_with(
        '{"category":"dependency","cause":"x"}'
    )
    client = GroqClient(
        model="test-model", sdk=sdk_with(create_completion), temperature=0.5
    )

    ask(client)

    assert create_completion.call_args.kwargs["temperature"] == 0.5


@pytest.mark.parametrize(
    "content",
    [None, "", "   ", "not JSON", '{"category":"dependency"}'],
    ids=["none", "empty", "blank", "invalid-json", "missing-required-field"],
)
def test_unusable_reply_raises_output_error(client, create_completion, content):
    create_completion.return_value = completion_with(content)

    with pytest.raises(LLMOutputError):
        ask(client)


def test_output_error_message_says_what_was_wrong(client, create_completion):
    create_completion.return_value = completion_with('{"category":"dependency"}')

    with pytest.raises(LLMOutputError, match="Field required") as captured:
        ask(client)

    assert "cause" in str(captured.value)


def test_no_choices_raises_output_error(client, create_completion):
    create_completion.return_value = SimpleNamespace(choices=[])

    with pytest.raises(LLMOutputError, match="no choices"):
        ask(client)


def test_bad_request_counts_as_unusable_reply(client, create_completion):
    sdk_error = BadRequestError(
        "Generated JSON does not match the expected schema.",
        response=httpx.Response(400, request=httpx.Request("POST", GROQ_URL)),
        body=None,
    )
    create_completion.side_effect = sdk_error

    with pytest.raises(
        LLMOutputError, match="does not match the expected schema"
    ) as captured:
        ask(client)

    assert captured.value.__cause__ is sdk_error


def test_connection_failure_raises_request_error(client, create_completion):
    sdk_error = APIConnectionError(request=httpx.Request("POST", GROQ_URL))
    create_completion.side_effect = sdk_error

    with pytest.raises(LLMError, match="Groq request failed") as captured:
        ask(client)

    # A plain LLMError, NOT the "unusable reply" subclass: retrying will not help.
    assert type(captured.value) is LLMError
    assert captured.value.__cause__ is sdk_error
