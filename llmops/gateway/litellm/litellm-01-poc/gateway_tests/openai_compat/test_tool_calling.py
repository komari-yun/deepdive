"""A 방식 tool calling: tool_use 블록이 tool_calls 로 번역되는지."""

import json

from helpers import MAX_TOKENS, ONE_CITY, OPENAI_TOOLS, TWO_CITIES, collect_openai_stream, user


def test_tool_call(openai_client, model):
    response = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, tools=OPENAI_TOOLS, messages=user(ONE_CITY)
    )
    choice = response.choices[0]
    assert choice.finish_reason == "tool_calls"  # stop_reason=tool_use 의 번역
    call = choice.message.tool_calls[0]
    assert call.id
    assert call.function.name == "get_weather"
    # input(JSON 객체) → arguments(JSON 문자열)
    assert json.loads(call.function.arguments)["city"]


def test_tool_call_streaming(openai_client, model):
    stream = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, stream=True, tools=OPENAI_TOOLS, messages=user(ONE_CITY)
    )
    result = collect_openai_stream(stream)
    assert result.finish_reason == "tool_calls"
    call = next(iter(result.tool_calls.values()))
    assert call["id"] and call["name"] == "get_weather"
    assert json.loads(call["arguments"])["city"], "조각을 이어 붙인 arguments 가 유효한 JSON 이어야 한다"


def test_parallel_tool_calls_streaming(openai_client, model):
    stream = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, stream=True, tools=OPENAI_TOOLS, messages=user(TWO_CITIES)
    )
    result = collect_openai_stream(stream)
    calls = list(result.tool_calls.values())
    assert len(calls) >= 2, f"병렬 호출이 index 별로 구분되어야 한다 (받은 index: {list(result.tool_calls)})"
    assert len({call["id"] for call in calls}) == len(calls), "호출마다 id 가 달라야 한다"
    for call in calls:
        assert json.loads(call["arguments"])["city"]
