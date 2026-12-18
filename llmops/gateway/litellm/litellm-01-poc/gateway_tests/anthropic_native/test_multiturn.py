"""B 방식 멀티턴: tool_use / tool_result 가 오가는 대화 기록이 그대로 전달되는지."""

from helpers import (
    ANTHROPIC_TOOLS,
    COMPARE_CITIES,
    MAX_TOKENS,
    anthropic_tool_loop,
    get_weather,
    text_of,
    user,
)


def test_tool_roundtrip(anthropic_client, model):
    """응답 content 를 thinking 블록까지 그대로 돌려보내는 정석 방식."""
    response, _ = anthropic_tool_loop(anthropic_client, model, user(COMPARE_CITIES), keep_thinking=True)
    assert response.stop_reason == "end_turn"
    assert "부산" in text_of(response)


def test_context_memory(anthropic_client, model):
    """직접 만든 대화 기록에서 앞 턴의 내용을 참조하는지."""
    messages = [
        {"role": "user", "content": "서울 날씨 알려줘."},
        {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "toolu_1", "name": "get_weather", "input": {"city": "서울"}}],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": get_weather("서울")}],
        },
        {"role": "assistant", "content": "서울은 맑고 기온은 3도입니다."},
        {"role": "user", "content": "방금 날씨를 알려준 도시 이름을 영어로만 답해줘."},
    ]
    response = anthropic_client.messages.create(
        model=model, max_tokens=MAX_TOKENS, tools=ANTHROPIC_TOOLS, messages=messages
    )
    assert "seoul" in text_of(response).lower()
