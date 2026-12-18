# Creative Studio · Alpha 17

![Twelve renders from the atlas](atlas.png)

## Audit and implementation checklist

The starting renderer selected one of five landscapes, two pinned photographs or four studio characters. The music engine already had five styles, synthetic singers, tempo control, motif variations, WAV, MP4, cover art and a five-minute limit. It mixed sound as it composed, making independent edits difficult.

- [x] Keep the original NTOC document, seed data, chat commands and optional media dependencies.
- [x] Split reusable vector art, scene planning, note scheduling and project handling into separate modules.
- [x] Implement editable compositions, selective edits, section controls and MIDI.
- [x] Render every atlas entry, test isolation and round trips, benchmark exported media.
- [x] Provide a blinded comparison packager and document open work below.

## Prism

Use `/image templates` with optional keywords such as `architecture lighthouse` to see the first 25 matches. Copy a key after `/image template`. From Python, `from lia.atlas import recipes` exposes the full registry through `recipes()`.

```text
/image template architecture/lighthouse/harbor-river night square seed 37
add title "Harbor radio"
add a star on the left
move the star above
undo
redo
/image gold robot left of a blue building in forest night 1280x720 seed 45
make the robot blue without changing anything else
replace the building with a cabin
rotate the cabin 10 degrees
change the lighting to sunset
replace the background with ocean
extend the scene to 16:9
```

Layer edits also accept enlarge, shrink, raise, lower, remove and `mask the cabin circle`. Use left or right to disambiguate repeated objects. A solitary robot, bunny, alien or bear defaults to the existing 3D renderer. Add `2d` for a flat character. Multiple objects use vector art. Weather needs a supported landscape. A title uses uppercase text. Numeric output dimensions allow 64–2560 pixels per side, up to 4 MP. Use square for the atlas layouts.

| Family | Compositions | Construction |
|---|---:|---|
| Character | 250 | 25 faces × 10 accessories |
| Nature | 200 | 10 subjects × 10 terrains × flock or meteor |
| Architecture | 200 | 10 structures × 10 terrains × road or river |
| Pixel | 150 | 15 sprites × 10 game layouts |
| Product | 150 | 15 objects × 10 placements and backdrops |
| Fantasy | 150 | 15 main subjects × 10 companion objects |
| Abstract | 100 | 10 motifs × 10 geometric patterns |
| Icon | 100 | 10 symbols × 10 interface treatments |
| Diagram | 100 | 10 symbols × 10 node layouts |
| Studio | 200 | 20 subjects × 10 placements and backdrops |

The 1,600 keys compose 95 original reusable vector subjects. Every key renders at a common seed and palette. Tests reject duplicate grayscale pixel hashes. The designs share components and some look similar. Pixel hashes cannot measure quality or semantic appropriateness.

The atlas uses procedural geometry only. [Photo manifest](../../src/lia/data/image_templates/catalog.json) records the existing two archival photos, their source notes, year, license, attribution, metadata, intended use and hashes. The year is the available date precision here. The runtime checks reviewed status, known generator markers and exact bytes. This is a closed archive. No new external art was imported. A matching hash establishes identity with the archive copy. Human authorship remains a provenance judgment.

## Pulse

```text
/music lofi piano guitar 45s 94 bpm d minor seed 243 intro verse chorus bridge outro
keep the melody but replace the drums
change the piano to a synthesizer
make the chorus more emotional
set piano in the chorus to 150%
regenerate the bridge
solo lead
reset mix
mute drums
reverb 65
delay 20
treble 45
compression 40
add a 30-second outro
export it as wav
```

Original track names remain the control names after instrument swaps. Reset mix clears swaps, automation, mute, solo and effects. Sections are quantized to bars and short clips can omit sections. Explicit forms divide the song into approximately equal sections. The duration limit includes the appended outro. Use `lia.music.score(song)` to inspect scheduled notes. `set note 0 to 66` sets a zero-based pitched event's MIDI number. Index edits should follow structural changes because the event order may change. MIDI uses approximated General MIDI programs and percussion. It cannot reproduce the exact oscillator, tuning or effect settings.

## Projects and reproducible checks

Each new export includes a JSON snapshot. The current conversation retains up to 16 previous edits per engine. Run these commands from a checkout with the creative extras installed. Select a writable output directory with LIA_IMAGE_DIR or LIA_MUSIC_DIR where needed.

```sh
python -m lia.projects docs/studio/harbor.json 'add title "Harbor radio"'
python -m lia.projects docs/studio/lofi.json
python -m lia.projects docs/studio/house.json 'mute drums'
python -m unittest discover -s tests -p test_studio.py
python docs/studio/benchmark.py new-output-directory
```

[Raw benchmark](results.txt) records one Linux CPU run, including rendering and file writing for the three projects. Timings depend on hardware and installed codecs. Loading or exporting the same settings across library versions may change pixel or waveform bytes. For interactive clients, `lia.prism.progressive(spec, cancel)` yields a proof before a large render. Pulse accepts a threading.Event as the cancel argument to render or compose.

For independent comparisons, have a reviewer supply unseen prompts. Render them separately with Prism and a licensed comparison system. Keep evaluation-only images outside the reference library. Put matching PNG filenames in two directories and an adjacent same-stem prompt TXT in the first. Run `python docs/studio/compare.py first second trial --seed 91`. Give only trial/review to raters. Collect A, B or tie in each column before opening key.csv. Report prompt set, failures, agreement and per-criterion counts. No external model comparison has been run.

## Changelog and limits

**Implemented.** Layered vector scenes, Bézier paths, grain, soft shadows, antialiasing, contact shading for existing 3D figures, project snapshots and history. Pulse selects motifs using repetition and contour constraints, schedules independent track performances and supports chorus counterlines, transitions, effects, section gain, multitrack MIDI, WAV and beat-synchronized MP4. LIA tracks exact count differences across named people and handles transfers, explicit corrections and conflicts within a chat.

**Partial.** Language is a bounded English grammar. Unknown details can be missed. Lighting mostly selects palettes and material effects are stylized. Expansion redraws the composition at the new aspect ratio. Only explicit layers can be selected. Drawn terrain, pixels in photographs and studio character parts are outside the layer editor. A score revision can affect tails, mastering levels and transitions outside an edited section. Section regeneration varies motifs. Audio checks cover finite samples, levels, duration and reproducibility. The new project and MIDI links use the existing Cofriend save dialog in source. Preview and cancellation are Python interfaces.

**Open work.** A desktop timeline and visual layer editor, arbitrary photo reconstruction, path tracing, GPU acceleration, physical instrument simulation, sampled instruments, MIDI file import, automated listening judgments and independent blind ratings are still outstanding. Next, expose the existing score and layer data in a timeline with cancellable preview jobs and test it on Windows and Android. The shipped mobile and desktop binaries predate this update.
