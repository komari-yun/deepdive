"""ops_tests 가 같이 쓰는 요청 함수와 응답 읽기."""

import json

import httpx

# 클라이언트가 부르는 이름. 실제 모델은 scripts/swap_model.py 로 바꾼다.
ALIAS = "claude"
SHORT = [{"role": "user", "content": "한 단어로 답해: 안녕"}]


def served(response: httpx.Response) -> str:
    """실제로 답한 모델. 응답 본문의 model 은 별칭일 수 있어서 LiteLLM 헤더를 본다."""
    return response.headers.get("x-litellm-model-name", "").removeprefix("anthropic/")


def attempted_fallbacks(response: httpx.Response) -> int:
    return int(response.headers.get("x-litellm-attempted-fallbacks") or 0)


def attempted_retries(response: httpx.Response) -> int:
    return int(response.headers.get("x-litellm-attempted-retries") or 0)


def message(client: httpx.Client, model: str, **extra) -> httpx.Response:
    """B 방식으로 짧은 요청 하나."""
    return client.post("/v1/messages", json={"model": model, "max_tokens": 32, "messages": SHORT, **extra})


def chat(client: httpx.Client, model: str, **extra) -> httpx.Response:
    """A 방식으로 짧은 요청 하나."""
    return client.post("/v1/chat/completions", json={"model": model, "max_tokens": 32, "messages": SHORT, **extra})


def stream_start(client: httpx.Client, model: str, **extra) -> tuple[httpx.Response, dict]:
    """B 방식 스트림을 열어 message_start 이벤트의 message 를 돌려준다. 나머지는 읽고 버린다."""
    body = {"model": model, "max_tokens": 32, "messages": SHORT, "stream": True, **extra}
    start = {}
    with client.stream("POST", "/v1/messages", json=body) as response:
        for line in response.iter_lines():
            if line.startswith("data:"):
                event = json.loads(line.removeprefix("data:"))
                if event.get("type") == "message_start":
                    start = event["message"]
    return response, start
