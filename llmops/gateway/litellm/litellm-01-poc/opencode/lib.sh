# run.sh 와 swap_session.sh 가 같이 쓰는 설정과 함수. 직접 실행하지 않고 source 한다.
#
# source 하기 전에 정할 것:  HERE (opencode 폴더), MODEL
# source 하면 정해지는 것:   POC, OUT (결과 폴더), LITELLM_API_KEY, OPENCODE_CONFIG
# ask 를 부르기 전에 정할 것: provider, dir (이벤트를 남길 폴더), work (작업 폴더), session

POC=$(dirname "$HERE")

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

# new_workdir: sample-repo 를 임시 폴더에 복사해 git 저장소로 만들고 work 에 담는다.
new_workdir() {
  work=$(mktemp -d)/sample-repo
  cp -R "$HERE/sample-repo" "$work"
  git -C "$work" init -q
  git -C "$work" add -A
  git -C "$work" -c user.name=poc -c user.email=poc@example.invalid commit -qm init
}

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
  local runner=(opencode run "${args[@]}" "$prompt")
  # ASK_TIMEOUT(초)이 있으면 그 시간이 지나면 멈춘다. OpenCode 가 실패를 계속 다시 보내는 것을 막는다.
  [[ -z ${ASK_TIMEOUT:-} ]] || runner=(perl -e 'alarm shift; exec @ARGV' "$ASK_TIMEOUT" "${runner[@]}")
  start=$(utc_now)
  (cd "$work" && "${runner[@]}") >"$dir/$name.jsonl" 2>"$dir/$name.err" || code=$?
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

# summarize_logs: 결과 폴더의 시간대별로 LiteLLM 요청 로그를 모아 요약한다.
summarize_logs() {
  echo
  echo "LiteLLM 요청 로그 요약 (로그가 DB에 쓰일 때까지 잠시 기다림)"
  uv run --quiet --project "$POC" python "$HERE/inspect_logs.py" "$OUT"
  echo
  echo "결과: $OUT"
}
