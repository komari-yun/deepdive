"""A 방식에서 thinking 처리.

Claude Opus 5.5 는 thinking 을 끌 수 없다. OpenAI 형식에는 thinking 블록 자리가 없어서
LiteLLM 은 reasoning_content, thinking_blocks 라는 자체 확장 필드로 돌려준다.
범용 OpenAI 클라이언트(OpenCode 의 @ai-sdk/openai-compatible 포함)는 이 필드를 모르므로
돌려보내지 않는다. 그래도 tool 멀티턴이 이어지는지가 A 방식의 핵심 위험이다.
"""

from helpers import MAX_TOKENS, THINK_THEN_TOOL, THINKING_PROMPT, openai_tool_loop, user


def test_thinking_fields_exposed(openai_client, model):
    response = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, messages=user(THINKING_PROMPT)
    )
    message = response.choices[0].message
    blocks = getattr(message, "thinking_blocks", None)
    assert blocks, "thinking 블록이 LiteLLM 확장 필드(thinking_blocks)로 와야 한다"
    assert all(block.get("signature") for block in blocks if block.get("type") == "thinking")
    assert "52" in message.content and "87" in message.content


def test_tool_roundtrip_with_thinking_blocks(openai_client, model):
    """LiteLLM 확장 필드까지 그대로 돌려보내는 경우 (LiteLLM 을 아는 클라이언트)."""
    response, thinking_turns = openai_tool_loop(
        openai_client, model, user(THINK_THEN_TOOL), keep_extensions=True
    )
    assert thinking_turns > 0, "tool 턴 응답에 thinking_blocks 가 실려 와야 한다"
    assert response.choices[0].finish_reason == "stop"
    assert "8도" in response.choices[0].message.content


def test_tool_roundtrip_without_thinking_blocks(openai_client, model):
    """OpenAI 표준 필드만 돌려보내는 경우 (OpenCode 방식). thinking 블록이 대화 기록에서 빠진다."""
    response, _ = openai_tool_loop(openai_client, model, user(THINK_THEN_TOOL), keep_extensions=False)
    assert response.choices[0].finish_reason == "stop"
    assert "8도" in response.choices[0].message.content


def test_reasoning_effort(openai_client, model):
    # OpenAI 의 reasoning_effort 를 LiteLLM 이 Opus 5.5 에 맞는 값으로 바꾸는지.
    # (Opus 5.5 는 thinking budget_tokens 를 400 으로 거절하고 effort 만 받는다)
    response = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, reasoning_effort="low", messages=user("1 더하기 1은?")
    )
    assert "2" in response.choices[0].message.content
