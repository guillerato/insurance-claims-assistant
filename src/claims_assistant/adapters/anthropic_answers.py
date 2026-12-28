"""One structured answer from Claude: the part that every LLM adapter shares (ADR-0007).

Who retries what:

- The SDK retries temporary failures (connection, timeout, 408, 409, 429 and 5xx), twice per answer.
- This module asks once more after an unusable answer. A refusal is final.

One limit covers all of it, waits included: 30 s by default. The SDK's own settings are not enough,
because it waits as long as a `retry-after` header says.

Each adapter turns the errors of this module into those of its own interface.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import cast

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import Message, RefusalStopDetails, TextBlock, Usage
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from pydantic import ConfigDict, ValidationError

from claims_assistant.adapters.llm_usage import LlmUsage, usage_of
from claims_assistant.domain.base import DomainModel

logger = logging.getLogger(__name__)

ANSWERS = 2  # the first one and one more if it is not usable
SDK_RETRIES = 2


class LlmAnswer(DomainModel):
    """Base of the JSON asked of a model."""

    # Validation errors are logged, and the input could repeat what the policyholder wrote.
    model_config = ConfigDict(hide_input_in_errors=True)


@dataclass(frozen=True)
class Answered[T: LlmAnswer]:
    """A valid answer, and what it used together with any unusable one before it."""

    value: T
    usage: LlmUsage


class LlmError(Exception):
    """There is no answer. `usage` is what was spent, if any answer arrived."""

    def __init__(self, message: str, *, usage: LlmUsage | None = None) -> None:
        super().__init__(message)
        self.usage = usage


class LlmUnavailable(LlmError):  # noqa: N818 (matches ClassifierUnavailable)
    """The LLM failed, rejected the request or did not answer in time, or there is no API key."""


class LlmInvalidAnswer(LlmError):  # noqa: N818 (matches ClassifierInvalidAnswer)
    """The LLM answered twice, but neither answer was usable."""


class LlmRefused(LlmError):  # noqa: N818 (matches ClassifierRefused)
    """The LLM declined to answer. `category` is the reason the API gives, if any."""

    def __init__(self, category: str | None, *, usage: LlmUsage | None = None) -> None:
        super().__init__(f"the LLM refused to answer (category: {category})", usage=usage)
        self.category = category


class _UnusableAnswer(Exception):  # noqa: N818 (internal: never leaves this module)
    """The answer cannot be used, but another one could be."""


class _AnswerWithoutUsage(_UnusableAnswer):
    """It does not say what it used either, and it may have been billed."""


class AnthropicAnswers[T: LlmAnswer]:
    """Asks the Messages API for answers of one type. The caller owns `client`.

    `client` is `None` when there is no API key. Do not build one without passing the key: the SDK
    would look for other credentials on the machine. `timeout` limits a whole `ask`.
    """

    def __init__(self, client: AsyncAnthropic | None, answer: type[T], *, timeout: float) -> None:
        self._client = client and client.with_options(timeout=timeout / 2, max_retries=SDK_RETRIES)
        self._answer = answer
        self._timeout = timeout

    async def ask(self, request: MessageCreateParamsNonStreaming) -> Answered[T]:
        """Return the first usable answer, or raise an `LlmError`."""
        if self._client is None:
            raise LlmUnavailable("ANTHROPIC_API_KEY is not set")
        spent: LlmUsage | None = None
        uncounted = False  # whether any answer came without its usage
        problem = ""
        try:
            async with asyncio.timeout(self._timeout):
                for _ in range(ANSWERS):
                    try:
                        message = await _send(self._client, request)
                        usage = usage_of(message)
                        if uncounted:
                            usage = usage.without_cost()
                        spent = usage if spent is None else spent.plus(usage)
                        if message.stop_reason == "refusal":
                            details = message.stop_details
                            category = (
                                details.category
                                if isinstance(details, RefusalStopDetails)
                                else None
                            )
                            raise LlmRefused(category, usage=spent)
                        return Answered(_read_answer(message, self._answer), spent)
                    except _UnusableAnswer as error:
                        problem = str(error)
                        if isinstance(error, _AnswerWithoutUsage):
                            uncounted = True
                            spent = spent and spent.without_cost()
                        logger.warning("unusable answer from %s: %s", request["model"], problem)
        except TimeoutError as error:
            raise LlmUnavailable(f"no usable answer in {self._timeout} s", usage=spent) from error
        except anthropic.AnthropicError as error:
            raise LlmUnavailable(f"{type(error).__name__}: {error}", usage=spent) from error
        raise LlmInvalidAnswer(f"{ANSWERS} unusable answers: {problem}", usage=spent)


def schema_of(answer: type[LlmAnswer]) -> dict[str, object]:
    """Return the JSON schema to send in `output_config.format`."""
    return cast("dict[str, object]", _without_notes(anthropic.transform_schema(answer)))


def _without_notes(schema: object) -> object:
    """Drop titles and descriptions: they are our docstrings, and the prompt explains every value.

    An answer cannot have a field called `title` or `description`, which this would drop too.
    """
    if isinstance(schema, dict):
        return {
            key: _without_notes(value)
            for key, value in schema.items()
            if key not in {"title", "description"}
        }
    if isinstance(schema, list):
        return [_without_notes(item) for item in schema]
    return schema


async def _send(client: AsyncAnthropic, request: MessageCreateParamsNonStreaming) -> Message:
    """Send the request, and check what `usage_of` reads.

    The SDK does not validate a response: it can be a proxy's page, and any field can be missing or
    have another type.
    """
    try:
        message: object = await client.messages.create(**request)
    except ValueError as error:  # the SDK lets a JSON error out as it is
        raise _AnswerWithoutUsage("the response is not JSON") from error
    if not isinstance(message, Message) or not isinstance(getattr(message, "usage", None), Usage):
        raise _AnswerWithoutUsage("the response is not a message")
    if not isinstance(getattr(message, "model", None), str):
        raise _AnswerWithoutUsage("the response does not name its model")
    if not (_is_count(message.usage.input_tokens) and _is_count(message.usage.output_tokens)):
        raise _AnswerWithoutUsage("the response does not say how many tokens it used")
    return message


def _is_count(value: object) -> bool:
    return isinstance(value, int) and value >= 0


def _read_answer[T: LlmAnswer](message: Message, answer: type[T]) -> T:
    # With any other stop reason, such as `max_tokens`, the JSON may be cut or break the schema.
    if message.stop_reason != "end_turn":
        raise _UnusableAnswer(f"stop reason {message.stop_reason}")
    content: object = message.content
    blocks = content if isinstance(content, list) else []
    texts = [block.text for block in blocks if isinstance(block, TextBlock)]
    if not texts:
        raise _UnusableAnswer("no text")
    try:
        return answer.model_validate_json(texts[-1])
    except ValidationError as error:
        raise _UnusableAnswer(str(error)) from error
