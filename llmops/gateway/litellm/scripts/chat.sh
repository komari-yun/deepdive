#!/usr/bin/env bash
# LiteLLM 게이트웨이를 통해 Claude를 호출한다.
# 모델이 게이트웨이에 없으면 ANTHROPIC_API_KEY로 먼저 등록한다.
#
#   ./scripts/chat.sh
#   ./scripts/chat.sh "한 문장으로 자기소개 해줘"
#   MODEL=claude-haiku-5-5 ./scripts/chat.sh "안녕"
#
# 아래 값은 환경 변수에서 먼저 찾고, 없으면 ../.env에서 읽는다.
#   LITELLM_MASTER_KEY  필수. 모델 조회와 등록에 사용
#   ANTHROPIC_API_KEY   모델을 처음 등록할 때만 필요
#   LITELLM_API_KEY     선택. 채팅 호출에 쓸 virtual key (기본값: master key)
#   LITELLM_URL         선택. 기본값 http://localhost:4000
set -euo pipefail

ENV_FILE="$(cd "$(dirname "$0")/.." && pwd)/.env"

setting() {
  local name=$1 value=${!1:-}
  if [[ -z $value && -f $ENV_FILE ]]; then
    value=$(sed -n "s/^${name}=//p" "$ENV_FILE" | tail -n 1)
    value=${value%$'\r'}
    value=${value#[\"\']}
    value=${value%[\"\']}
  fi
  printf '%s' "$value"
}

die() {
  echo "error: $*" >&2
  exit 1
}

# request KEY PATH [curl 옵션...]
# 키가 프로세스 목록(ps)에 보이지 않도록 헤더는 파일 디스크립터로 넘긴다.
request() {
  local key=$1 path=$2 response status
  shift 2
  response=$(curl -sS -w '\n%{http_code}' "$URL$path" \
    -H @<(printf 'Authorization: Bearer %s\n' "$key") \
    -H 'Content-Type: application/json' "$@") || die "$URL 에 연결할 수 없습니다"
  status=${response##*$'\n'}
  response=${response%$'\n'*}
  [[ $status == 2* ]] || die "$path 응답 HTTP $status: $response"
  printf '%s' "$response"
}

URL=$(setting LITELLM_URL)
URL=${URL:-http://localhost:4000}
MODEL=${MODEL:-claude-opus-5-5}
PROMPT=${1:-Say hello in five words.}

MASTER_KEY=$(setting LITELLM_MASTER_KEY)
[[ -n $MASTER_KEY ]] || die "LITELLM_MASTER_KEY가 없습니다 ($ENV_FILE)"
CHAT_KEY=$(setting LITELLM_API_KEY)
CHAT_KEY=${CHAT_KEY:-$MASTER_KEY}

models=$(request "$MASTER_KEY" /v1/models)
if ! jq -e --arg m "$MODEL" 'any(.data[]; .id == $m)' <<<"$models" >/dev/null; then
  ANTHROPIC_KEY=$(setting ANTHROPIC_API_KEY)
  [[ -n $ANTHROPIC_KEY ]] ||
    die "$MODEL 이 등록되어 있지 않습니다. $ENV_FILE 에 ANTHROPIC_API_KEY=sk-ant-... 를 추가하세요"

  echo "$MODEL 등록 중..." >&2
  ANTHROPIC_KEY=$ANTHROPIC_KEY jq -n --arg m "$MODEL" '{
    model_name: $m,
    litellm_params: {model: "anthropic/\($m)", api_key: env.ANTHROPIC_KEY}
  }' | request "$MASTER_KEY" /model/new -d @- >/dev/null
fi

answer=$(jq -n --arg m "$MODEL" --arg p "$PROMPT" '{
  model: $m,
  messages: [{role: "user", content: $p}]
}' | request "$CHAT_KEY" /v1/chat/completions -d @-)

jq -r '.choices[0].message.content' <<<"$answer"
