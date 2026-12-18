"""A, B 방식 테스트가 같이 쓰는 프롬프트, 도구 정의, 스트림/대화 처리 함수."""

import json
from dataclasses import dataclass, field

MAX_TOKENS = 4096

# ── 프롬프트 ──────────────────────────────────────────────
COUNT_PROMPT = "1부터 10까지 한 줄에 하나씩 숫자만 써줘."
ONE_CITY = "서울 날씨 알려줘."
TWO_CITIES = "서울과 부산 날씨를 알려줘. 두 도시를 동시에 조회해."
# 두 도시를 조회한 뒤 결과를 비교해야 답할 수 있다 → 멀티턴 tool 루프
COMPARE_CITIES = "서울과 부산 중 지금 더 따뜻한 곳은 어디야? get_weather 도구로 확인해서 답해줘."
# 생각할 거리가 있는 문제 (답: 17, 52, 87) → thinking 블록이 나올 가능성이 높다
THINKING_PROMPT = (
    "1부터 100 사이에서 7로 나누면 나머지가 3이고 5로 나누면 나머지가 2인 수를 모두 구해. "
    "마지막 줄에 답만 쉼표로 구분해서 써."
)
# 도구 인자를 정하기 전에 계산이 필요하다 (3개 → 홀수 → 부산). 그래서 tool 을 부르는 턴에
# thinking 블록이 실린다. COMPARE_CITIES 같은 단순 조회는 effort=high 에서도 thinking 없이
# 바로 도구를 불러서, thinking 이 낀 tool 멀티턴을 시험하지 못한다.
THINK_THEN_TOOL = (
    "1부터 100 사이에서 7로 나누면 나머지가 3이고 5로 나누면 나머지가 2인 수의 개수를 구해. "
    "개수가 홀수면 부산, 짝수면 서울의 날씨를 get_weather 로 조회해서 알려줘."
)

# ── 가짜 도구 ─────────────────────────────────────────────
_WEATHER = {
    "서울": "맑음, 기온 3도",
    "seoul": "맑음, 기온 3도",
    "부산": "흐림, 기온 8도",
    "busan": "흐림, 기온 8도",
}


def get_weather(city: str) -> str:
    return _WEATHER.get(city.strip().lower(), "정보 없음")


_WEATHER_SCHEMA = {
    "type": "object",
    "properties": {"city": {"type": "string", "description": "도시 이름"}},
    "required": ["city"],
}
_WEATHER_DESCRIPTION = "도시의 현재 날씨를 조회한다."

# 같은 도구를 두 형식으로 정의한다. 형식 차이 자체가 LiteLLM 이 번역하는 대상이다.
OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": _WEATHER_DESCRIPTION,
            "parameters": _WEATHER_SCHEMA,
        },
    }
]
ANTHROPIC_TOOLS = [
    {
        "name": "get_weather",
        "description": _WEATHER_DESCRIPTION,
        "input_schema": _WEATHER_SCHEMA,
    }
]


def user(text: str) -> list[dict]:
    return [{"role": "user", "content": text}]


def text_of(message) -> str:
    """Anthropic 응답에서 text 블록만 이어 붙인다."""
    return "".join(block.text for block in message.content if block.type == "text")


# ── 스트림 수집 ───────────────────────────────────────────
@dataclass
class OpenAIStream:
    content: str = ""
    content_chunks: int = 0
    tool_calls: dict[int, dict] = field(default_factory=dict)  # index → {id, name, arguments}
    finish_reason: str | None = None
    usage: object | None = None


def collect_openai_stream(stream) -> OpenAIStream:
    """OpenAI chunk 를 하나의 응답으로 모은다. tool 인자는 index 별로 이어 붙인다."""
    result = OpenAIStream()
    for chunk in stream:
        if chunk.usage:
            result.usage = chunk.usage
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        delta = choice.delta
        if delta.content:
            result.content += delta.content
            result.content_chunks += 1
        for part in delta.tool_calls or []:
            call = result.tool_calls.setdefault(part.index, {"id": None, "name": None, "arguments": ""})
            if part.id:
                call["id"] = part.id
            if part.function and part.function.name:
                call["name"] = part.function.name
            if part.function and part.function.arguments:
                call["arguments"] += part.function.arguments
        if choice.finish_reason:
            result.finish_reason = choice.finish_reason
    return result


def read_sse(response) -> list[tuple[str | None, str]]:
    """httpx 스트리밍 응답을 (event 이름, data) 목록으로 읽는다."""
    events, name = [], None
    for line in response.iter_lines():
        if line.startswith("event:"):
            name = line[len("event:"):].strip()
        elif line.startswith("data:"):
            events.append((name, line[len("data:"):].strip()))
            name = None
    return events


# ── tool 루프 (멀티턴) ────────────────────────────────────
# API 는 대화를 기억하지 않으므로, 매 요청에 지난 대화 전체를 다시 보낸다.
# 두 함수 모두 (마지막 응답, thinking 블록이 실려 있던 tool 턴 수) 를 돌려준다.


def openai_tool_loop(client, model, messages, *, keep_extensions: bool, max_turns: int = 4):
    """keep_extensions=False 면 OpenAI 표준 필드만 돌려보낸다 (범용 클라이언트, OpenCode 방식).
    True 면 LiteLLM 확장 필드(thinking_blocks 등)까지 그대로 돌려보낸다."""
    thinking_turns = 0
    for _ in range(max_turns):
        response = client.chat.completions.create(
            model=model, max_tokens=MAX_TOKENS, tools=OPENAI_TOOLS, messages=messages
        )
        message = response.choices[0].message
        if not message.tool_calls:
            return response, thinking_turns
        if getattr(message, "thinking_blocks", None):
            thinking_turns += 1
        if keep_extensions:
            messages.append(message.model_dump(exclude_none=True))
        else:
            messages.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {"name": call.function.name, "arguments": call.function.arguments},
                        }
                        for call in message.tool_calls
                    ],
                }
            )
        for call in message.tool_calls:
            city = json.loads(call.function.arguments)["city"]
            messages.append({"role": "tool", "tool_call_id": call.id, "content": get_weather(city)})
    raise AssertionError(f"{max_turns}턴 안에 tool 루프가 끝나지 않았다")


THINKING_TYPES = ("thinking", "redacted_thinking")


def anthropic_tool_loop(client, model, messages, *, keep_thinking: bool, max_turns: int = 4):
    """keep_thinking=True 면 응답 content 를 그대로 돌려보낸다 (정석).
    False 면 thinking 블록을 빼고 돌려보낸다 (thinking 을 모르는 클라이언트를 흉내 냄)."""
    thinking_turns = 0
    for _ in range(max_turns):
        response = client.messages.create(
            model=model, max_tokens=MAX_TOKENS, tools=ANTHROPIC_TOOLS, messages=messages
        )
        if response.stop_reason != "tool_use":
            return response, thinking_turns
        content = response.content
        if any(block.type in THINKING_TYPES for block in content):
            thinking_turns += 1
        if not keep_thinking:
            content = [block for block in content if block.type not in THINKING_TYPES]
        messages.append({"role": "assistant", "content": content})
        messages.append(
            {
                "role": "user",
                # 병렬 호출의 결과는 모두 한 user 메시지에 담는다
                "content": [
                    {"type": "tool_result", "tool_use_id": block.id, "content": get_weather(block.input["city"])}
                    for block in content
                    if block.type == "tool_use"
                ],
            }
        )
    raise AssertionError(f"{max_turns}턴 안에 tool 루프가 끝나지 않았다")
