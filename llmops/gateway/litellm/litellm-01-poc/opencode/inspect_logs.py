"""run.sh 가 남긴 시나리오 시간대별로 LiteLLM 요청 로그를 모아 요약한다.

OpenCode 가 게이트웨이에 실제로 무엇을 보냈는지 확인하는 용도다.
  - 요청 수, 스트리밍 여부, 실패 여부
  - 입력 토큰 중 prompt cache 에서 읽은 비율
  - 모델이 thinking 을 냈는지, 다음 요청에 그 thinking 을 돌려보냈는지
  - 실제로 답한 모델 (별칭이나 fallback 뒤의 모델)

    uv run python opencode/inspect_logs.py opencode/runs/<시각>

요청 본문은 config.yaml 의 store_prompts_in_spend_logs 가 켜져 있어야 남는다.
"""

import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
from dotenv import dotenv_values

POC = Path(__file__).resolve().parents[1]
URL = "http://localhost:4000"
HEADERS = {"Authorization": f"Bearer {dotenv_values(POC / '.env')['LITELLM_MASTER_KEY']}"}
THINKING_TYPES = {"thinking", "redacted_thinking"}


def get(path: str, **params):
    response = httpx.get(f"{URL}{path}", params=params, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()


def list_requests(start: str, end: str) -> list[dict]:
    rows, page = [], 1
    while True:
        result = get("/spend/logs/v2", start_date=start, end_date=end, page=page, page_size=100)
        rows += result["data"]
        if page >= result["total_pages"]:
            return rows
        page += 1


def detail(request_id: str) -> dict:
    result = get("/spend/logs", request_id=request_id)
    return result[0] if isinstance(result, list) else result


def wait_for_logs(windows: list[dict]) -> None:
    """LiteLLM 은 spend log 를 모아서 DB 에 쓰므로, 마지막 시나리오 로그가 보일 때까지 기다린다."""
    last = windows[-1]
    for _ in range(30):
        if list_requests(last["start"], last["end"]):
            time.sleep(10)  # 같은 묶음의 나머지가 쓰일 시간
            return
        time.sleep(5)
    print("경고: 마지막 시나리오의 로그가 아직 없다. 잠시 뒤 다시 실행하세요.")


def has_thinking(message: dict) -> bool:
    """assistant 메시지에 thinking 이 실려 있는지. 두 형식을 모두 본다."""
    if message.get("thinking_blocks") or message.get("reasoning_content") or message.get("reasoning"):
        return True
    content = message.get("content")
    return isinstance(content, list) and any(block.get("type") in THINKING_TYPES for block in content)


def response_has_thinking(log: dict) -> bool:
    response = log.get("response") or {}
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except json.JSONDecodeError:
            return False
    if response.get("choices"):  # OpenAI 형식
        return has_thinking(response["choices"][0].get("message") or {})
    return any(block.get("type") in THINKING_TYPES for block in response.get("content") or [])


def summarize(logs: list[dict]) -> dict:
    sent_back = with_thinking = assistant_turns = 0
    prompt = cache_read = cache_write = 0
    options, failures = set(), []
    for log in logs:
        request = log.get("proxy_server_request") or {}
        usage = (log.get("metadata") or {}).get("usage_object") or {}
        details = usage.get("prompt_tokens_details") or {}
        prompt += usage.get("prompt_tokens") or 0
        cache_read += details.get("cached_tokens") or usage.get("cache_read_input_tokens") or 0
        cache_write += details.get("cache_creation_tokens") or usage.get("cache_creation_input_tokens") or 0
        with_thinking += response_has_thinking(log)
        for message in request.get("messages") or []:
            if message.get("role") == "assistant":
                assistant_turns += 1
                sent_back += has_thinking(message)
        for key in ("thinking", "reasoning_effort", "temperature", "tool_choice"):
            if key in request:
                options.add(f"{key}={json.dumps(request[key], ensure_ascii=False)}")
        if log.get("status") != "success":
            error = (log.get("metadata") or {}).get("error_information") or {}
            failures.append(str(error.get("error_message") or error)[:200])
    served = Counter(str(log.get("model") or "?").removeprefix("anthropic/") for log in logs)
    return {
        "requests": len(logs),
        "served_models": dict(served),
        "streamed": sum(bool((log.get("proxy_server_request") or {}).get("stream")) for log in logs),
        "failures": failures,
        "prompt_tokens": prompt,
        "cache_read": cache_read,
        "cache_write": cache_write,
        "responses_with_thinking": with_thinking,
        "assistant_turns_sent": assistant_turns,
        "assistant_turns_with_thinking": sent_back,
        "options": sorted(options),
    }


def main(run_dir: Path) -> None:
    with open(run_dir / "windows.tsv") as f:
        windows = list(csv.DictReader(f, delimiter="\t"))
    wait_for_logs(windows)

    report = {}
    print(f"{'방식/시나리오':38} {'요청':>4} {'스트림':>5} {'실패':>4} {'입력토큰':>9} {'캐시읽음':>7} "
          f"{'응답thinking':>12} {'돌려보낸 thinking':>16}  실제 모델")
    for window in windows:
        logs = [detail(row["request_id"]) for row in list_requests(window["start"], window["end"])]
        summary = summarize(logs)
        key = f"{window['provider']}/{window['scenario']}"
        report[key] = summary
        ratio = f"{summary['cache_read'] / summary['prompt_tokens']:.0%}" if summary["prompt_tokens"] else "-"
        print(
            f"{key:38} {summary['requests']:>4} {summary['streamed']:>5} {len(summary['failures']):>4} "
            f"{summary['prompt_tokens']:>9} {ratio:>7} {summary['responses_with_thinking']:>12} "
            f"{summary['assistant_turns_with_thinking']:>7}/{summary['assistant_turns_sent']:<8}  "
            + " ".join(f"{model}×{count}" for model, count in summary["served_models"].items())
        )
        for failure in summary["failures"]:
            print(f"    실패: {failure}")
    options = sorted({option for summary in report.values() for option in summary["options"]})
    if options:
        print("\nOpenCode 가 보낸 옵션:")
        for option in options:
            print(f"  {option}")

    (run_dir / "llm_requests.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
