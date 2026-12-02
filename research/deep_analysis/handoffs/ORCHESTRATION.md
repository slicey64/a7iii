# How to run Codex + DeepSeek together (claude-ds + codex CLI)

Both are agents with a shell in the same repo. The work is a **producer → consumer → integrator**
pipeline, so the safe, fast setup is role-split write-scopes + a filesystem handshake. Nobody
auto-pushes to the public remote; you review and push.

## Roles (hard split — enforced by write-scope)

| | agent | may WRITE | must NOT touch |
|---|---|---|---|
| **Producer / Integrator** | **Codex CLI** (max reasoning) | everything under `research/deep_analysis/` **except** `labels/` | — |
| **Labeler** | **claude-ds** (DeepSeek flash) | **only** `labels/*.jsonl` | `functions.json`, `dispatch.json`, `mmio.json`, `batches/` (read-only) |

DeepSeek flash is a weak reasoner — keep it off call-graph/dispatch/MMIO work entirely, even though
its harness *can* run those tools. Its job is the mechanical label map and nothing else.

## Isolation (pick one)

- **Simple (recommended):** both agents in the **same checkout**, on a branch `deep-analysis`
  (`git switch -c deep-analysis`). Collisions are avoided by the disjoint write-scopes above. Let
  **only Codex commit**; DeepSeek just writes files. You push the branch after review.
- **Belt-and-suspenders (true parallel grind):** give each agent its own git worktree:
  `git worktree add ../a7iii-ds deep-analysis`. Run claude-ds there, Codex in the main checkout.
  Merge the `labels/` back before integration.

## The handshake (so DeepSeek never reads a half-written batch)

Codex writes `batches/<subsys>.jsonl`, then touches `batches/<subsys>.ready`.
DeepSeek processes only subsystems that have a `.ready` and no `labels/<subsys>.done` yet; when it
finishes a file it touches `labels/<subsys>.done`. Codex integrates only `.done` label files.

## Run sequence

**Phase 1 — Codex, alone.** Function table → dispatch → MMIO → write `batches/*.jsonl` + `.ready`.
Also have it write the two helper scripts (`scripts/label_batch.py`, `scripts/merge_labels.py` —
templates already in this repo) and a `.gitignore` for the big generated JSON. Commit per stage.
Prioritize the video / sequencer / sensor / ISP shards first; leave UI/USB/fs batches for later.

**Phase 2 — DeepSeek labeling.** Two ways, best first:
- **(a) Direct API (recommended):** run `scripts/label_batch.py batches/<subsys>.jsonl` with your
  DeepSeek key. It parallelizes, so one command chews a whole shard. Point claude-ds at it ("run
  label_batch.py over every `*.ready` batch without a `.done`") or just run it yourself — same result,
  no per-function agent overhead. Run several subsystems at once by launching the command per file;
  outputs are disjoint (`labels/<subsys>.jsonl`) so they never collide.
- **(b) claude-ds as agent:** only if a shard genuinely needs iteration. Give it the deepseek-brief
  as its system prompt, restrict it to `batches/ → labels/`, and tell it explicitly not to analyze
  the binary or run Codex's tools.

**Pipeline overlap:** while DeepSeek labels shard *N*, Codex extracts shard *N+1*. That's where the
parallelism actually pays off (they share a dependency, so they're not independent until batches exist).

**Phase 3 — Codex, alone.** `scripts/merge_labels.py` folds `labels/*.jsonl` into `functions.json`,
then Codex recomputes the docs/10 scorecard and writes `FINDINGS.md`. You review the diff and push.

## Safety / hygiene

- **Keep the big generated JSON out of git** (see `.gitignore` below) — `functions.json` for ~59k
  funcs + batches + labels are large and firmware-derived. Commit the **docs, scorecard, scripts,
  and FINDINGS** only, unless you deliberately want the full map public. This also stops an agent
  from auto-pushing firmware-derived data to your public repo.
- **No auto-push.** Tell both agents: commit locally, never `git push`. You push.
- **Confidence gate.** `merge_labels.py` keeps DeepSeek labels at `confidence >= 0.6` as names and
  parks the rest as `name_candidate` for Codex/you to review — so a cheap wrong guess never hardens
  into a fact.
- Everything in `00-shared-context.md` still binds both (strings = data, verify decodes, RAM-only,
  no hallucinated addresses).
