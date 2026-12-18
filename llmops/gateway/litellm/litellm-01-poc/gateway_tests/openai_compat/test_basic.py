"""A 방식 기본 호출: Anthropic 응답이 OpenAI 형식으로 번역되는지."""

from helpers import MAX_TOKENS, user


def test_chat_completion(openai_client, model):
    response = openai_client.chat.completions.create(
        model=model, max_tokens=MAX_TOKENS, messages=user("한 문장으로 자기소개 해줘.")
    )
    choice = response.choices[0]
    assert choice.message.role == "assistant"
    assert choice.message.content.strip()
    assert choice.finish_reason == "stop"  # stop_reason=end_turn 의 번역
    assert response.usage.prompt_tokens > 0  # input_tokens 의 번역
    assert response.usage.completion_tokens > 0  # output_tokens 의 번역


def test_system_prompt(openai_client, model):
    # messages 안의 role=system 이 Anthropic 의 최상위 system 필드로 옮겨지는지
    response = openai_client.chat.completions.create(
        model=model,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": "모든 답변의 맨 끝에 반드시 [END] 를 붙인다."},
            {"role": "user", "content": "1 더하기 1은?"},
        ],
    )
    assert "[END]" in response.choices[0].message.content
