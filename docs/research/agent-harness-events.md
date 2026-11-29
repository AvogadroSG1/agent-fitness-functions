# Agent harness events: what a hook or plugin can do after an edit lands and before the next one

Ticket: `calm-poc-1ub0.3`. Retrieved 2026-11-29. Harness versions installed on the research machine:
Claude Code 2.1.326, codex-cli 0.172.0, OpenCode 2.4.1, omp 19.3.0. Pi is not installed here.

Cell markers used throughout:

- **[D]** documented in the harness's own documentation or source (URL given).
- **[O]** observed in this repository's code (`path:line` given).
- **[U]** unknown: no primary source found.

The two capabilities the effort needs: **(a)** a signal that an edit has actually landed on disk;
**(b)** a way to warn or block the next change.

## Direct answers

### 1. Which events can a hook or plugin subscribe to?

| Harness | After an edit lands | Before a tool call | Session start |
|---|---|---|---|
| Claude Code | `PostToolUse` (per successful tool call), `PostToolBatch` (once per parallel batch), `FileChanged` (filesystem watcher, literal watched filenames only) **[D]** | `PreToolUse` **[D][O]** | `SessionStart` **[D]** |
| Codex CLI | `PostToolUse` (matcher `apply_patch`, `Edit` or `Write` for file edits; `Bash` for shell) **[D]** | `PreToolUse` **[D][O]**, `PermissionRequest` **[D]** | `SessionStart` **[D]** |
| OpenCode V2 | `ctx.tool.hook("execute.after")`; public event `filesystem.changed` via `ctx.event.subscribe()` **[D]** | `ctx.tool.hook("execute.before")`, `ctx.permission.hook("evaluate")` **[D]** | none as a hook; plugin `setup(ctx)` runs at plugin load **[D]** |
| OpenCode V1 (what this repo ships) | `tool.execute.after`; events `file.edited`, `file.watcher.updated` **[D]** | `tool.execute.before` **[D][O]** | event `session.created` **[D]** |
| Pi | `tool_result`, `tool_execution_end`, `turn_end` **[D]**; or the replaced `edit`/`write` tool's own `writeFile` returning **[O]** | `tool_call` **[D][O]** | `session_start` **[D]** |
| omp | `tool_result`, `tool_execution_end` **[D][O]** | `tool_call` **[D][O]** | `session_start` **[D][O]** |

### 2. Can it warn or block the next tool call; what payload and time budget?

All five harnesses can **block** the next tool call from a pre-tool event, and all five can **warn**
(put text in front of the model) from a post-tool event. None can undo an edit that already landed.
Details are in the per-harness table below. Time budgets differ sharply:

- Claude Code: 600 s default per command hook, configurable; a timed-out `PreToolUse` hook does **not** block unless `onFailure: "block"` is set **[D]**.
- Codex: 600 s default, configurable **[D]**; behaviour of a timed-out local `PreToolUse` command hook is **[U]**.
- OpenCode: no hook time limit documented **[U]**.
- Pi: no handler time limit documented **[U]**; a `tool_call` handler that throws blocks the tool **[D]**.
- omp: `tool_call` has 30 s (`extensionHandlers.toolCallTimeoutMs`), errors and timeouts block (fail-closed); most other handlers 30 s **[D]**.

### 3. Config hook entry, plugin/extension, or both?

| Harness | Mechanism | Where |
|---|---|---|
| Claude Code | Config hook entry (also plugin-bundled `hooks/hooks.json`) **[D]** | `.claude/settings.json` **[O]** |
| Codex CLI | Config hook entry (`hooks.json` or `[hooks]` in `config.toml`; also plugin-bundled) **[D]** | `.codex/hooks.json` **[O]** |
| OpenCode | Plugin only **[D]** | `.opencode/plugins/agent-fitness-functions.js` **[O]** |
| Pi | Extension only **[D]** | `.pi/extensions/agent-fitness-functions/index.ts` **[O]** |
| omp | Extension (legacy hook factories are loaded as extensions) **[D]** | `.omp/extensions/agent-fitness-functions/index.ts` **[O]** |

### Headline findings

1. **Capability (a) exists everywhere for edits made through the harness's edit tools, and nowhere reliably for edits made by a shell command.** A `sed -i` run through the shell tool shows up only as a post-`Bash`/`bash` event with no file list. Only Claude Code (`FileChanged`, limited to a declared watch list of literal filenames) and OpenCode (`filesystem.changed` event) expose a watcher-based signal.
2. **Capability (b) is already wired on all five**: the existing pre-tool integrations block. What is missing is only a post-edit subscription. omp already subscribes to `tool_result` (`hooks/omp-extension.ts:182`), and Pi already knows the exact moment of the write (`hooks/pi-extension.ts:36`).
3. **The shipped OpenCode plugin is V1-shaped, and OpenCode's V2 docs say "V1 plugin implementations do not run in V2."** The installed OpenCode here is 2.4.1. Whether the product's OpenCode integration currently fires at all was not tested (see Unverified).
4. **Codex skips new or changed non-managed hooks until the user trusts them in `/hooks`.** Any new `PostToolUse` entry the installer adds will be inert until reviewed.

## Per-harness table

### Claude Code

Source: <https://code.claude.com/docs/en/hooks.md> (sections named below).

| Cell | Finding | Status |
|---|---|---|
| Event for (a) | `PostToolUse`: "Runs immediately after a tool completes successfully"; matches on tool name like `PreToolUse` (§PostToolUse). Does **not** fire for `Edit\|Write` matchers "when a `Bash` command or a process outside Claude Code rewrites the same file". `PostToolBatch`: once after every call in a parallel batch resolves, before the next model request; no matcher. `FileChanged`: filesystem watcher, fires "no matter what changed the file"; the matcher is split on `\|` into **literal filenames** in the working directory (regex not useful); extra paths via `watchPaths` returned from `SessionStart`/`CwdChanged`/`FileChanged` hooks (§FileChanged). | D |
| Event for (b) | `PreToolUse` ("Before a tool call executes. Can block it"). | D; O `internal/client/client.go:884-902` |
| Block or warn | `PreToolUse`: exit 2 or `hookSpecificOutput.permissionDecision: "deny"` blocks; `additionalContext` warns (§PreToolUse decision control, §Exit code 2 behavior per event). `PostToolUse`: cannot block ("the tool already ran"); `decision: "block"` adds `reason` next to the tool result; `additionalContext` warns; exit 2 shows stderr to Claude. `PostToolBatch`: `additionalContext` warns; `decision: "block"`/exit 2 **stops the agentic loop** before the next model call. `FileChanged`: no decision control; only `systemMessage` to the user, nothing reaches the model. | D |
| Payload | JSON on stdin. Common: `session_id`, `transcript_path`, `cwd`, `permission_mode`, `hook_event_name`. `PreToolUse`: `tool_name`, `tool_input` (`Write`: `file_path`, `content`; `Edit`: `file_path`, `old_string`, `new_string`, `replace_all`). `PostToolUse` adds `tool_response` (e.g. `{filePath, type: "create"}`), `tool_use_id`, `duration_ms`. `PostToolBatch`: `tool_calls[]` with serialized results. `FileChanged`: `file_path` (absolute), `event` (`change`/`add`/`unlink`). | D; O `hooks/pre-tool-use.sh:293-296` reads `tool_input.file_path` |
| Time limit | `timeout` in seconds per hook; default 600 for `command`/`http`/`mcp_tool`. Timed-out `PreToolUse` hook "doesn't block the tool call" unless `onFailure: "block"`. After a `Ctrl+Enter` interrupt, `PostToolUse` hooks get 10 s. `async: true` runs in background, cannot block, output delivered next turn. (§Common fields, §Timeouts, §PostToolUse after an interrupt) | D. This repo sets no `timeout`/`onFailure`: O `internal/client/client.go:921-929` |
| Mechanism | Config hook entry in `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, managed settings; also plugin `hooks/hooks.json`, skill/subagent frontmatter (§Hook locations). | D; O `.claude/settings.json` |
| Session start | `SessionStart` (cannot block; can add context, return `watchPaths`). | D |

### OpenAI Codex CLI

Source: <https://developers.openai.com/codex/hooks> (redirects to <https://learn.chatgpt.com/docs/hooks.md> as of retrieval).

| Cell | Finding | Status |
|---|---|---|
| Event for (a) | `PostToolUse`: "runs after supported tools produce output, including Bash, `apply_patch`, MCP tool calls". For file edits the matcher may be `apply_patch`, `Edit` or `Write`; the input still reports `tool_name: "apply_patch"`. For Bash it also runs after non-zero exits. No filesystem-watch event exists in the event list. | D |
| Event for (b) | `PreToolUse` (Bash, `apply_patch`, MCP, other local function tools); `PermissionRequest` only when an approval would be asked. | D; O `.codex/hooks.json`, `internal/client/client.go:698-712` |
| Block or warn | `PreToolUse`: deny via `permissionDecision: "deny"`, legacy `decision: "block"`, or exit 2 + stderr; warn via `hookSpecificOutput.additionalContext` or `systemMessage`. `PostToolUse`: `decision: "block"` or exit 2 does not undo; "Codex records the feedback, replaces the tool result with that feedback, and continues the model"; `additionalContext` warns; `continue: false` stops normal processing of the result. | D |
| Payload | JSON on stdin. Common: `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `model`, `permission_mode`. Pre/Post: `turn_id`, `tool_name`, `tool_use_id`, `tool_input` (for `Bash` and `apply_patch` the content is `tool_input.command`, i.e. the patch text), `tool_response` on Post. | D; O `hooks/pre-tool-use.sh:227-261,290` handles `apply_patch` |
| Time limit | `timeout` in seconds; default 600 (`SessionEnd`/`Interrupt`: 1 s, max 3 s). `async: true` background hooks cannot block; output delivered at the next safe point. Model-visible hook output is capped at ~2,500 tokens per message unless `additionalContextLimit` is set. What a timed-out local `PreToolUse` command hook does to the tool call is not stated (the doc states fail-open only for cloud-orchestrated MCP hooks). | D; timeout outcome U |
| Mechanism | Config hook entry: `hooks.json` or inline `[hooks]` in `config.toml` at system, user (`~/.codex`), and trusted-project (`.codex/`) layers; plugin-bundled `hooks/hooks.json`; managed `requirements.toml`. Handlers: `command` and `mcp_tool`. | D; O `.codex/hooks.json` |
| Session start | `SessionStart` (matcher on `source`: `startup`, `resume`, `clear`, `compact`, `fork`); stdout becomes developer context. | D |
| Caveats | Non-managed hooks "must be reviewed and trusted before they run"; "new or changed hooks are marked for review and skipped until trusted". Matching command hooks for one event are launched concurrently. "Treat tool hooks as a useful guardrail, not a complete enforcement boundary." Hosted tools (e.g. `WebSearch`) do not fire hooks. | D |

### OpenCode

Sources: V2 — <https://github.com/anomalyco/opencode> at `dev` `ddd0febe31`: `services/site/src/docs/content/build/plugins/server.mdx`, `.../migrate-v1.mdx`, `packages/plugin/src/promise/tool.ts`, `packages/plugin/src/effect/tool.ts`, `packages/core/src/plugin/hooks.ts`, `packages/schema/src/filesystem.ts`; published at <https://opencode.ai/docs/plugins.md> and <https://opencode.ai/docs/build/plugins.md>. V1 — `packages/web/src/content/docs/plugins.mdx` at tag `v1.18.29`.

| Cell | Finding | Status |
|---|---|---|
| Event for (a) | V2: `ctx.tool.hook("execute.after", cb)` — "Inspect successful results or failures after execution"; event has `status: "completed"` with mutable `result`, or `status: "error"`. Also the public event stream via `ctx.event.subscribe({types})`; the schema defines `filesystem.changed` with `{file, event: "add"\|"change"\|"unlink"}` (`packages/schema/src/filesystem.ts:8-14`). V1: `tool.execute.after`, events `file.edited`, `file.watcher.updated`. | D |
| Event for (b) | V2: `ctx.tool.hook("execute.before", cb)`; `ctx.permission.hook("evaluate", cb)` (may set `effect` to `allow`/`ask`/`deny`, `message` becomes the denial reason). V1: `tool.execute.before`. | D; V1 form O `hooks/opencode-plugin.js:7` |
| Block or warn | `execute.before`: throwing rejects the call — "Only tool execute.before may fail: a Tool.Error rejects the call before it runs" (`packages/core/src/plugin/hooks.ts:23`); `execute.after` cannot fail (`ToolFailures["execute.after"]: never`, `packages/plugin/src/effect/tool.ts:57-61`) so it is warn-only, by mutating `event.result`. Appending warning text to `result.content` specifically is an inference from the mutable `result` field; the doc example only sets `metadata`. | D (block); warn-by-result inferred |
| Payload | V2 `execute.before`: `{tool, info?, codemode, sessionID, agent, messageID, id, input}` (`tool` and `input` mutable). `execute.after`: same plus `status` and `result`/`error` (`packages/plugin/src/promise/tool.ts:51-81`). V1: `(input, output)` with `input.tool`, `input.sessionID`, `output.args`. | D; V1 O `hooks/opencode-plugin.js:8-34` |
| Time limit | None documented for tool hooks. The repo's plugin calls the hook script with `spawnSync` and no timeout. | U; O `hooks/opencode-plugin.js:60-71` |
| Mechanism | Plugin only. V2: default export `Plugin.define({ id, setup(ctx) })`; auto-discovered from `.opencode/plugins/` (direct `.ts`/`.js` files or package directories) and `~/.config/opencode/plugins/`, or listed under `plugins` in `opencode.json(c)`. | D; O `internal/client/client.go:715-726` |
| Session start | No session-start hook in V2's hook list (`session` hooks: `prompt`, `context`, `fork`, `compaction`, `retry`, `model.request`, `http.*`, `experimental.idle`). `setup` runs at plugin load. V1 had event `session.created`. | D |
| Caveat | "V1 plugin implementations do not run in V2. Moving a file or renaming its config entry is not enough." (`migrate-v1.mdx`). The shipped plugin is V1-shaped: a named export returning `{"tool.execute.before": ...}` (`hooks/opencode-plugin.js:5-7`). A dual V1+V2 default export is documented and supported from V1 `1.18.29`. | D + O |

### Pi

Source: <https://github.com/earendil-works/pi> `main` `b5e16044ed`, `packages/coding-agent/docs/extensions.md` (<https://raw.githubusercontent.com/badlogic/pi-mono/main/packages/coding-agent/docs/extensions.md> redirects there).

| Cell | Finding | Status |
|---|---|---|
| Event for (a) | `tool_result`: "Fired after tool execution finishes and before `tool_execution_end`... **Can modify result.**" `tool_execution_end` (observability; `result`, `isError`, `durationMs`). `turn_end` runs after tool-result messages are persisted and may request a continuation. A blocked or aborted call skips execution and `tool_result`. | D |
| (a) as this repo does it | The extension re-registers `edit` and `write` with custom `operations.writeFile`; the check runs inside it and the real `writeFile` follows, so the line after `await writeFile(...)` is an exact "landed" point. | O `hooks/pi-extension.ts:16-45,48-78` |
| Event for (b) | `tool_call`: "Fired after `tool_execution_start`, before the tool executes. **Can block.**" | D; O `hooks/pi-extension.ts:80-89` (bash only) |
| Block or warn | `tool_call` returns `{ block: true, reason?, terminate? }`; `event.input` is mutable; "`tool_call` errors block the tool (fail-safe)". `tool_result` returns a partial patch (`content`, `details`, `isError`, ...) — warn only. `pi.sendMessage(..., { deliverAs: "steer" })` delivers a message after the current tool calls and before the next LLM call. | D; O diagnostic appended to result at `hooks/pi-extension.ts:41-43` |
| Payload | `tool_call`: `toolName`, `toolCallId`, `input` (bash: `{command, timeout?}`; read: `{path, offset?, limit?}`). `tool_result`: `toolName`, `toolCallId`, `input`, `content`, `details`, `structuredContent`, `isError`, `usage`, `parentToolCallId`. Handler context `ctx`: `cwd`, `sessionManager`, `signal`, `ui`. | D; O `ctx.cwd`, `ctx.sessionManager.getSessionId()` at `hooks/pi-extension.ts:27-30` |
| Time limit | None documented for event handlers. | U |
| Mechanism | Extension only (in-process TypeScript). Auto-discovered from `~/.pi/agent/extensions/` and `.pi/extensions/` (`*.ts`, `*/index.ts`, or `package.json` manifest); project-local entries "load only after the project is trusted"; extra paths via `settings.json` `extensions`. | D; O `internal/client/native_extensions.go:19-26` |
| Session start | `session_start` with `reason`: `startup`/`reload`/`new`/`resume`/`fork`. | D |
| Caveat | In default parallel mode, sibling tool calls of one assistant message "are preflighted sequentially, then executed concurrently": `tool_call` for call N+1 can run before the edit of call N lands. | D |

### omp (oh-my-pi)

Source: <https://github.com/can1357/oh-my-pi> `main` `e84d6ccc6e`: `docs/extensions.md`, `docs/extension-loading.md`, `docs/hooks.md`.

| Cell | Finding | Status |
|---|---|---|
| Event for (a) | `tool_result` ("post-exec, may patch content/details/isError or return passive `additionalContext`"); `tool_execution_end` (observability). "blocked/denied calls do not execute or emit a normal post-execution result hook." | D; O `hooks/omp-extension.ts:182-191` already subscribes |
| Event for (b) | `tool_call` ("pre-exec, may block, revise the tool's execution `input`, or return passive `additionalContext`"). | D; O `hooks/omp-extension.ts:136-180` |
| Block or warn | `tool_call` returns `{ block: true, reason }`; "errors and timeouts block execution (fail-closed)". Warn: `additionalContext` from `tool_call` or `tool_result` is delivered after the batch's tool results "before the next provider request" with developer/system priority where supported; or patch `content` in `tool_result`. | D; O `hooks/omp-extension.ts:142,188-190` |
| Payload | `toolName`, `toolCallId`, `input` (edit/write: `path`, `content` or `old_string`/`new_string`/`edits[]`), optional `parentToolCallId`; `tool_result` adds `content`, `details`, `isError`. `ctx`: `cwd`, `sessionManager`, `agent` (`main`/`sub`). | D (names); input shape O `hooks/omp-extension.ts:45-90,150-173` |
| Time limit | `tool_call`: `extensionHandlers.toolCallTimeoutMs`, default 30,000 ms, paused during extension UI waits. "Most dispatched handlers have a 30-second budget"; `session_shutdown` 2 s. | D |
| Mechanism | Extension (in-process). Native discovery roots: `<cwd>/.omp/extensions` and `~/.omp/agent/extensions`; `settings.json#extensions`. `.pi/extensions` is **not** a native root. Legacy hook factories (`.omp/hooks/pre/*.ts`, `--hook`) are loaded as extensions. | D; O `internal/client/native_extensions.go:29-36` |
| Session start | `session_start`. | D; O `hooks/omp-extension.ts:197-199` |
| Caveat | The repo's extension blocks omp's `apply_patch` tool and non-`replace` edit modes outright, so only strict `edit`/`write` reach disk. It also imports the deep path `@oh-my-pi/pi-coding-agent/config/registry`; the omp doc warns deeper paths "name internal files: when a file moves, a static import of it stops the whole extension from loading". | O `hooks/omp-extension.ts:9,145-148`; D |

## Supporting detail

### What this repository does today

- Claude Code and Codex share one JSON entry shape, written by the same upsert code: `PreToolUse` with matcher `Bash` → `agent-fitness-functions-git-guard`, and matcher `Edit|Write` → `agent-fitness-functions-pre-tool-use` (`internal/client/client.go:884-902`, `921-929`; Codex file at `698-712`). No `PostToolUse`, `SessionStart`, `timeout` or `onFailure` is written by the product.
- `pre-tool-use.sh` blocks with exit 2 and allows with exit 0 (`hooks/pre-tool-use.sh:418-420`); it exits 0 when the binary is missing (`:11-14`), for files outside the repo, and for unsupported file types.
- The client's own validation timeout defaults to 10 s (`internal/client/client.go:229`), far inside every harness's documented budget.
- OpenCode: V1-shape plugin shells out to the same two scripts and throws on non-zero exit (`hooks/opencode-plugin.js:60-80`).
- Pi and omp: extensions call the same two scripts through `native-checker.mjs` (`hooks/native-checker.mjs:116-139`). Pi checks the fully reconstructed file content at write time; omp reconstructs the proposal in `tool_call`.
- `pre-commit.sh` and `pre-push.sh` are git hooks, independent of any harness.
- ADR-0008 decided the single-script, per-harness-wiring model for Claude Code, Codex and OpenCode (`docs/adr/0008-multi-agent-hook-composition.md:55-67,82-99`). It predates the Pi/omp extensions and does not mention post-tool events.

### Which edits each "landed" signal covers

| Edit path | Claude Code | Codex | OpenCode | Pi | omp |
|---|---|---|---|---|---|
| Harness edit tool | `PostToolUse` `Edit\|Write` [D] | `PostToolUse` `apply_patch` [D] | `execute.after` [D] | `tool_result` [D] | `tool_result` [D] |
| Shell command writes a file | `PostToolUse` `Bash` (no file list) or `FileChanged` for pre-declared paths [D] | `PostToolUse` `Bash` (no file list) [D] | `execute.after` on the shell tool; `filesystem.changed` event [D] | `tool_result` for `bash` (no file list) [D] | `tool_result` for `bash` (no file list) [D] |
| Process outside the harness | `FileChanged` only [D] | none [D: absent from event list] | `filesystem.changed` [D]; scope of the watcher [U] | none [U] | none [U] |

### Ordering guarantees relevant to "before the next one"

- Claude Code: `PostToolUse` "fires concurrently when Claude makes parallel tool calls"; `PostToolBatch` fires once "before Claude Code sends the next request to the model" [D].
- Codex: a synchronous hook is awaited "before continuing the operation that triggered it" [D].
- Pi: sibling calls are preflighted sequentially then executed concurrently [D].
- omp: for model-issued calls `tool_call` "fires at arg-prep time in the agent loop" [D], i.e. possibly before an earlier sibling's edit lands.
- OpenCode: hooks run "in plugin order"; ordering against parallel tool calls [U].

Consequence: on every harness, a pre-tool block decision for call N+1 cannot be assumed to see the graph state after call N of the same batch.

## Unverified

- Whether the shipped V1-shape OpenCode plugin loads under the installed OpenCode 2.4.1. The V2 docs say it does not; no run was made.
- Whether OpenCode V2's `filesystem.changed` event covers every file under the project or only watched/opened paths, and whether `ctx.event.subscribe()` delivers it to plugins by default.
- Whether mutating `event.result.content` in OpenCode `execute.after` is shown to the model (only a `metadata` mutation is documented).
- Hook time limits for OpenCode and Pi.
- What Codex does with the tool call when a local `PreToolUse` command hook times out or exits non-zero other than 2.
- Pi behaviour was read from documentation at `main`; no Pi binary was available to cross-check, and the shipped extension targets `@earendil-works/pi-coding-agent` at an unpinned version.
- Claude Code payload fields for `Edit`-family tools other than `Edit` and `Write` (e.g. notebook edits) were not checked; the repo's matcher is `Edit|Write` only.

## Open questions this raised

1. **Is the OpenCode integration silently dead on OpenCode V2?** Needs a run, and if so a port to `Plugin.define` (or the documented dual V1+V2 export).
2. **Should "an edit has landed" come from the harness at all?** Shell-driven and out-of-harness edits are invisible to post-tool events on four of five harnesses. A daemon-side filesystem watcher would be harness-independent; harness events would then serve only as a prompt to check, and as the channel for (b). This belongs with `calm-poc-1ub0.11`.
3. **Warn channel choice per harness**: post-tool context injection (visible immediately, cannot block) versus pre-tool block on the next call (blocks, but fires only if the agent makes another call). Both are available everywhere; the decision is product behaviour, not capability.
4. **Parallel tool batches**: is a violation evaluated per call or per batch? Claude Code's `PostToolBatch` is the only batch-level event found.
5. **Codex hook trust**: a new `PostToolUse` entry is skipped until the user trusts it in `/hooks`; `client doctor` cannot currently see trust state.
6. **Fail-open on timeout in Claude Code**: if a block must hold when the daemon is slow, the installer would need to write `onFailure: "block"`.
