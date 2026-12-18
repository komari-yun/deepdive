#!/usr/bin/env bash
# OpenCode 시나리오를 LiteLLM 경유 A, B 방식으로 돌리고 통과 여부를 확인한다.
#
#   ./opencode/run.sh                     # 두 방식 모두
#   ./opencode/run.sh litellm-anthropic   # 한 방식만
#
# 매번 sample-repo 를 임시 폴더에 복사해서 돌리므로 원본은 바뀌지 않는다.
# 결과는 opencode/runs/<시각>/ 에 남는다 (git 제외). 시나리오는 scenarios.md 참고.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=claude-opus-5-5
PROVIDERS=("$@")
((${#PROVIDERS[@]})) || PROVIDERS=(litellm-openai litellm-anthropic)
source "$HERE/lib.sh"

for provider in "${PROVIDERS[@]}"; do
  echo "== $provider"
  dir="$OUT/$provider"
  mkdir -p "$dir"
  new_workdir

  # 1. 도구 없는 단순 질문 (새 세션)
  session=""
  ask s1_simple "파이썬 리스트 컴프리헨션을 두 문장으로 설명해줘."
  check s1_simple "$(preview s1_simple)" test -n "$(answer s1_simple)"

  # 2~4. 같은 세션에서 이어지는 작업
  session=""
  ask s2_read "inventory.py 에 정의된 함수 이름만 나열해줘."
  check s2_read "도구: $(tools_used s2_read)" contains_all "$(answer s2_read)" total_value low_stock apply_discount

  ask s3_fix "python3 -m unittest 로 테스트를 돌려서 실패하는 테스트를 찾고, 테스트 파일은 고치지 말고 코드를 고쳐서 모든 테스트가 통과하게 해줘."
  check s3_fix "도구: $(tools_used s3_fix)" tests_fixed

  ask s4_followup "방금 고친 버그가 무엇이었는지 한 문장으로 말해줘. 파일을 다시 열거나 명령을 실행하지 말고 기억만으로 답해."
  s4=$(answer s4_followup)
  check s4_followup "도구: $(tools_used s4_followup)| $(preview s4_followup)" \
    contains_all "$s4" total_value

  echo "  작업 폴더: $work"
done

summarize_logs
