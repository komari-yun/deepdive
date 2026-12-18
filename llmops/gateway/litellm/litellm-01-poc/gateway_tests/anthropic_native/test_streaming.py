"""B 방식 스트리밍: Anthropic SSE 이벤트가 순서와 형식 그대로 전달되는지."""

import json

import httpx

from helpers import COUNT_PROMPT, MAX_TOKENS, read_sse, text_of, user

RAW_EVENTS = {
    "message_start",
    "content_block_start",
    "content_block_delta",
    "content_block_stop",
    "message_delta",
    "message_stop",
}


def test_stream_text(anthropic_client, model):
    with anthropic_client.messages.stream(model=model, max_tokens=MAX_TOKENS, messages=user(COUNT_PROMPT)) as stream:
        # SDK 는 원본 이벤트와 함께 text, input_json 같은 편의 이벤트도 내준다
        event_types = [event.type for event in stream]
        message = stream.get_final_message()

    raw = [name for name in event_types if name in RAW_EVENTS]
    assert raw[0] == "message_start" and raw[-1] == "message_stop"
    assert event_types.count("text") > 1, "텍스트가 여러 조각으로 나뉘어 와야 스트리밍이다"
    assert message.stop_reason == "end_turn"
    assert "10" in text_of(message)
    assert message.usage.output_tokens > 0


def test_stream_sse_format(anthropic_target, model):
    # OpenCode(@ai-sdk/anthropic)는 자체 파서로 SSE 를 읽으므로 wire 형식을 본다.
    base_url, api_key = anthropic_target
    body = {"model": model, "max_tokens": MAX_TOKENS, "stream": True, "messages": user(COUNT_PROMPT)}
    with httpx.stream(
        "POST",
        f"{base_url}/v1/messages",
        json=body,
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        timeout=180,
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = read_sse(response)

    names = [name for name, _ in events]
    assert names[0] == "message_start" and names[-1] == "message_stop"
    for name, payload in events:
        assert json.loads(payload)["type"] == name, "event: 이름과 data 의 type 이 같아야 한다"
