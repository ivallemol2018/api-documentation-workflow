#!/usr/bin/env bash
# Procesa un repositorio y deja su resultado en $OUTPUT_DIR/results/<repo>.json
# Uso: process-repository.sh <repo>
# Requiere: GH_TOKEN, ORG, TARGET_API_STYLE, OUTPUT_DIR

set -uo pipefail

REPO="$1"
RESULTS_DIR="$OUTPUT_DIR/results"
LOGS_DIR="$OUTPUT_DIR/logs"

mkdir -p "$RESULTS_DIR" "$LOGS_DIR"

# Un log por repositorio evita mezclar la salida de ejecuciones en paralelo
exec > "$LOGS_DIR/$REPO.log" 2>&1

write_result() {
  jq -nc \
    --arg repository "$REPO" \
    --arg status "$1" \
    --arg reason "${2:-}" \
    --arg title "${3:-}" \
    '{repository: $repository, title: $title, status: $status, reason: $reason}' \
    > "$RESULTS_DIR/$REPO.json"
}

# Garantiza un resultado aunque el script termine de forma inesperada
trap '[ -f "$RESULTS_DIR/$REPO.json" ] || write_result failed "Error inesperado procesando el repositorio"' EXIT

echo "Procesando repositorio: $REPO"

#if ! PROPERTIES=$(gh api "repos/$ORG/$REPO/properties/values" 2>&1); then
#  REASON="No se pudieron leer las custom properties: $(echo "$PROPERTIES" | tail -n 1)"
#  echo "❌ $REASON"
#  write_result failed "$REASON"
#  exit 0
#fi

#get_property() {
#  echo "$PROPERTIES" | jq -r --arg name "$1" \
#    '.[] | select(.property_name==$name) | .value // empty'
#}

#API_STYLE=$(get_property "api_style")
#API_TYPE=$(get_property "api_type")
#API_EXPOSURE=$(get_property "api_exposure")
API_STYLE = "rest"
API_TYPE  = "business"
API_EXPOSURE = "internal"


echo "api_style : ${API_STYLE:-<undefined>}"
echo "api_type  : ${API_TYPE:-<undefined>}"
echo "exposure  : ${API_EXPOSURE:-<undefined>}"

if [ "${API_STYLE:-}" != "$TARGET_API_STYLE" ]; then
  echo "⏭️ Omitido: api_style != $TARGET_API_STYLE"
  write_result skipped "api_style != $TARGET_API_STYLE"
  exit 0
fi

if [ "${API_TYPE:-}" = "subgraph" ]; then
  CONTRACT_DIR="design"
else
  CONTRACT_DIR="api"
fi

CONTRACT_PATH="$CONTRACT_DIR/$REPO.yaml"
CONTRACT_BRANCH="design"

API_TITLE=$(
  gh api \
    -H "Accept: application/vnd.github.raw" \
    "repos/$ORG/$REPO/contents/$CONTRACT_PATH?ref=$CONTRACT_BRANCH" 2>/dev/null \
    | yq '.info.title' 2>/dev/null || true
)

echo "title     : ${API_TITLE:-<undefined>} ($CONTRACT_BRANCH:$CONTRACT_PATH)"

if [ -z "${API_TITLE:-}" ] || [ "$API_TITLE" = "null" ]; then
  REASON="No se pudo leer info.title de $CONTRACT_PATH"
  echo "❌ $REASON"
  write_result failed "$REASON"
  exit 0
fi

echo "✅ Repositorio elegible"

if SCRIPT_OUTPUT=$(python .github/scripts/inventory/metadata-inventory-api.py \
    --title "$API_TITLE" \
    --style "$(echo "$API_STYLE" | tr '[:lower:]' '[:upper:]')" \
    --exposure "${API_EXPOSURE:-}" \
    --repository-name "$REPO" \
    --repository-owner "$ORG" \
    --output "$OUTPUT_DIR/$REPO.yaml" 2>&1)
then
  echo "✅ Metadata generada"
  write_result success "" "$API_TITLE"
else
  REASON=$(echo "$SCRIPT_OUTPUT" | tail -n 1)
  echo "❌ Error generando metadata: $REASON"
  write_result failed "$REASON" "$API_TITLE"
fi

exit 0
