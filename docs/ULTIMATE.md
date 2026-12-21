# LIA and Cofriend engineering record

## Using Alpha 25 and Cofriend 1.5

* **Chat** — Try “Mia put a blue key in a box. The box is in the hall.” Then ask “Where is the key?” Give a correction or move the box. Select Reasoning to inspect the route and checks. The sliders beside the composer open the local search limits. Larger limits permit more work only when there is a matching solver.
* **Code** — Choose a folder you trust. Search files or symbols, review the proposed diff and approve writes separately from tests. A project test or Git command can execute code with your account’s permissions. The folder filter is not a sandbox.
* **Music** — Send `/music jazz 21s 138 bpm wav seed 91`, choose Edit in Studio, then Piano roll. Select a track and page through two bars at a time. Tap a blank cell to add a note. Change pitch, start, duration or velocity, preview the bars and use Render copy to keep the original. Edits work against a generated score. Imported recordings do not become editable notes.
* **Image** — Try `/image lighthouse at sunset square seed 12`. Reopen the project to adjust supported layers. Mesh export is available for supported 3D subjects. Illustrations use procedural builders, so unusual prompts may omit details.
* **Voice** — Install the optional speech pack on a supported desktop, select a microphone and try live captions. Playback can be interrupted. Kokoro vocal tracks are synthesized and lyrics can be hard to understand. The core text engine works offline without these models.

## Alpha 26 engine follow-up

The Windows and Android **Cofriend 1.5.0** packages are built from commit `d78f5ec` with Alpha 25. The newer **Alpha 26** Python wheel and main source add the following capabilities. Installing the wheel does not replace the engine embedded in an existing app.

* Calculate elapsed times, overnight arrivals, departures, remaining balances and simple daily workloads. Costs with different currencies require an exchange rate. Durations use a local 24-hour clock, with no time zones or daylight saving rules.
* Revise a profile field within the active chat. “My preferred editor is Vim.” followed by “On second thought, my preferred editor should be Helix.” keeps the first choice until the note is forgotten. Ask “What was my first pick?” A casual note stays in its chat. Explicitly saved facts may be recalled across chats.
* Format numeric lists as JSON, specify a single word, revise individual operands or supply a missing source unit. Try “Convert 15 into metres.” followed by “cm”.
* Preview output for simple, straight-line Python over literal values, indexing, slicing, length and print. The tracer walks a restricted syntax tree and never executes the supplied program. The code review also detects list mutation inside conditionals.
* Request a grouped SQL aggregate or a JavaScript array count. Try “SQL to count rows per team in bills with at least 2 rows”. Templates accept a limited set of identifiers and operations. They do not connect to your database or run your JavaScript. The test suite checks generated examples against SQLite and Node when available.

### What the measurements mean

| Evaluation | Alpha 24 | Alpha 25 | Alpha 26 |
| --- | ---: | ---: | ---: |
| Public development grammar, seed 813 | 213/504 | 504/504 | 504/504 |
| New values from the same grammar, seed 57231 | 212/504 | 504/504 | 504/504 |
| Challenge, 336 turns including 48 context inputs | 47/288 | 92/288 | 276/288 |
| Fresh check, 79 turns including 12 context inputs | 4/67 | 21/67 | 52/67 |

The challenge was written after freezing Alpha 25. Its results informed Alpha 26, making it a development set for that version. The last row uses new wording after freezing the Alpha 26 engine. Some problem families recur. These are author-written response marker checks. A match can credit an echoed word and a correct paraphrase can fail. The tests do not independently establish correctness, NCI or parity with commercial models.

The fresh check covered context (12/16 on Alpha 26), everyday conversation (5/9), quantities (14/18), logic (8/8), code (7/9) and exact formats (6/7). Failures included an indirect question about a spare key, an unsupported running maximum generator and a time expressed in an unfamiliar way. To inspect every reply, install a release wheel in a separate Python environment, set `LIA_MIN_THINK=0` and run `python benchmarks/challenge.py out/challenge` and `python benchmarks/field_check.py out/fresh`. The output includes unedited engine replies, the rubric for each prompt and response times.

### Media and responsiveness

* On the original 18 image requests, Alpha 24 returned 14 files and Alpha 25 returned 18. Saved plans satisfied 27/75 and 75/75 requested properties. These tests inspect metadata. Images are still stylized and repeated layouts, oversized props and incorrect backgrounds occur. Run `python benchmarks/scene_contracts.py out/gallery` after the gallery command below.
* Across 34 styles and eight seeds per style, distinct lead onset patterns within styles rose from 51 to 272 in the second and third arranger revisions. This measures rhythm variety. It says little about timbre or whether someone enjoys a song. Generated vocals can lose syllables and repeated lines, particularly under harmonies.
* With Python 3.12.14 on Linux, AMD EPYC 9V74, a four-CPU quota and 32 GiB memory limit, cached default time through the first reply went from 3.245 s to 0.342 s after removing the minimum wait. A cold comparison with the wait disabled took 0.362 s and 0.389 s to the first reply. Full indexing of 1,082,303 templates took 177.95 s and 208.80 s respectively, with process peak RSS of 108,032 and 101,812 KiB. These single observations include other system load. Full indexing is still costly. The public starter wheel only includes 383 templates.

## Starting point

Public Alpha 24 at fe81c54 and private e972374 use the same procedural engine. The public Python wheel has the starter library. Cofriend stages the expanded packs with the public core. The CLI, native interface and LIA Voice call LiaEngine.respond. The full public app is in cofriend, private native sources are under src/lia. The text engine remains standard-library Python. The existing external speech layer uses Kokoro, Whisper and Silero. No new learned dependencies are planned. NTOC.md stays unchanged.

| Area | Baseline capability | Constraint found | Approach |
| --- | --- | --- | --- |
| Conversation | Social, profile, quantity, planning and location handlers | First matching pattern wins. Separate statement handlers can mistake goals for vocabulary queries | Parse speech acts and output constraints, rank applicable operations, prefer a clarification to an unrelated fact |
| Reasoning | Bounded graph chaining and three manual levels | Multiple unconnected clauses and hypothetical conditions often get flattened into one query. Explicit effort can be silently reduced | Typed local propositions, goal-directed and forward proofs, consistency checks, budgeted constraint search and actual execution events |
| Mathematics | Restricted arithmetic, linear equations and base unit conversion | Parenthesized questions, mixtures and price changes often fall through. Three substitution points cannot prove linearity | Structural parsing, exact numeric representations, dimension checks and substitution |
| Programming | Named functions, list filters, grouping, examples | Composition is narrow. Unsupported qualifiers can be ignored. Workbench saves copies only | Typed transformations, independent examples, AST diagnostics, reviewable project operations and opt-in verification |
| Memory | SQLite messages and explicit long-term notes, bounded chat context | Working frames live only in RAM. Global search is truncated before chat filtering | Isolated snapshots, revision and expiry controls, ranked retrieval within a chat and recoverable chat management |
| Prism | 1,600 procedural recipes plus mesh and illustration tools | More than two subjects fall onto a grid. Four of 18 gallery requests could not render at all. Returning a picture does not prove prompt adherence | Spatial graph, object builders, atmosphere, refinement and editable layers |
| Editing | Rectangular and elliptical adjustments, clone, crop, mirror | Limited selection and insertion, few visual controls | Versioned non-destructive transforms, mask operations, previews and exports |
| Pulse | Twelve ensembles, MIDI and PCM, score edits | Short tracks can share rhythmic grids. Genre changes and local modifications need better separation | Explicit section and voicing plans, independent groove and instrument synthesis, score-level edit tests |
| Singing | Formant presets and Kokoro word pitching | Uniform word timing, robotic sustained sound | Phrase-level timing, vocal dynamics and independent layers |
| Voice and UI | Local recognition, barge-in, controls and archive | Completed utterances only, limited cancellation, sparse project tools | Event-driven cancellation, bounded previews and responsive workspaces with permissions |

## Measurement protocol

Start with the unmodified commit. Use the same hardware and flags per paired comparison. Run public and private suites separately because they overlap. Benchmark with LIA_MIN_THINK=0 to exclude legacy artificial waits and also measure default behavior separately. Separate progressive readiness, first answer and full retrieval. Record CPU seconds, elapsed time and Linux peak RSS. The full private cache can be several gigabytes on disk.

The initial development run passed 78 public tests, 550 private tests, four Cofriend tests including virtual audio and 364 authored checks. The new synthetic development set matched 213/504 turns and 105/384 complete sessions. A match means the stated output conditions held, not semantic correctness. Numeric checks can match an operand and some valid paraphrases can miss. Do not equate this metric with NCI, independent human review or commercial-model performance.

Run `PYTHONPATH=src LIA_MIN_THINK=0 python benchmarks/transfer.py out --seed 813 --rounds 12` on Linux. Use a fresh directory per build. The generated inputs and all replies, test conditions, timings and per-category results are saved. The development grammar is public. Later runs using different generated values are transfer checks within these families. Keep new question wording separate until implementation freezes. Media runs use `PYTHONPATH=src python benchmarks/media_trial.py out` with the image and music extras. Measurements of pixels, onsets or waveform levels cannot assess taste.
