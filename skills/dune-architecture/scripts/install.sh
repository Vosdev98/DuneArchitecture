#!/bin/sh
# Copies one stack's templates into a project. Never overwrites a file that is already there.
# Usage: install.sh <python|node|react|next|electron|swift|cpp> <project-dir> <project-name>
set -eu

[ $# -eq 3 ] || { sed -n '3s/^# //p' "$0" >&2; exit 1; }
stack=$1 target=$2 project=$3
templates=$(cd "$(dirname "$0")/../templates" && pwd)
conf="$templates/$stack/stack.conf"

[ -f "$conf" ] || { echo "Unknown stack: $stack" >&2; exit 1; }
[ -d "$target" ] || { echo "No such folder: $target" >&2; exit 1; }
printf '%s\n' "$project" | grep -Eq '^[a-z][a-z0-9-]*$' ||
  { echo "Project name must be lowercase letters, digits and dashes: $project" >&2; exit 1; }

work=$(mktemp)
trap 'rm -f "$work"' EXIT

value() { sed -n "s/^$1=//p" "$conf" | sed 's/[\\&|]/\\&/g'; }
dune=$(value DUNE) run=$(value RUN) test=$(value TEST) typecheck=$(value TYPECHECK)
runtime=$(value RUNTIME)

fill() {
  sed -e "/{{LAYOUT}}/r $templates/$stack/layout.md" -e '/{{LAYOUT}}/d' "$1" |
    sed -e "s|{{DUNE}}|$dune|g" -e "s|{{RUN}}|$run|g" -e "s|{{TEST}}|$test|g" \
      -e "s|{{TYPECHECK}}|$typecheck|g" -e "s|{{PROJECT}}|$project|g"
}

append_missing() {
  added=no
  [ -z "$(tail -c 1 "$2")" ] || echo >> "$2"
  while IFS= read -r line; do
    grep -qxF -- "$line" "$2" || { printf '%s\n' "$line" >> "$2"; added=yes; }
  done < "$1"
  [ "$added" = no ] || echo "extended $3"
}

place() {
  dest="$target/$2"
  mkdir -p "$(dirname "$dest")"
  fill "$1" > "$work"
  if [ ! -e "$dest" ]; then
    cat "$work" > "$dest"
    echo "created  $2"
  elif cmp -s "$work" "$dest"; then
    :
  else
    case "$2" in
      .gitignore | .gitattributes) append_missing "$work" "$dest" "$2" ;;
      *)
        cat "$work" > "$dest.dune-new"
        echo "MERGE    $2  <-  $2.dune-new"
        ;;
    esac
  fi
}

place_tree() {
  (cd "$1" && find . -type f ! -name stack.conf ! -name layout.md | sort) | while IFS= read -r file; do
    file=${file#./}
    place "$1/$file" "$(printf '%s' "$file" | sed -e 's#^dot-#.#' -e 's#^feature/#.claude/skills/new-feature/template/#' -e 's#\.template\.md$#.md#')"
  done
}

place_tree "$templates/common"
place_tree "$templates/$stack"
place "$templates/tools/dune-rules.json" scripts/dune-rules.json
place "$templates/tools/settings.$runtime.json" .claude/settings.json
if [ "$runtime" = node ]; then
  place "$templates/tools/dune.mjs" scripts/dune.mjs
else
  place "$templates/tools/dune.py" scripts/dune.py
  place "$templates/tools/dune.sh" scripts/dune.sh
fi
echo "Still to write by hand: {{SUMMARY}} in CLAUDE.md"
