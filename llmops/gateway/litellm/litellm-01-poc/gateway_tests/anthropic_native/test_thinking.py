"""B 방식에서 thinking 처리.

Claude Opus 5.5 는 thinking 이 항상 켜져 있고(adaptive), 깊이는 output_config.effort 로만
조절한다. thinking 텍스트는 기본적으로 비어 있고 display="summarized" 를 줘야 요약이 온다.
"""

import pytest

from helpers import (
    MAX_TOKENS,
    THINK_THEN_TOOL,
    THINKING_PROMPT,
    anthropic_tool_loop,
    text_of,
    user,
)


def test_thinking_blocks_returned(anthropic_client, model):
    response = anthropic_client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        thinking={"type": "adaptive", "display": "summarized"},
        messages=user(THINKING_PROMPT),
    )
    thinking = [block for block in response.content if block.type == "thinking"]
    assert thinking, "thinking 블록이 와야 한다"
    assert thinking[0].signature
    assert thinking[0].thinking.strip(), "display=summarized 면 요약 텍스트가 있어야 한다"
    answer = text_of(response)
    assert "52" in answer and "87" in answer


def test_effort_param(anthropic_client, model):
    response = anthropic_client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        output_config={"effort": "low"},
        messages=user("1 더하기 1은?"),
    )
    assert response.stop_reason == "end_turn"
    assert "2" in text_of(response)


def test_tool_roundtrip_with_thinking(anthropic_client, model):
    """thinking 블록까지 그대로 돌려보내는 정석 방식."""
    response, thinking_turns = anthropic_tool_loop(
        anthropic_client, model, user(THINK_THEN_TOOL), keep_thinking=True
    )
    assert thinking_turns > 0, "tool 턴 응답에 thinking 블록이 실려 와야 한다"
    assert response.stop_reason == "end_turn"
    assert "8도" in text_of(response)


def test_tool_roundtrip_without_thinking(anthropic_client, model):
    """thinking 블록을 빼고 돌려보내는 경우. A 방식의 범용 클라이언트가 결국 이렇게 보낸다.

    --direct 로 돌리면 Anthropic API 자체가 이런 기록을 받아 주는지 알 수 있다.
    """
    response, thinking_turns = anthropic_tool_loop(
        anthropic_client, model, user(THINK_THEN_TOOL), keep_thinking=False
    )
    if thinking_turns == 0:
        pytest.skip("tool 턴 응답에 thinking 블록이 없어서 뺄 것이 없었다")
    assert response.stop_reason == "end_turn"
    assert "8도" in text_of(response)
