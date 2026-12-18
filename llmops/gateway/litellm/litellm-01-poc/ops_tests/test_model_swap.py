"""M1, M2, M4: 클라이언트 설정은 그대로 두고 별칭 `claude` 뒤의 모델만 바꿀 때.

M1, M2 는 OpenCode 처럼 대화 기록 전체를 다시 보내면서 모델을 Opus → Sonnet → Opus 로 바꾼다.
같은 일을 실제 OpenCode 세션으로 하는 것은 opencode/swap_session.sh 다.
"""

import json
import uuid

from calls import ALIAS, chat, message, served
from helpers import THINKING_PROMPT

# OpenCode 가 B 방식에서 보내는 thinking 설정과 같다. block_binding 은 이 beta 헤더가 있어야 받는다.
THINKING = {
    "type": "adaptive",
    "display": "summarized",
    "block_binding": {"prefix_mismatch_behavior": "drop_block"},
}
THINKING_BETA = {"anthropic-beta": "thinking-binding-controls-2026-08-01"}


def long_system() -> list[dict]:
    """캐시가 잡히려면 프롬프트가 최소 길이를 넘어야 해서 system 을 길게 만든다 (약 7천 토큰).

    맨 앞에 실행마다 다른 값을 넣어, 앞선 실행이 남긴 캐시를 읽지 않고 빈 캐시에서 시작한다.
    """
    text = f"실행 {uuid.uuid4()}. 너는 정확한 계산 도우미다. 참고 규칙: " + "숫자는 항상 아라비아 숫자로 쓴다. " * 300
    return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]


def test_swap_applies_to_next_request(alias, messages_api):
    """재시작 없이 다음 요청부터 새 모델이 받는다."""
    assert served(message(messages_api, ALIAS)) == "claude-opus-5-5"
    alias("claude-sonnet-5-5")
    assert served(message(messages_api, ALIAS)) == "claude-sonnet-5-5"


def test_response_body_does_not_name_the_served_model(alias, messages_api, chat_api):
    """응답 본문의 model 은 별칭이다. 어떤 모델이 답했는지는 x-litellm-model-name 헤더에만 있다."""
    alias("claude-sonnet-5-5")
    b = message(messages_api, ALIAS)
    a = chat(chat_api, ALIAS)
    assert served(b) == served(a) == "claude-sonnet-5-5"
    assert b.json()["model"] == ALIAS
    assert a.json()["model"] == ALIAS


def test_inflight_stream_finishes_on_old_model(alias, messages_api):
    """스트리밍 도중에 모델을 바꿔도 이미 시작한 응답은 원래 모델로 끝까지 온다."""
    body = {
        "model": ALIAS,
        "max_tokens": 1500,
        "stream": True,
        "messages": [{"role": "user", "content": "1부터 150까지 숫자만 한 줄에 하나씩 써."}],
    }
    text, stop, swapped = [], None, False
    with messages_api.stream("POST", "/v1/messages", json=body) as response:
        assert served(response) == "claude-opus-5-5"
        for line in response.iter_lines():
            if not line.startswith("data:"):
                continue
            event = json.loads(line.removeprefix("data:"))
            if event["type"] == "content_block_delta" and event["delta"].get("type") == "text_delta":
                text.append(event["delta"]["text"])
                if not swapped and len("".join(text)) > 40:
                    alias("claude-sonnet-5-5")
                    swapped = True
            elif event["type"] == "message_delta":
                stop = event["delta"].get("stop_reason")
    assert swapped, "스트림이 너무 짧아서 도중에 바꾸지 못했다"
    numbers = "".join(text).split()
    assert stop == "end_turn" and numbers[-1] == "150"
    assert served(message(messages_api, ALIAS)) == "claude-sonnet-5-5"


def ask(messages_api, system: list[dict], messages: list[dict]) -> tuple[dict, str]:
    response = messages_api.post(
        "/v1/messages",
        headers=THINKING_BETA,
        json={"model": ALIAS, "max_tokens": 4000, "system": system, "thinking": THINKING, "messages": messages},
    )
    assert response.status_code == 200, response.text[:500]
    return response.json(), served(response)


def dropped(body: dict, reason: str) -> list[str]:
    return [t["path"] for t in body.get("input_transformations") or [] if t.get("reason") == reason]


def test_switch_model_mid_conversation(alias, messages_api):
    """M1, M2: 대화 중에 Opus → Sonnet → Opus 로 바꾼다.

    - Sonnet 은 Opus 의 thinking 을 읽지 못해 API 가 에러 없이 버린다 (model_binding_mismatch).
    - 캐시는 모델별이라 Sonnet 으로 바꾼 첫 요청은 캐시를 처음부터 다시 쓴다.
    - Opus 로 돌아오면 Opus 의 캐시를 다시 읽고, 기록 속 thinking 도 버려지지 않는다.
    """
    system = long_system()
    messages = [{"role": "user", "content": THINKING_PROMPT}]
    first, model = ask(messages_api, system, messages)
    assert model == "claude-opus-5-5"
    assert any(block["type"] == "thinking" for block in first["content"]), "첫 턴에 thinking 이 없어 시험할 수 없다"

    messages += [{"role": "assistant", "content": first["content"]}, {"role": "user", "content": "그 수들의 합은?"}]
    alias("claude-sonnet-5-5")
    second, model = ask(messages_api, system, messages)
    assert model == "claude-sonnet-5-5"
    assert dropped(second, "model_binding_mismatch") == ["messages.1.content.0"]
    assert second["usage"]["cache_read_input_tokens"] == 0
    assert second["usage"]["cache_creation_input_tokens"] > 0

    messages += [{"role": "assistant", "content": second["content"]}, {"role": "user", "content": "가장 큰 수는?"}]
    alias("claude-opus-5-5")
    third, model = ask(messages_api, system, messages)
    assert model == "claude-opus-5-5"
    assert not dropped(third, "model_binding_mismatch")
    assert third["usage"]["cache_read_input_tokens"] > 0
