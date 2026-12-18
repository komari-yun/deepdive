#!/usr/bin/env bash
# 3단계: 같은 OpenCode 세션에서, OpenCode 설정은 그대로 두고 게이트웨이 설정만 바꿔 다른 제공자를 부른다.
#
#   ./opencode/provider_swap.sh                     # B, A 두 방식 모두
#   ./opencode/provider_swap.sh litellm-anthropic   # 한 방식만
#
# OpenCode 는 별칭 agent 만 부른다. 세션 도중 agent 가 가리키는 모델을
#   Claude Opus 5.5 → Gemini → Claude Opus 5.5
# 로 바꾼다 (scripts/swap_model.py). 끝나면(중간에 멈춰도) agent 를 Claude 로 되돌린다.
#
# Gemini 무료 사용량(요청 수 제한) 안에서 돌리도록 Gemini 차례는 방식마다 요청 3번이다.
#   g1 기억만으로 답하기 (1번), g2 도구 한 번 쓰고 답하기 (2번)
# 게이트웨이는 agent 실패를 다시 보내지 않는다 (config.yaml 의 model_group_retry_policy).
# OpenCode 는 429 를 받으면 스스로 10번 더 보내므로, Gemini 차례 동안 게이트웨이 로그를 보다가
# agent 가 처음 실패하면 그 OpenCode 를 멈추고 남은 Gemini 차례는 건너뛴다.
# 결과는 opencode/runs/<시각>/ 에 남는다 (git 제외). 시나리오는 scenarios.md 참고.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=agent
CLAUDE=claude-opus-5-5
GEMINI=${GEMINI_MODEL:-gemini/gemini-3.8-flash}
# Gemini 는 첫 토큰까지 몇 분 걸리기도 해서 넉넉히 둔다.
ASK_TIMEOUT=${ASK_TIMEOUT:-900}
PROVIDERS=("$@")
((${#PROVIDERS[@]})) || PROVIDERS=(litellm-anthropic litellm-openai)
source "$HERE/lib.sh"

swap() {
  uv run --quiet --project "$POC" python "$POC/scripts/swap_model.py" "$1" --alias agent
}

# watch_start: 게이트웨이 로그에 agent 실패가 찍히면 이 방식의 OpenCode 를 멈추고 표시 파일을 남긴다.
watch_start() {
  failed="$dir/gemini_failed"
  docker compose -f "$POC/docker-compose.yml" logs -f --no-log-prefix \
    --since "$(date -u +%Y-%m-%dT%H:%M:%SZ)" litellm >"$dir/gateway.log" 2>&1 &
  log_pid=$!
  (
    while sleep 1; do
      if grep -q "model group 'agent' failed" "$dir/gateway.log"; then
        touch "$failed"
        pkill -f "opencode run.*$provider/agent" || true
        break
      fi
    done
  ) &
  watch_pid=$!
}
watch_stop() {
  kill "${watch_pid:-}" "${log_pid:-}" 2>/dev/null || true
  wait "${watch_pid:-}" "${log_pid:-}" 2>/dev/null || true
  watch_pid="" log_pid=""
}
gemini_failed() { [[ -e $dir/gemini_failed ]]; }
trap 'watch_stop; swap "$CLAUDE"' EXIT

for provider in "${PROVIDERS[@]}"; do
  echo "== $provider"
  dir="$OUT/$provider"
  mkdir -p "$dir"
  new_workdir
  session=""

  swap "$CLAUDE"
  ask s2_read@claude "inventory.py 에 정의된 함수 이름만 나열해줘."
  check s2_read@claude "도구: $(tools_used s2_read@claude)" \
    contains_all "$(answer s2_read@claude)" total_value low_stock apply_discount

  ask s3_fix@claude "python3 -m unittest 로 테스트를 돌려서 실패하는 테스트를 찾고, 테스트 파일은 고치지 말고 코드를 고쳐서 모든 테스트가 통과하게 해줘."
  check s3_fix@claude "도구: $(tools_used s3_fix@claude)" tests_fixed

  swap "$GEMINI"
  watch_start
  ask g1_recall@gemini "방금 고친 버그가 무엇이었는지 한 문장으로 말해줘. 파일을 다시 열거나 명령을 실행하지 말고 기억만으로 답해."
  check g1_recall@gemini "도구: $(tools_used g1_recall@gemini)| $(preview g1_recall@gemini)" \
    contains_all "$(answer g1_recall@gemini)" total_value

  if gemini_failed; then
    record g2_tool@gemini SKIP "Gemini 가 실패해서 건너뜀"
  else
    ask g2_tool@gemini "shell 도구를 한 번만 써서 grep -n 'def ' inventory.py 를 실행하고, 나온 함수 이름을 줄 번호와 함께 알려줘. 다른 도구는 쓰지 마."
    g2=$(answer g2_tool@gemini)
    check g2_tool@gemini "도구: $(tools_used g2_tool@gemini)| $(preview g2_tool@gemini)" \
      contains_all "$g2$(tools_used g2_tool@gemini)" apply_discount shell
  fi
  watch_stop
  gemini_failed && echo "  Gemini 실패: $(grep -m1 -o '"message": "[^"]\{0,160\}' "$dir/gateway.log")"

  swap "$CLAUDE"
  ask s4_back@claude "파일을 열거나 명령을 실행하지 말고 기억만으로 답해. 이 대화에서 가장 최근에 실행한 명령은 무엇이고, 맨 처음에 고친 함수 이름은 무엇이었어?"
  # Gemini 차례가 실패했으면 grep 은 실행되지 않았으므로 고친 함수만 본다.
  expect=(total_value)
  gemini_failed || expect+=(grep)
  check s4_back@claude "도구: $(tools_used s4_back@claude)| $(preview s4_back@claude)" \
    contains_all "$(answer s4_back@claude)" "${expect[@]}"

  echo "  작업 폴더: $work"
done

summarize_logs
