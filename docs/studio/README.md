# Creative Studio · Alpha 18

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

## Alpha 17 changelog and limits

**Implemented.** Layered vector scenes, Bézier paths, grain, soft shadows, antialiasing, contact shading for existing 3D figures, project snapshots and history. Pulse selects motifs using repetition and contour constraints, schedules independent track performances and supports chorus counterlines, transitions, effects, section gain, multitrack MIDI, WAV and beat-synchronized MP4. LIA tracks exact count differences across named people and handles transfers, explicit corrections and conflicts within a chat.

**Partial.** Language is a bounded English grammar. Unknown details can be missed. Lighting mostly selects palettes and material effects are stylized. Expansion redraws the composition at the new aspect ratio. Only explicit layers can be selected. Drawn terrain, pixels in photographs and studio character parts are outside the layer editor. A score revision can affect tails, mastering levels and transitions outside an edited section. Section regeneration varies motifs. Audio checks cover finite samples, levels, duration and reproducibility. The new project and MIDI links use the existing Cofriend save dialog in source. Preview and cancellation are Python interfaces.

## Alpha 18 and Cofriend 1.2

In Cofriend, open the tuning icon in the composer after generating art or music. Select a layer to change its position, size, rotation or color. The timeline shows the actual section boundaries in seconds and lets you regenerate sections, change tempo, mute and solo tracks. Use Render copy to save a revision. The editor keeps local undo and redo snapshots until closed. Its preview uses the fast renderer. Cancellation is cooperative. A render already being written may finish.

The native 1.2.0 source includes the new editor, optional Blender renderer, plucked-string synthesis and audio measurements. The following **Python package** features also include later work on beat animation, harmony smoothing, masked pixels and MIDI interchange.

### Desktop rendering

```text
/image 3d blue metal robot path traced high angle waving night 640x640 seed 29
/image remix raster
```

Install Blender on PATH for optional CPU Cycles rendering. Prism creates a local GLB, imports it in a factory-startup process with automatic scripts disabled, adds a reflective floor, three area lights and a depth-of-field camera. Use high angle, low angle or eye angle. There are 36 samples per pixel and no neural denoiser. Noise can remain. Keep the four existing toy subjects for this mode. The exported character model excludes the render studio. The original software renderer remains the default.

### Animation, sound and editing

```text
/image template fantasy/shuttle/planet night wide seed 42
make a soundtrack for it
animate layer 1 orbit
animate layer 2 float
animate layer 2 pulse from beat 12
smooth the harmony
```

The motion modes are float, orbit, pulse and still. Chat layer numbers start at one. Project cues store beat, zero-based layer, mode, strength. Use `python -m lia.projects docs/studio/flight.json` for the supplied 12-second example. A pulse, slide or rotation is rendered from separate vector objects on every frame. Chords and lead notes remain unchanged by camera or motion edits.

Pulse adds a damped vibrating-string model to the guitar. Each export checks sample count, finite levels, silence and timing. The project analysis records peaks, silent seconds, large adjacent sample differences, repeated lead notes and overlapping semitones. These are diagnostics. Close intervals and rests may be intentional. The optional harmony edit tries octave shifts of accompanying parts to reduce close overlaps, preserving lead, singer, bass, percussion and explicit note overrides. Use `restore the harmony` to return.

For MIDI import install mido. For SoundFont playback also install the system FluidSynth library and pyfluidsynth. The public wheel's studio extra includes the Python dependencies. Use local banks that you have permission to use. No bank is bundled.

```sh
python -m lia.sequencer Harbor.mid edited --track guitar --instrument marimba --shift 12
python -m lia.sequencer edited/score.mid sampled --soundfont /path/to/licensed.sf2
```

Each new directory receives score.mid and mix.wav. Use --gain, --offset (seconds) or --remove for track edits. Format 0/1 input is limited to five minutes, 2 MB and 12,000 notes. Timing incorporates tempo changes. Output uses a fixed tempo. The importer approximates unknown programs, maps drums to three sounds and does not reproduce controller automation, pitch wheels or syllables. FluidSynth uses the first program on each Pulse track.

### Local photo edits

```sh
python -m lia.pixels photo.jpg first "grayscale ellipse 10 10 90 90" "contrast 1.2"
python -m lia.pixels photo.jpg second undo --resume first/edits.json
```

Inputs stay outside the reference library. The source must match the project hash. Edits write to a new directory. Use blur, grayscale, tint, brightness, contrast, saturation, clone or crop with explicit coordinates (left, top, right, bottom). For example `clone rect 10 10 30 30 40 40` copies from (40,40). Use mirror, rotate left, rotate right or extend to 16:9. Expansion fills margins with blurred pixels. There is no semantic reconstruction of unseen objects.

### Evaluation and remaining work

Run trial.py with two separately installed versions, the same random seed and different output directories. Run compare.py as above. The package balances the side assignments. Use ratings.py key.csv reviewer1.csv reviewer2.csv after the reviewers finish. Valid ratings are A, B, tie and fail. This produces counts and pairwise agreement without guessing missing ratings.

Only older Prism has been paired locally. No independently rated comparison with a neural renderer has been conducted. The next step is for independent raters to supply a licensed baseline and held-out prompts, rate the randomized pairs and publish the scores. GPU acceleration has no measured advantage in this CPU environment and remains disabled. No automatic metric substitutes for human evaluation of appearance, phrasing, vocals or musicality.

## Alpha 19 and Cofriend 1.3

Try these commands in one conversation.

```text
/image pagoda sunset seed 42
image, make it square and night then add snow
/music folk g major 18s wav seed 91
song, switch to jazz and make it 8 bpm faster then add guitar
/image 3d gold metal knot night seed 3
```

Studio has eight new quick starts. Pulse adds triplet fingerpicking (folk), swung piano and walking bass (jazz), broken piano chords and strings (classical), and chip oscillators (arcade). Existing genres use different backing patterns and chord families. Re-rendering older projects can sound different. Keep a copy of the original audio for exact playback. The edit planner accepts up to eight supported steps, renders once and keeps one undo entry. A style switch selects the new default tempo and percussion. Use an explicit song or image prefix after switching topics.

Prism adds lake prints with seeded trees, layered ridges and reflected light. Its knot, bloom and coil sculptures use continuous swept meshes with 15,360 vertices and 30,720 triangles each. Try `/image 3d teal bloom neon seed 5` or `/image 3d silver coil emerald seed 9`. The built-in CPU preview approximates the sweep using rounded segments. GLB export works offline. A local Blender installation on PATH enables .blend conversion and optional Cycles rendering.

The optional blender-mcp CLI on PATH can check exported GLB geometry. Cofriend does not enable its server or install a Blender add-on.

### Alpha 20

Try `/image jellyfish night seed 3` for a layered underwater print. Pulse selects an ensemble from mood cues such as campfire, study, cinematic and dreamy when a genre is absent. A generic request such as “make a song” varies the genre by seed. An explicit genre takes priority. Ask “which instruments did you use?” to read the score, or “what changed in the song?” to compare it to its previous snapshot.

For 2K, use `/image jellyfish night wide 2k seed 3`, `/image pagoda portrait 2k seed 42` or `/image 3d gold metal knot square 2k seed 3`. Studio also has a 2K button. Wide uses 2560 × 1440, portrait 1440 × 2560, and square 2048 × 2048. Say “render it in 2K” or “make it standard” to switch. Standard is the default for lower memory use. Procedural scenes render at the requested dimensions. Embedded archival photos retain their original source detail. Video resolution is independent.

### Alpha 21 and Sculta

Cofriend 1.3 builds [Sculta 0.4.7](https://github.com/wrong-nebula/sculta/tree/72f85d57e766fcaab7cf7d23e638c77cd653566a) as a native Rust library. The GPL-3.0-or-later sources, lockfile and license accompany the library in the app data. The build uses the C ABI of the sculta-wasm crate, compiled for Windows x64 or Android ARM64, ARMv7 and x86-64. The Python wheel can instead use the upstream `sculta` CLI on PATH.

Try `/image 3d teal orrery square 2k seed 7`. Other subjects include vase, pawn, saturn, observatory, lighthouse and gear. Choose front, left or right for orthographic views. The default is isometric. Prism uses a square product view within rectangular outputs. Each scene is a constrained assembly with named parts. Only the built-in recipes reach Sculta. Filesystem imports are disabled. Mesh export works without Blender. For .blend, install Blender on PATH.

## LIA Voice and Pulse vocals

Open the microphone in Cofriend 1.4, choose English, Slovak or automatic recognition, select a Kokoro voice, then press **Start listening**. Ask a short question and pause. Speak over playback or press **Interrupt** to cut the reply short. **Mute mic** stops recording. **End session** returns to the chat. Wear headphones if the speaker triggers another turn.

Voice uses the active LIA engine, template store, effort and conversation. Type and speak in the same chat to share context. The transcript and full reply stay in chat history. Audio is processed locally in memory. Long answers are shortened for playback and code blocks stay in chat. Type slash commands and attachment requests. Interrupting playback cannot undo work already performed by the engine.

[Silero VAD](https://github.com/snakers4/silero-vad) detects speech, [Whisper Base](https://github.com/openai/whisper) transcribes it and [Kokoro v1.0](https://huggingface.co/hexgrad/Kokoro-82M) reads answers. These pretrained audio models run through [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). LIA's text engine remains procedural. Recognition can mishear names, numbers and short utterances. Language selection affects recognition only. Kokoro pronunciation varies across speakers and languages, particularly for Slovak.

Cofriend bundles the assets. For the Python edition on x64 Linux or Windows, install the voice extra and run the downloader once with an internet connection. Set `LIA_SPEECH_DIR` to change the default directory `~/.lia/speech`. The 132 MB Kokoro download is only part of the pack. Allow additional space for recognition, native libraries and extraction.

```sh
python -m pip install ".[voice]"
python -m lia.voice_pack
python -c "from lia.speech import speak,wav; from pathlib import Path; Path('hello.wav').write_bytes(wav(*speak('Hello from Lia.', 'af_heart')))"
```

For songs install the music extra as well. Choose a singer and lyrics in Studio or type one of these commands in chat.

```text
/music voices
/music folk 14s 92 bpm g major wav seed 17 singer af_heart sing follow the river and carry me home
/music jazz 14s 92 bpm g major wav seed 17 singer am_michael sing follow the river and carry me home
```

Pulse turns Kokoro speech into pitched vocals by stretching each word to a note, adjusting its pitch and adding vibrato. This experimental effect can sound robotic. Try a short refrain with sustained vowels. Put up to 32 short English words after `sing` at the end. The line repeats across available notes and a short score can cut it off. Use `instrumental` to remove vocals.

## Conversation and Studio updates in Alpha 23

Keep related turns in one chat. Try setting a budget, then changing a price.

```text
I have a budget of $850 for a PC
The graphics card is $320 and the CPU costs $190
Actually the CPU is $155
Can I afford a $350 monitor?
Show my budget
```

The corrected total is $475. Checking the monitor leaves the stored amount unchanged. Use `remove CPU` or `clear budget`. Prices use one currency per budget and integer cents. A repeated item name replaces its price. These working notes are session state, so save important totals before restarting.

Try `My tasks are pack lunch, buy tickets and call Jo`, then `done with tickets` or `what's next?`. Ask `Should I learn Python or JavaScript?`, follow with `I want to build websites`, then `show me an example`. The English conversation rules cover specific patterns. Rephrase if a detail gets missed.

Prism can draw layered cliffs and a winding river or a chain of tropical islands. Pulse adds syncopated bossa nova guitar, reggae offbeats and a cinematic arrangement with strings and piano. Use these prompts to reproduce the samples.

```text
/image canyon dawn 2k seed 75
/image islands sunset 2k seed 75
/music bossa 16s wav seed 73 g major
/music reggae 16s wav seed 73 g major
/music cinematic 16s wav seed 73 e minor
```

### Alpha 24 speech and follow-ups

Prices can use spoken numbers. Try “I have nine hundred dollars to spend on a PC”, “the GPU costs three hundred and fifty dollars”, then “show my budget”. You can also say “My train leaves in one hour and twenty minutes”, wait for the travel question, then say “twenty-five minutes”. Times are relative to the original message. This is arithmetic, with no live transit lookup, countdown or reminder.
