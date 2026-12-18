"""B 방식 tool calling: tool_use 블록이 그대로 전달되는지."""

from helpers import ANTHROPIC_TOOLS, MAX_TOKENS, ONE_CITY, TWO_CITIES, user


def tool_uses(message):
    return [block for block in message.content if block.type == "tool_use"]


def test_tool_use(anthropic_client, model):
    response = anthropic_client.messages.create(
        model=model, max_tokens=MAX_TOKENS, tools=ANTHROPIC_TOOLS, messages=user(ONE_CITY)
    )
    assert response.stop_reason == "tool_use"
    block = tool_uses(response)[0]
    assert block.id
    assert block.name == "get_weather"
    assert block.input["city"]


def test_tool_use_streaming(anthropic_client, model):
    with anthropic_client.messages.stream(
        model=model, max_tokens=MAX_TOKENS, tools=ANTHROPIC_TOOLS, messages=user(ONE_CITY)
    ) as stream:
        event_types = [event.type for event in stream]
        message = stream.get_final_message()

    assert "input_json" in event_types, "tool 입력이 input_json_delta 조각으로 와야 한다"
    assert message.stop_reason == "tool_use"
    assert tool_uses(message)[0].input["city"]


def test_parallel_tool_use_streaming(anthropic_client, model):
    with anthropic_client.messages.stream(
        model=model, max_tokens=MAX_TOKENS, tools=ANTHROPIC_TOOLS, messages=user(TWO_CITIES)
    ) as stream:
        message = stream.get_final_message()

    blocks = tool_uses(message)
    assert len(blocks) >= 2, "한 응답에 tool_use 블록이 여러 개 와야 한다"
    assert len({block.id for block in blocks}) == len(blocks)
    for block in blocks:
        assert block.input["city"]
