#!/usr/bin/env bash
# Gate de push sobre los archivos criticos del proyecto.
#
# Lo dispara el hook PreToolUse de .claude/settings.json en cada llamada a Bash.
# Si el comando es un `git push` y el push lleva cambios en alguno de los archivos
# criticos, imprime el diff (lo publicado vs. lo que esta por subir) y obliga a
# pedir confirmacion al usuario. En cualquier otro caso sale en silencio y el
# comando sigue su curso normal.
#
# Ver AGENTS.md, seccion 5.

set -u

CRITICOS=(AGENTS.md CLAUDE.md README.md)
MAX_CHARS=4000

payload=$(cat)
comando=$(printf '%s' "$payload" | jq -r '.tool_input.command // ""' 2>/dev/null) || exit 0

# Solo nos interesan los push. Cualquier otro comando pasa sin ruido.
case "$comando" in
  *"git push"*) ;;
  *) exit 0 ;;
esac

# La raiz del repo es dos niveles arriba de .claude/hooks/
raiz=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." 2>/dev/null && pwd) || exit 0
cd "$raiz" 2>/dev/null || exit 0
git rev-parse --git-dir >/dev/null 2>&1 || exit 0

# Base de comparacion: lo que el remoto ya tiene publicado.
base=$(git rev-parse --verify --quiet '@{u}' 2>/dev/null)
if [ -z "$base" ]; then
  rama=$(git rev-parse --abbrev-ref HEAD 2>/dev/null)
  base=$(git rev-parse --verify --quiet "origin/$rama" 2>/dev/null)
fi

if [ -z "$base" ]; then
  encabezado="La rama no tiene upstream todavia: este push publica los archivos criticos por primera vez."
  resumen=$(git log --oneline -- "${CRITICOS[@]}" 2>/dev/null | head -20)
  diff=""
else
  resumen=$(git diff --stat "$base" HEAD -- "${CRITICOS[@]}" 2>/dev/null)
  [ -z "$resumen" ] && exit 0   # el push no toca ningun archivo critico
  encabezado="Este push modifica archivos criticos del proyecto (anterior = lo publicado en $base, actual = HEAD)."
  diff=$(git diff "$base" HEAD -- "${CRITICOS[@]}" 2>/dev/null)
fi

if [ "${#diff}" -gt "$MAX_CHARS" ]; then
  diff="${diff:0:$MAX_CHARS}

[...diff recortado. Verlo completo con:
  git diff $base HEAD -- ${CRITICOS[*]}]"
fi

motivo="$encabezado

$resumen
$diff

Confirma el push solo si estos cambios son los que esperabas."

jq -n --arg motivo "$motivo" '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    permissionDecision: "ask",
    permissionDecisionReason: $motivo
  }
}'
exit 0
