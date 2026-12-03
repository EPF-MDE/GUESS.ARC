# Event type discovery

Issue #118, part of Event extraction (#114). Vocabulary: [CONTEXT.md](../CONTEXT.md)
(Event, Event type, Taxonomy, Prompt version).

The Taxonomy (the closed list of Event types) is not written by hand: an LLM proposes
types from a sample of chapters, a human reviews them (#119), then the list is frozen
and versioned in `event_types.json`. This page covers the first step, up to the
candidate list a human reviews.

## Steps

1. **Sample.** 30 chapters drawn with a fixed seed (`118`) among chapters 1–800, well
   below any plausible train/test boundary. Chapters 1–800 are cut into 30 slices of 27
   chapters and one chapter is drawn from each, so every arc is covered. The sample is
   saved in [`reference/discovery_sample.json`](../reference/discovery_sample.json) and
   committed: once the file exists it is read, never redrawn, and the validation sample
   (#121) must exclude its chapters.
2. **Proposals, one LLM call per chapter.** The model reads the numbered Scenes of the
   chapter (`data/gold/entities/chapter_context.jsonl`, the text the Event extractor
   will read) and proposes up to 12 Event types, each with a snake_case name, a
   definition, a directed / undirected flag, the Scenes it comes from and a one-sentence
   example. The prompt asks for general, recurring types, forbids a catch-all `other`
   type and keeps flashbacks. A proposal citing a Scene the chapter doesn't have is an
   error.
3. **Merge, one LLM call.** All proposals (~300) are sent together with an id each
   (`c0093.2`: chapter 93, 2nd proposal). The model groups those that mean the same
   thing and names each group. Every proposal must land in exactly one group, rare ones
   included: a proposal lost, put in two groups or an invented id makes the merge fail
   (`StructuredOutputError`), because the frequencies shown to the reviewer would be
   wrong without anyone noticing.
4. **Output.** `data/gold/events/event_type_candidates.csv`, one row per candidate,
   most often proposed first:

   | column | meaning |
   |---|---|
   | `name`, `definition`, `directed` | as merged by the model |
   | `chapter_count` | sample chapters that proposed it (the frequency) |
   | `directed_votes`, `undirected_votes` | how the member proposals were flagged: a split vote is a point to settle in review |
   | `chapters` | those chapters |
   | `proposed_names` | the names of the merged proposals |
   | `examples` | up to 3 examples, `chapter: sentence` |

   The file is regenerated on every run (like `disguise_candidates.csv`): review
   decisions go into `event_types.json` (#119), not into this file. The target after
   review is around 10–15 types. A snapshot of the first run, readable on GitHub, is in
   [event-type-candidates.md](event-type-candidates.md).

## Prompts and cache

Both prompts live in `src/guess_arc/events/discovery.py`, with their Prompt version:

| prompt | Prompt version | cache key chapter |
|---|---|---|
| proposals | `discovery-v1` | the chapter |
| merge | `discovery-merge-v1.discovery-v1` | `0` (the whole sample) |

The merge version includes the proposal version because it reads its answers. The
Taxonomy version part of the key is `none`: there is no Taxonomy yet. The settings
part is `effort-high_maxtokens-64000`; run 1 was made with the earlier limit of
16000, so its answers sit under `effort-high_maxtokens-16000` and a new run makes
fresh calls. All calls go
through the cached backend (see the README, *LLM backend*): a rerun costs nothing, and
any change to a prompt or schema needs a new Prompt version. The cache lives in
`data/`, which is not committed: copy `data/bronze/llm/` to share the answers rather
than paying again.

## Discovery model

**`anthropic:claude-opus-5-5` at effort `high`** (`discovery_model` and
`discovery_effort` in `configs/events.json`; the model's default effort is `medium`).

- **Why it matters.** The frozen Taxonomy shapes every later step: extraction,
  validation and the model's prediction target. A weak list of types (too specific,
  overlapping, missing a frequent kind of Event) costs much more than the discovery
  run itself.
- **Cost.** The 30 prompts total about 139,000 characters (~35,000 input tokens,
  measured with `--dry-run`); with the answers, thinking included, and the merge, the
  whole run is a few dollars at $4 / $20 per million input / output tokens. Price is
  not the constraint here, unlike the extraction of 1193 chapters.
- **Why this model.** It is the current Opus, the default high-capability Claude
  model, with structured outputs (the answer is constrained to the JSON schema).
  Claude Fable 5.2, more capable, costs twice as much per token and runs longer
  turns; for proposing types from short chapter summaries, followed by a human review,
  we expect little gain.
- **Not the extraction model.** The extraction model is chosen separately, by
  comparing candidates on the validation sample (#124). Using Opus here says nothing
  about that choice.
