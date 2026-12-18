import pytest
from pydantic import BaseModel

from app.llm.client import LLMError, LLMOutputError
from app.llm.fake import FakeLLMClient


class Demo(BaseModel):
    category: str
    confidence: float


GOOD = '{"category": "dependency", "confidence": 0.9}'


def ask(fake):
    return fake.generate_json(system="sys", user="usr", schema=Demo)


def test_returns_a_validated_object():
    fake = FakeLLMClient([GOOD])

    result = ask(fake)

    assert isinstance(result, Demo)
    assert result.category == "dependency"
    assert result.confidence == 0.9


def test_replies_are_used_in_order():
    fake = FakeLLMClient(
        [GOOD, '{"category": "lint", "confidence": 0.5}']
    )

    assert ask(fake).category == "dependency"
    assert ask(fake).category == "lint"


def test_invalid_reply_raises_output_error_with_details():
    fake = FakeLLMClient(['{"category": "dependency"}'])

    with pytest.raises(LLMOutputError, match="Field required"):
        ask(fake)


def test_exception_reply_is_raised():
    boom = LLMError("network down")
    fake = FakeLLMClient([boom])

    with pytest.raises(LLMError) as captured:
        ask(fake)

    assert captured.value is boom


def test_bad_reply_then_good_reply_supports_retry_tests():
    fake = FakeLLMClient(["not json", GOOD])

    with pytest.raises(LLMOutputError):
        ask(fake)
    assert ask(fake).category == "dependency"


def test_calls_are_recorded():
    fake = FakeLLMClient([GOOD])

    ask(fake)

    assert fake.calls == [{"system": "sys", "user": "usr"}]


def test_running_out_of_replies_fails_loudly():
    fake = FakeLLMClient([])

    with pytest.raises(AssertionError, match="no replies left"):
        ask(fake)
