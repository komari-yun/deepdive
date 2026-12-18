"""A 방식 스트리밍: Anthropic SSE 이벤트가 OpenAI chunk 로 실시간 번역되는지."""

import json

import httpx

from helpers import COUNT_PROMPT, MAX_TOKENS, collect_openai_stream, read_sse, user


def test_stream_text(openai_client, model):
    stream = openai_client.chat.completions.create(
        model=model,
        max_tokens=MAX_TOKENS,
        stream=True,
        stream_options={"include_usage": True},
        messages=user(COUNT_PROMPT),
    )
    result = collect_openai_stream(stream)
    assert result.content_chunks > 1, "텍스트가 여러 조각으로 나뉘어 와야 스트리밍이다"
    assert "10" in result.content
    assert result.finish_reason == "stop"
    assert result.usage and result.usage.completion_tokens > 0, "include_usage 면 사용량이 와야 한다"


def test_stream_sse_format(gateway_url, gateway_key, model):
    # OpenCode(AI SDK)는 openai 파이썬 SDK 가 아니라 자체 파서로 SSE 를 읽으므로 wire 형식을 본다.
    body = {"model": model, "max_tokens": MAX_TOKENS, "stream": True, "messages": user(COUNT_PROMPT)}
    with httpx.stream(
        "POST",
        f"{gateway_url}/v1/chat/completions",
        json=body,
        headers={"Authorization": f"Bearer {gateway_key}"},
        timeout=180,
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = read_sse(response)

    data = [payload for _, payload in events]
    assert data[-1] == "[DONE]", "스트림은 data: [DONE] 으로 끝나야 한다"
    for payload in data[:-1]:
        assert json.loads(payload)["object"] == "chat.completion.chunk"
