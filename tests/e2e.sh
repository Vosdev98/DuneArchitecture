#!/bin/sh
# Builds a throwaway project for each stack, following the skill's own steps, and checks it end to end.
# Usage: sh tests/e2e.sh [python|node|react|next|electron|cpp|swift ...]   (default: all of them)
# Stacks whose tools are not installed are skipped and named at the end. The JavaScript stacks and the Python
# venv need network access for npm and pip. Browser checks need Playwright; Electron on Linux also needs xvfb-run.
# Set DUNE_E2E_KEEP=1 to keep the projects afterwards.
set -u

here=$(cd "$(dirname "$0")" && pwd)
skill=$(cd "$here/../skills/dune-architecture" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/dune-e2e.XXXXXX")
export NO_PROXY="localhost,127.0.0.1${NO_PROXY:+,$NO_PROXY}" no_proxy="localhost,127.0.0.1${no_proxy:+,$no_proxy}"
[ $# -gt 0 ] || set -- python node react next electron cpp swift

say() { printf '%s\n' "$*"; }
note() { say "$stack: $*" >> "$work/notes"; say "  note  $*"; }
skip() { say "  SKIP  $*"; say "$stack: skipped, $*" >> "$work/notes"; exit 3; }
fail() { say "  FAIL  $* (log: $log)"; exit 1; }

ok() {
  desc=$1; shift
  printf '\n$ %s\n' "$*" >> "$log"
  if "$@" >> "$log" 2>&1; then say "  ok    $desc"; else fail "$desc, exit $?"; fi
}

exits() {
  want=$1 desc=$2; shift 2
  printf '\n$ %s\n' "$*" >> "$log"
  "$@" >> "$log" 2>&1
  got=$?
  if [ "$got" = "$want" ] || { [ "$want" = nonzero ] && [ "$got" != 0 ]; }; then say "  ok    $desc"; else fail "$desc, exit $got, wanted $want"; fi
}

version_at_least() { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -t. -k1,1n -k2,2n -k3,3n | head -n 1)" = "$2" ]; }
conf() { sed -n "s/^$1=//p" "$skill/templates/$stack/stack.conf"; }
sh_ok() { desc=$1; shift; ok "$desc" sh -c "$*"; }

edit() {
  sed "$2" "$1" > "$work/edited" && cat "$work/edited" > "$1"
}

with_text() {
  cp "$1" "$work/saved"
  if [ "$2" = prepend ]; then { printf '%b' "$3"; cat "$work/saved"; } > "$1"; else printf '%b' "$3" >> "$1"; fi
}
restore() { cat "$work/saved" > "$1"; }

hook() {
  printf '%s' "$2" | python3 "$work/hook.py" "$dir/.claude/settings.json" "$1" "$dir"
}

kill_tree() {
  for child in $(pgrep -P "$1" 2>/dev/null); do kill_tree "$child"; done
  kill "$1" 2>/dev/null
}
start() {
  "$@" >> "$log" 2>&1 &
  echo $! >> "$work/pids.$stack"
}
stop_all() {
  [ -f "$work/pids.$stack" ] || return 0
  while read -r pid; do kill_tree "$pid"; done < "$work/pids.$stack"
  rm -f "$work/pids.$stack"
}
wait_for() {
  node -e '
    const deadline = Date.now() + 120000;
    const tryOnce = () => fetch(process.argv[1]).then(() => process.exit(0), () =>
      Date.now() > deadline ? process.exit(1) : setTimeout(tryOnce, 500));
    tryOnce();' "$1"
}

install_stack() {
  merges=$1
  printf '\n$ install.sh %s\n' "$stack" >> "$log"
  sh "$skill/scripts/install.sh" "$stack" "$dir" "demo-$stack" > "$work/install.out" 2>&1 || fail "install.sh"
  cat "$work/install.out" >> "$log"
  found=$(sed -n 's/^MERGE *\([^ ]*\) .*/\1/p' "$work/install.out" | sort | tr '\n' ' ')
  [ "$found" = "$merges" ] || fail "install.sh asked to merge '$found', expected '$merges'"
  for file in $merges; do mv "$dir/$file.dune-new" "$dir/$file"; done
  edit "$dir/CLAUDE.md" 's/{{SUMMARY}}/A throwaway project made by tests\/e2e.sh./'
  if grep -rq '{{' "$dir/CLAUDE.md" "$dir/.claude"; then fail "a {{placeholder}} is left after install"; fi
  [ "$(wc -l < "$dir/CLAUDE.md")" -lt 80 ] || fail "CLAUDE.md has 80 lines or more"
  say "  ok    install.sh, merges: ${merges:-none}"
}

standard_checks() {
  sh_ok "check passes, no features" "$DUNE check"
  sh_ok "type check, no features" "$TYPECHECK"
  sh_ok "tests, no features" "$TEST"
  [ -z "$cli" ] || sh_ok "runs, no features" "$RUN"
  sh_ok "new notes" "$DUNE new notes"
  sh_ok "new 'pay packages'" "$DUNE new 'pay packages'"
  sh_ok "check passes, two features" "$DUNE check"
  sh_ok "type check, two features" "$TYPECHECK"
  sh_ok "tests, two features" "$TEST"
  [ -z "$cli" ] || sh_ok "runs 'pay-packages'" "$RUN pay-packages | grep 'Pay packages'"

  with_text "$broken" append ''
  edit "$broken" "$broken_edit"
  exits nonzero "tests fail with a broken feature" sh -c "$TEST"
  restore "$broken"

  for case in feature-isolation timer comment; do
    case $case in
      feature-isolation) with_text "$bad" "$import_mode" "$import_text" ;;
      timer) with_text "$bad" append "$timer_text" ;;
      comment) with_text "$bad" append "$comment_text" ;;
    esac
    printf '\n$ %s check  (with a %s violation)\n' "$DUNE" "$case" >> "$log"
    sh -c "$DUNE check" > "$work/out" 2>&1
    got=$?
    cat "$work/out" >> "$log"
    if [ "$got" = 2 ] && grep -Eq "$bad:[0-9]+ \[$case\]" "$work/out"; then
      say "  ok    check exits 2 and names the line: $case"
    else
      fail "check on a $case violation exited $got without naming $bad"
    fi
    if [ "$case" = comment ]; then
      exits 2 "PostToolUse hook from settings.json exits 2" hook PostToolUse "{\"tool_input\":{\"file_path\":\"$dir/$bad\"}}"
      exits 2 "Stop hook exits 2" hook Stop '{"stop_hook_active":false}'
      exits 1 "Stop hook exits 1 when stop_hook_active" hook Stop '{"stop_hook_active":true}'
    fi
    restore "$bad"
  done
  exits 0 "PostToolUse hook exits 0 on a clean file" hook PostToolUse "{\"tool_input\":{\"file_path\":\"$dir/$bad\"}}"
}

remove_sample() {
  for path in "$@"; do rm -r "${dir:?}/$path"; done
  [ "$stack" != swift ] || sh_ok "sync after deleting a feature" "$DUNE sync"
  sh_ok "check passes after deleting a feature" "$DUNE check"
  sh_ok "type check after deleting a feature" "$TYPECHECK"
  sh_ok "tests after deleting a feature" "$TEST"
}

need_node() {
  command -v node > /dev/null && command -v npm > /dev/null || skip "needs Node 22.18 or newer and npm"
  version_at_least "$(node -p 'process.versions.node')" 22.18.0 || skip "needs Node 22.18 or newer"
}

browser() {
  mode=$1 url=$2 shot=$3 role=${4:-button}
  if [ -z "$playwright" ]; then
    note "browser check '$mode' skipped: Playwright is not installed"
    return 0
  fi
  exits 0 "browser: $mode ($url)" node "$work/click.cjs" "$mode" "$url" "$shot" "$role"
}

display() {
  if [ "$(uname)" = Linux ] && [ -z "${DISPLAY:-}" ]; then
    command -v xvfb-run > /dev/null && echo "xvfb-run -a"
  else
    echo ""
  fi
}

electron_checks() {
  show=$(display)
  if [ "$(uname)" = Linux ] && [ -z "${DISPLAY:-}" ] && [ -z "$show" ]; then
    note "Electron window checks skipped: no display and no xvfb-run"
    return 0
  fi
  sandbox=""
  [ "$(id -u)" != 0 ] || sandbox="--no-sandbox"
  electron_bin=$(node -p "require('electron')")
  start $show "$electron_bin" $sandbox --remote-debugging-port=9339 .
  ok "built app opens a debugging port" wait_for http://127.0.0.1:9339/json/version
  browser "$1" cdp:9339 "$work/shots/electron-$2-built.png"
  stop_all
  dev_sandbox=""
  [ -z "$sandbox" ] || dev_sandbox="--noSandbox"
  start $show npx electron-vite dev $dev_sandbox --remoteDebuggingPort 9340
  ok "dev app opens a debugging port" wait_for http://127.0.0.1:9340/json/version
  browser "$1" cdp:9340 "$work/shots/electron-$2-dev.png"
  stop_all
}

stack_python() {
  py=""
  for candidate in python3.14 python3.13 python3.12 python3 python; do
    if command -v "$candidate" > /dev/null && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2> /dev/null; then
      py=$candidate
      break
    fi
  done
  [ -n "$py" ] || skip "needs Python 3.12 or newer"
  export PYTHONDONTWRITEBYTECODE=1
  install_stack ""
  ok "create .venv and install ruff" sh -c "'$py' -m venv .venv && { .venv/bin/python -m pip install -q ruff || .venv/Scripts/python.exe -m pip install -q ruff; }"
  if [ -d .venv/Scripts ]; then PATH="$dir/.venv/Scripts:$PATH"; else PATH="$dir/.venv/bin:$PATH"; fi
  cli=yes bad=features/notes/entrypoint.py broken=features/notes/entrypoint.py broken_edit='s/return 0/return 1/'
  import_mode=append import_text='from features.pay_packages.entrypoint import feature as other\n'
  timer_text='import time\n\ntime.sleep(1)\n' comment_text='X = 1  # why\n'
  standard_checks
  mv features/notes/__init__.py "$work/init"
  exits nonzero "tests fail when a feature folder has no __init__.py" sh -c "$TEST"
  mv "$work/init" features/notes/__init__.py
  remove_sample features/notes
}

stack_node() {
  need_node
  install_stack ""
  ok "npm install" npm install --no-audit --no-fund
  cli=yes bad=src/features/notes/entrypoint.ts broken=src/features/notes/entrypoint.ts broken_edit='s/return 0;/return 1;/'
  import_mode=append import_text="import other from '../pay-packages/entrypoint.ts';\nexport const both = [other];\n"
  timer_text='setTimeout(() => {}, 0);\n' comment_text='// why\n'
  standard_checks
  remove_sample src/features/notes
}

stack_react() {
  need_node
  ok "create-vite react-ts" sh -c 'npm create vite@latest . -- --template react-ts < /dev/null'
  install_stack "src/main.tsx "
  ok "delete the generator's samples" rm -r src/App.tsx src/App.css src/assets public/icons.svg
  edit package.json 's#"tsc -b#"node node_modules/typescript/bin/tsc -b#'
  grep -q '"node node_modules/typescript/bin/tsc -b' package.json || fail "the build script has no 'tsc -b' to change"
  ok "npm install" npm install --no-audit --no-fund
  ok "npm install -D vitest dune-parser" npm install -D --no-audit --no-fund vitest dune-parser@npm:typescript@6
  cli="" bad=src/features/notes/entrypoint.tsx broken=src/features/notes/Notes.tsx broken_edit='s/>Notes</>Broken</'
  import_mode=append import_text="import other from '../pay-packages/entrypoint';\nexport const both = [other];\n"
  timer_text='setTimeout(() => {}, 0);\n' comment_text='// why\n'
  ok "build, no features" npm run build
  start npm run dev -- --port 5199 --strictPort
  ok "dev server starts" wait_for http://localhost:5199/
  browser empty http://localhost:5199/ "$work/shots/react-empty.png"
  standard_checks
  ok "build, two features" npm run build
  browser click http://localhost:5199/ "$work/shots/react.png"
  stop_all
  remove_sample src/features/notes
}

stack_next() {
  need_node
  ok "create-next-app" sh -c 'npx --yes create-next-app@latest . --ts --app --src-dir --import-alias "@/*" --empty --disable-git --yes < /dev/null'
  [ ! -d .git ] || fail "create-next-app ran git init"
  install_stack "src/app/layout.tsx "
  ok "npm install -D vitest, plugin-react, @types/node@22, dune-parser" npm install -D --no-audit --no-fund vitest @vitejs/plugin-react @types/node@22 dune-parser@npm:typescript@6
  grep -q '@AGENTS.md' CLAUDE.md || fail "CLAUDE.md does not import AGENTS.md"
  cli="" bad=src/features/notes/entrypoint.tsx broken=src/features/notes/entrypoint.tsx broken_edit='s/>Notes</>Broken</'
  import_mode=append import_text="import Other from '@/features/pay-packages/entrypoint';\nexport const both = [Other];\n"
  timer_text='setTimeout(() => {}, 0);\n' comment_text='// why\n'
  ok "build, no features" npm run build
  start npm run dev -- --port 3199
  ok "dev server starts" wait_for http://localhost:3199/
  browser empty http://localhost:3199/ "$work/shots/next-empty.png" link
  standard_checks
  browser click http://localhost:3199/ "$work/shots/next.png" link
  stop_all
  ok "build, two features" npm run build
  start npm start -- --port 3198
  ok "production server starts" wait_for http://localhost:3198/
  browser click http://localhost:3198/ "$work/shots/next-production.png" link
  stop_all
  remove_sample src/features/notes src/app/notes
  ok "build after deleting a feature" npm run build
}

stack_electron() {
  need_node
  install_stack ""
  ok "npm install react react-dom" npm install --no-audit --no-fund react react-dom
  ok "npm install -D electron and tools" npm install -D --no-audit --no-fund electron electron-vite vite \
    @vitejs/plugin-react typescript vitest @types/node @types/react @types/react-dom dune-parser@npm:typescript@6
  ok "download the Electron binary" node node_modules/electron/install.js
  cli="" bad=electron-renderer/features/notes/entrypoint.tsx broken=electron-renderer/features/notes/Notes.tsx
  broken_edit='s/>Notes</>Broken</' import_mode=append
  import_text="import other from '../pay-packages/entrypoint';\nexport const both = [other];\n"
  timer_text='setTimeout(() => {}, 0);\n' comment_text='// why\n'
  ok "build, no features" npm run build
  electron_checks empty none
  standard_checks
  ok "build, two features" npm run build
  electron_checks click two
  remove_sample electron-renderer/features/notes
}

stack_cpp() {
  command -v cmake > /dev/null || skip "needs CMake 3.25 or newer"
  version_at_least "$(cmake --version | sed -n 's/^cmake version \([0-9.]*\).*/\1/p')" 3.25.0 || skip "needs CMake 3.25 or newer"
  command -v c++ > /dev/null || command -v g++ > /dev/null || command -v clang++ > /dev/null || skip "needs a C++20 compiler"
  install_stack ""
  cli=yes bad=features/notes/entrypoint.cpp broken=features/notes/entrypoint.cpp broken_edit='s/return 0;/return 1;/'
  import_mode=append import_text='#include "../pay_packages/entrypoint.cpp"\n'
  timer_text='#include <thread>\nvoid wait_a_bit() { std::this_thread::sleep_for(std::chrono::seconds(1)); }\n'
  comment_text='// why\n'
  standard_checks
  mkdir -p core/host
  printf '#pragma once\n\nint now();\n' > core/host/clock.h
  with_text "$bad" prepend '#include "core/host/clock.h"\n'
  exits nonzero "compiler rejects a private core/host header in a feature" sh -c "$TYPECHECK"
  restore "$bad"
  rm core/host/clock.h
  if command -v clang-tidy > /dev/null; then
    sh_ok "clang-tidy with .clang-tidy" "clang-tidy -p build features/*/*.cpp core/client/*.cpp main.cpp"
  else
    note "clang-tidy not installed, .clang-tidy not checked"
  fi
  remove_sample features/notes
}

stack_swift() {
  command -v swift > /dev/null || skip "needs Swift 6"
  version_at_least "$(swift --version 2>&1 | sed -n 's/.*Swift version \([0-9.]*\).*/\1/p' | head -n 1)" 6.0 ||
    skip "needs Swift 6"
  install_stack ""
  cli=yes bad=Sources/Features/Notes/Entrypoint.swift broken=Sources/Features/Notes/Entrypoint.swift
  broken_edit='s/let name = "notes"/let name = "broken"/' import_mode=prepend import_text='import PayPackages\n'
  timer_text='func waitABit() async throws { try await Task.sleep(nanoseconds: 1) }\n' comment_text='// why\n'
  standard_checks
  remove_sample Sources/Features/Notes Tests/NotesTests
}

command -v python3 > /dev/null || { say "tests/e2e.sh needs python3 to run the hook commands."; exit 1; }
mkdir -p "$work/shots"
: > "$work/notes"
cat > "$work/hook.py" <<'EOF'
import json, os, subprocess, sys
settings, event, project = sys.argv[1:4]
hook = json.load(open(settings, encoding="utf-8"))["hooks"][event][0]["hooks"][0]
fill = lambda text: text.replace("${CLAUDE_PROJECT_DIR}", project)
command = [fill(hook["command"]), *map(fill, hook["args"])] if "args" in hook else ["sh", "-c", hook["command"]]
env = dict(os.environ, CLAUDE_PROJECT_DIR=project)
sys.exit(subprocess.run(command, env=env, cwd=os.path.expanduser("~")).returncode)
EOF
cat > "$work/click.cjs" <<'EOF'
const { chromium } = require('playwright');
const [mode, url, shot, role] = process.argv.slice(2);
const visibleHeading = (page, name) => page.locator('h1:visible', { hasText: name }).waitFor({ timeout: 30000 });
(async () => {
  const cdp = url.startsWith('cdp:') ? `http://127.0.0.1:${url.slice(4)}` : null;
  const browser = cdp ? await chromium.connectOverCDP(cdp) : await chromium.launch();
  let page = cdp ? null : await browser.newPage({ viewport: { width: 900, height: 500 } });
  for (let tries = 0; !page && tries < 100; tries++) {
    page = browser.contexts().flatMap((context) => context.pages()).find((p) => !p.url().startsWith('devtools'));
    if (!page) await new Promise((resolve) => setTimeout(resolve, 200));
  }
  if (!page) throw new Error('no window found');
  const errors = [];
  page.on('pageerror', (error) => errors.push(String(error)));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
  if (cdp) await page.reload({ waitUntil: 'load' });
  else await page.goto(url, { waitUntil: 'load' });
  if (mode === 'empty') {
    await page.getByText('No features yet.').waitFor({ timeout: 30000 });
  } else {
    for (const name of ['Pay packages', 'Notes', 'Pay packages']) {
      await page.getByRole(role, { name, exact: true }).click();
      await visibleHeading(page, name);
    }
  }
  if (cdp) {
    const version = await page.evaluate(() => window.host.appVersion());
    if (version !== '0.1.0') throw new Error(`window.host.appVersion() returned ${version}`);
    if (await page.evaluate(() => typeof require) !== 'undefined') throw new Error('the renderer can call require');
  }
  await page.screenshot({ path: shot });
  if (errors.length) throw new Error(`console errors: ${errors.join(' | ')}`);
  console.log(`${mode}: ok, screenshot ${shot}`);
  await browser.close();
})().catch((error) => { console.error(error); process.exit(1); });
EOF
playwright=""
if command -v node > /dev/null && (cd "$work" && node -e "require('playwright')" 2> /dev/null); then playwright=yes; fi

passed="" failed="" skipped=""
for stack in "$@"; do
  say "== $stack"
  dir="$work/$stack" log="$work/$stack.log"
  mkdir -p "$dir"
  (
    trap stop_all EXIT
    cd "$dir" || exit 1
    DUNE=$(conf DUNE) RUN=$(conf RUN) TEST=$(conf TEST) TYPECHECK=$(conf TYPECHECK)
    "stack_$stack"
  )
  case $? in
    0) passed="$passed $stack" ;;
    3) skipped="$skipped $stack" ;;
    *) failed="$failed $stack" ;;
  esac
done

say ""
say "Passed: ${passed:- none}"
say "Failed: ${failed:- none}"
say "Skipped: ${skipped:- none}"
if [ -s "$work/notes" ]; then say "Notes:"; sed 's/^/  /' "$work/notes"; fi
if [ -n "$failed" ] || [ "${DUNE_E2E_KEEP:-}" = 1 ]; then
  say "Projects, logs and screenshots are in $work"
else
  say "Removed $work. Set DUNE_E2E_KEEP=1 to keep the projects, logs and screenshots."
  rm -rf "$work"
fi
[ -z "$failed" ]
