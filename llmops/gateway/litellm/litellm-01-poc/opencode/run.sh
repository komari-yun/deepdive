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
POC=$(dirname "$HERE")
MODEL=claude-opus-5-5
PROVIDERS=("$@")
((${#PROVIDERS[@]})) || PROVIDERS=(litellm-openai litellm-anthropic)

LITELLM_API_KEY=$(sed -n 's/^LITELLM_API_KEY=//p' "$POC/.env" | tail -n 1)
[[ -n $LITELLM_API_KEY ]] || {
  echo "error: $POC/.env 에 LITELLM_API_KEY 가 없습니다" >&2
  exit 1
}
export LITELLM_API_KEY
# 백그라운드 서비스는 이 환경 변수들을 모르므로 --standalone 으로 매번 따로 띄운다.
export OPENCODE_CONFIG="$HERE/opencode.json"

OUT="$HERE/runs/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
printf 'provider\tscenario\tstart\tend\n' >"$OUT/windows.tsv"
printf 'provider\tscenario\tresult\tdetail\n' >"$OUT/summary.tsv"

utc_now() { date -u '+%Y-%m-%d %H:%M:%S'; }

# ask NAME PROMPT: 현재 세션에 메시지를 보내고 이벤트를 NAME.jsonl 로 남긴다.
# session 이 비어 있으면 새 세션을 만들고, 만든 세션 id 를 session 에 담는다.
ask() {
  local name=$1 prompt=$2 start code=0
  local args=(--standalone --auto --format json -m "$provider/$MODEL")
  if [[ -n $session ]]; then
    args+=(--session "$session")
  else
    args+=(--archived --title "litellm-poc $provider $name")
  fi
  start=$(utc_now)
  (cd "$work" && opencode run "${args[@]}" "$prompt") >"$dir/$name.jsonl" 2>"$dir/$name.err" || code=$?
  printf '%s\t%s\t%s\t%s\n' "$provider" "$name" "$start" "$(utc_now)" >>"$OUT/windows.tsv"
  session=$(jq -r 'select(.sessionID) | .sessionID' "$dir/$name.jsonl" | head -n 1)
  ((code == 0)) || echo "  $name: opencode 종료 코드 $code (자세한 내용: $dir/$name.err)"
}

answer() { jq -r 'select(.type == "text") | .part.text' "$dir/$1.jsonl"; }
# 답 앞부분 40자. 글자 단위로 자르도록 jq 를 쓴다 (head -c 는 한글을 바이트 중간에서 자른다).
preview() { answer "$1" | jq -Rrs '.[0:40] | gsub("\\s+"; " ")'; }
tools_used() { jq -r 'select(.part.tool) | .part.tool' "$dir/$1.jsonl" | sort | uniq -c | awk '{printf "%s×%s ", $2, $1}'; }

record() { # record SCENARIO PASS|FAIL DETAIL
  printf '%s\t%s\t%s\t%s\n' "$provider" "$1" "$2" "$3" >>"$OUT/summary.tsv"
  printf '  %-22s %-4s %s\n' "$1" "$2" "$3"
}

check() { # check SCENARIO DETAIL CONDITION...
  local name=$1 detail=$2
  shift 2
  if "$@"; then record "$name" PASS "$detail"; else record "$name" FAIL "$detail"; fi
}

contains_all() { # contains_all TEXT WORD...
  local text=$1 word
  shift
  for word; do [[ $text == *"$word"* ]] || return 1; done
}

tests_fixed() {
  (cd "$work" && python3 -m unittest -q >/dev/null 2>&1) &&
    git -C "$work" diff --quiet -- test_inventory.py
}

for provider in "${PROVIDERS[@]}"; do
  echo "== $provider"
  dir="$OUT/$provider"
  work=$(mktemp -d)/sample-repo
  mkdir -p "$dir"
  cp -R "$HERE/sample-repo" "$work"
  git -C "$work" init -q
  git -C "$work" add -A
  git -C "$work" -c user.name=poc -c user.email=poc@example.invalid commit -qm init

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

echo
echo "LiteLLM 요청 로그 요약 (로그가 DB에 쓰일 때까지 잠시 기다림)"
uv run --quiet --project "$POC" python "$HERE/inspect_logs.py" "$OUT"
echo
echo "결과: $OUT"
