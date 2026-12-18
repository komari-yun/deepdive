"""A 방식 멀티턴: 대화 기록(tool_calls, role=tool)이 Anthropic 형식으로 번역되는지."""

import json

from helpers import COMPARE_CITIES, MAX_TOKENS, OPENAI_TOOLS, get_weather, openai_tool_loop, user


def test_tool_roundtrip(openai_client, model):
    """OpenCode 같은 범용 클라이언트처럼 OpenAI 표준 필드만 돌려보내는 경우.

    단순 조회라 보통 thinking 블록이 생기지 않는다. thinking 이 낀 경우는 test_thinking.py 에서 본다.
    """
    response, _ = openai_tool_loop(openai_client, model, user(COMPARE_CITIES), keep_extensions=False)
    assert response.choices[0].finish_reason == "stop"
    assert "부산" in response.choices[0].message.content


def test_context_memory(openai_client, model):
    """직접 만든 대화 기록에서 앞 턴의 내용을 참조하는지."""
    messages = [
        {"role": "user", "content": "서울 날씨 알려줘."},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "get_weather", "arguments": json.dumps({"city": "서울"}, ensure_ascii=False)},
                }
            ],
        },
        # role=tool → Anthropic 에서는 role=user 안의 tool_result 블록
        {"role": "tool", "tool_call_id": "call_1", "content": get_weather("서울")},
        {"role": "assistant", "content": "서울은 맑고 기온은 3도입니다."},
        {"role": "user", "content": "방금 날씨를 알려준 도시 이름을 영어로만 답해줘."},
    ]
    response = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, tools=OPENAI_TOOLS, messages=messages
    )
    assert "seoul" in response.choices[0].message.content.lower()
