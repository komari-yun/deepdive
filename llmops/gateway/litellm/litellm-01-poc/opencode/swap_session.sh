#!/usr/bin/env bash
# 3단계: 게이트웨이 뒤에서 모델이나 키를 바꿀 때 OpenCode 에서 무엇이 보이는지 확인한다 (B 방식).
#
#   ./opencode/swap_session.sh
#
# K1  키가 틀렸을 때 OpenCode 에 보이는 것
#     - 업스트림(Anthropic) 키가 틀린 경로 claude-badkey: fallback 이 대신 답한다
#     - 게이트웨이에 없는 클라이언트 키: 요청이 거절된다
# M1  한 세션 도중에 별칭 claude 뒤의 모델을 Opus 5.5 → Sonnet 5.5 로 바꾼다
# M2  다시 Opus 5.5 로 되돌린다
#
# 모델은 scripts/swap_model.py 로 바꾸고, 끝나면(중간에 멈춰도) claude 를 Opus 5.5 로 되돌린다.
# 결과는 opencode/runs/<시각>/ 에 남는다 (git 제외). 시나리오는 scenarios.md 참고.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=claude
source "$HERE/lib.sh"

swap() {
  uv run --quiet --project "$POC" python "$POC/scripts/swap_model.py" "$1" >/dev/null
  echo "  (claude → $1)"
}
first_error() { jq -rs '[.[] | select(.type == "error")][0] // empty | tostring | .[0:120]' "$dir/$1.jsonl"; }

provider=litellm-anthropic
dir="$OUT/$provider"
mkdir -p "$dir"
new_workdir
trap 'swap claude-opus-5-5' EXIT

echo "== K1: 키가 틀렸을 때"
MODEL=claude-badkey session=""
ask k1_upstream_key "파이썬에서 리스트 길이를 구하는 내장 함수 이름만 답해."
# 정상 답이 오면 키 문제가 클라이언트에게 가려진다는 뜻이다. 실제 모델은 로그 요약에서 본다.
check k1_upstream_key "$(preview k1_upstream_key)" test -n "$(answer k1_upstream_key)"

MODEL=claude-opus-5-5 session=""
LITELLM_API_KEY=sk-not-a-real-virtual-key ask k1_client_key "안녕"
check k1_client_key "$(first_error k1_client_key)" test -z "$(answer k1_client_key)"

echo "== M1, M2: 세션 도중 모델 교체"
MODEL=claude session=""
swap claude-opus-5-5
ask s2_read@opus "inventory.py 에 정의된 함수 이름만 나열해줘."
check s2_read@opus "도구: $(tools_used s2_read@opus)" \
  contains_all "$(answer s2_read@opus)" total_value low_stock apply_discount

ask s3_fix@opus "python3 -m unittest 로 테스트를 돌려서 실패하는 테스트를 찾고, 테스트 파일은 고치지 말고 코드를 고쳐서 모든 테스트가 통과하게 해줘."
check s3_fix@opus "도구: $(tools_used s3_fix@opus)" tests_fixed

swap claude-sonnet-5-5
ask s4_followup@sonnet "방금 고친 버그가 무엇이었는지 한 문장으로 말해줘. 파일을 다시 열거나 명령을 실행하지 말고 기억만으로 답해."
check s4_followup@sonnet "도구: $(tools_used s4_followup@sonnet)| $(preview s4_followup@sonnet)" \
  contains_all "$(answer s4_followup@sonnet)" total_value

swap claude-opus-5-5
ask s5_recall@opus "이 대화에서 처음에 나열한 함수 세 개의 이름과 고친 함수 이름을 말해줘. 파일을 열거나 명령을 실행하지 말고 기억만으로 답해."
check s5_recall@opus "도구: $(tools_used s5_recall@opus)| $(preview s5_recall@opus)" \
  contains_all "$(answer s5_recall@opus)" total_value low_stock apply_discount

echo "  작업 폴더: $work"
summarize_logs
