"""B 방식 기본 호출: /v1/messages 가 Anthropic 형식 그대로 오가는지."""

from helpers import MAX_TOKENS, text_of, user


def test_message(anthropic_client, model):
    response = anthropic_client.messages.create(
        model=model, max_tokens=MAX_TOKENS, messages=user("한 문장으로 자기소개 해줘.")
    )
    assert response.stop_reason == "end_turn"
    assert text_of(response).strip()
    assert response.usage.input_tokens > 0
    assert response.usage.output_tokens > 0


def test_system_prompt(anthropic_client, model):
    response = anthropic_client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system="모든 답변의 맨 끝에 반드시 [END] 를 붙인다.",
        messages=user("1 더하기 1은?"),
    )
    assert "[END]" in text_of(response)
