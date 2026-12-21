# LIA 2.0 · PI Starter

LIA is Expstudio’s experimental PI engine built around **NTOC (No Training, Only Code)**. It uses inspectable Python procedures, a knowledge graph, templates and explicit conversation state. Run it on a CPU with Python’s standard library. It does not need model weights, a GPU or a hosted inference account.

This GPLv3 release contains the engine, a terminal client, 383 starter templates, 1,924,123 offline reference entries and seed knowledge. The [Cofriend interface and full template packs](cofriend/) are now public in this repository. They are built separately from the starter wheel.

[Download LIA with Pulse and Prism](https://github.com/Expstudiooficial/Lia2.0/releases/tag/lia-v2.0.0-alpha.28) · [Listen to 11 tracks and view 48 scenes](docs/studio/collection/) · [Hear a five-minute demo](https://github.com/Expstudiooficial/Lia2.0/releases/download/lia-v2.0.0-alpha.12/Pulse-Afterglow.mp4) · [Cofriend apps](#cofriend-app-downloads)


## Alpha 28 and Cofriend 1.6

Try “What are we gonna do?” and follow up with “the second one”. LIA can keep track of the offer, respond to casual English and Slovak, and look up word senses, pronunciation, rhymes, cities and localized names offline. Ask “Where is Bratislava?” followed by “and the time zone?”.

The Python wheel has **1,924,506** stored text templates. Cofriend has **3,006,426** after the full packs load. The [guide and data credits](docs/REFERENCE.md) explain the counts, reference licenses, limits and reproducible audit.

Cofriend adds a draggable effort bar and optional voice transcript review. Chat, Image, Music and Voice share regular conversations. Code threads get a separate library, a folder picker and Ask, Accept edits and Auto permissions.

LIA follows corrections, tracks people and objects across a story and checks more math and programming requests. Cofriend lets you review proposed changes before running project tests, adjust reasoning limits and see live voice captions. Pulse now has 34 styles and an editable piano roll. Prism composes layered scenes and exports editable 3D models. See the [guide and evaluation notes](docs/ULTIMATE.md).

For Sculta modeling see the [native setup](docs/studio/README.md#alpha-21-and-sculta). After installing the creative extras, try `/image jellyfish night 2k seed 3`, `/image pagoda sunset seed 42`, `/image 3d gold metal knot night seed 3` or `/music jazz 18s wav seed 91`. See [Studio](docs/studio/README.md) for music examples, 3D export and multi-step edits.

## What’s new in Alpha 23 and 24

LIA can track an itemized budget, compare options, revise a checklist and follow some learning plans across messages. [Try these multi-turn prompts](docs/studio/README.md#conversation-and-studio-updates-in-alpha-23). These English rules keep working state in the current chat session.

| Canyon at dawn | Islands at sunset |
| --- | --- |
| ![River winding between mesas](docs/studio/samples/canyon.jpg) | ![Palm trees at sunset](docs/studio/samples/islands.jpg) |

Hear three new Pulse arrangements using seed 73 — [bossa nova](docs/studio/samples/bossa.mp3), [reggae](docs/studio/samples/reggae.mp3) and [cinematic](docs/studio/samples/cinematic.mp3).

## LIA Voice

Use the microphone in Cofriend to talk in your current chat. Speak again to interrupt. [Hear a five-turn replay](docs/studio/samples/voice-conversation.mp3) with synthesized questions and LIA's replies. Pulse can shape Kokoro speech into pitched vocals. Listen to [Heart in a folk arrangement](docs/studio/samples/voice-heart.mp3) and [Michael in a jazz arrangement](docs/studio/samples/voice-michael.mp3).

[Setup and commands](docs/studio/README.md#lia-voice-and-pulse-vocals) cover the 54 voices, recognition languages and limits. The optional audio layer uses pretrained models locally. Plain text chat still uses Python alone.

## Creative Studio

| [Prism · 2K underwater print](docs/studio/samples/jellyfish-2K.png) | [Sculta · editable orrery](docs/studio/samples/orrery-Sculta.glb) |
| --- | --- |
| ![Blue jellyfish in deep water](docs/studio/samples/jellyfish-2K.png) | <img width="260" alt="Brass and teal orrery" src="docs/studio/samples/orrery-Sculta.png"> |

Listen to [folk](docs/studio/samples/folk.mp3), [jazz](docs/studio/samples/jazz.mp3), [arcade](docs/studio/samples/arcade.mp3) and [classical](docs/studio/samples/classical.mp3) arrangements. All four use seed 91, G major and 18 seconds. Recreate one with `/music folk g major seed 91 18s wav`.

Try the [animated Flight project](docs/studio/flight.json), [MIDI and photo editors](docs/studio/README.md) or [build Cofriend from source](docs/COFRIEND-RELEASES.md).

[See the project guide, sample files, benchmark and known limits](docs/studio/README.md).

With Pillow, NumPy and FFmpeg installed, send these messages one at a time in the same chat.

```text
/image template character/fox/crown square night seed 7
make the fox orange
undo
/image red robot left of a blue building in forest night 1280x720 seed 45
make the robot blue without changing anything else
make a soundtrack for it
keep the melody but replace the drums
export it as wav
```

Prism offers 1,600 procedural compositions made from 95 reusable subjects.
Try `/image templates lighthouse` to browse. Pulse exports a MIDI score
alongside its audio or video. Both engines save editable JSON projects.
These tools require the updated Python engine. Older app downloads have their own release cycle.

For a text-only example, tell LIA “Mira has 18 marbles”, then “Jo has 4 fewer
marbles than Mira”. Ask “How many marbles do Mira and Jo have together?”
and follow up with “Why?” to see the arithmetic.


## Start talking to LIA

Use Python 3.10 or later. Download the wheel from [Releases](https://github.com/Expstudiooficial/Lia2.0/releases) and run these commands from the download folder:

```console
python -m pip install lia_pi-2.0.0a28-py3-none-any.whl
python -m lia
```

You can ask one question from a terminal as well:

```console
python -m lia "Which countries border both Italy and Germany?"
python -m lia --reasoning "Write Python code to count words in a string"
```

In chat, ask “What did you just suggest?” to recall a previous reply. Type `/why` to inspect the last reply or `/quit` to exit. To persist conversations and saved notes, start with `python -m lia --db lia.db`. Ordinary inference is local. The explicit `/web <query>` command tries keyless DuckDuckGo web results. If those are unavailable, it tries Wikipedia for undated searches and offers a browser link. `/web --recent <query>` requests the past month. Set `COFRIEND_BRAVE_API_KEY` only if you prefer the Brave API.

### Try a conversation

Ask each example in its own chat, then send the follow-up.

| Start | Follow up |
| --- | --- |
| My call is at 11:45 am | Move it 30 minutes later |
| Python group rows by city and median price | Count distinct price |
| Mira is taller than Ben | Ben is taller than Jo |

For the last example, ask “Is Jo taller than Mira?” and then “Why?”.
Times are conversation notes. LIA does not access your calendar.

## Singing, cover art and 3D characters

Install the images and music extras below. In chat, try these messages in order.

```text
/music voices
/music house 12s about a neon robot singer luna seed 71 sing la na oh
Who is singing?
Use a male voice
Why did you choose that cover?
Try another arrangement
```

Pulse has 36 synthetic lead presets, 18 female and 18 male. Use a name from
`/music voices`, ask for male or female vocals, or use `singer auto` to select
a register according to the style and seed. Omit the singer for instrumental
music. These are synthesized tones with pitch contours, vowel transitions
and vibrato. They can sound robotic. The short phrase mode approximates
one word or syllable per note and can be hard to understand. It repeats
up to 32 tokens written at the end of the command. Try `sing we go home`
or `sing la na oh`. An unsupported word returns the available vocabulary.

Every track gets a companion PNG in the music folder. MP4 also embeds
this picture as an attached thumbnail and shows it behind the spectrum.
A player may choose its own preview. The art comes from the source image
or supported theme words after `about`, the style, key mode, tempo and seed.
The composer varies rhythms, melodic contour and lead instruments across seeds.

```text
/image 3d bunny emerald square waving seed 22
turn it left
show it front
/image alien night square seed 59
make a soundtrack for it
```

Prism renders original robot, bunny, alien and bear toys using a depth buffer,
curved 3D surfaces, lighting and an orthographic camera. Change the view with
left, right or front. Use wave or idle for the pose. Each 3D result includes the PNG and a GLB with editable mesh parts and materials.
In Blender use File → Import → glTF 2.0 to import the GLB. If the desktop
can run `blender` from PATH, Prism also creates a native .blend project.
The model is static and excludes the studio background. Flat scenes only export PNG. The studio backgrounds require clear weather.

## Make a scene and soundtrack in one chat

Install the images and music extras below. Try these messages in sequence.

```text
/image forest night seed 215
add northern lights
make a soundtrack for it
what did we make?
export it as wav
set the tempo to 96 bpm
/image remix snow
```

Prism supports one sky effect at a time on illustrated scenes. Try rain, snow,
aurora or clear. Pulse uses the scene as the video background and selects
instrument layers from the scene and weather. It fits the picture to a wide
frame, so a square or portrait image will be cropped.

Use `show my creative settings` to see the last scene and song in the current
chat session. A WAV export uses 44.1 kHz stereo 16-bit PCM. The chosen output
format stays active for song edits. Use `/music remix mp4` to return to video.
To create a WAV without FFmpeg, try `/music lofi piano 15s wav` with NumPy and Pillow installed.

## Prism image composer

From the downloaded wheel, run `python -m pip install "lia_pi-2.0.0a28-py3-none-any.whl[images,music]"`. Cofriend 1.5 includes a layer editor, mixer and piano roll.

Prism builds PNG illustrations and photo posters locally. Install both creative tools from a source checkout with `python -m pip install -e ".[images,music]"`. In one LIA chat, try the following sequence.

```text
/image city neon seed 12
make a soundtrack for it
transpose it to G major
make an album cover for it
/image remix night
```

Choose mountains, forest, city, ocean or desert for a procedural scene. Use sunset, dawn, night, emerald or neon with wide, portrait or square. Try `/image variation` for another seed. The image composer uses scene rules and palettes, so arbitrary subjects and precise text descriptions may be missed. Files go to `~/Pictures/LIA` or `LIA_IMAGE_DIR`.

The [image catalog](src/lia/data/image_templates/catalog.json) is separate from LIA’s text templates. Two historical photographs are packaged for offline use. Ask for `/image galaxy` or `/image rocket`. Adding `web`, as in `/image web galaxy`, downloads the selected original directly from the pinned archive. LIA sends no chat text. It never writes web results or generated output into the catalog.

The archive contains NASA/ESA’s Hubble eXtreme Deep Field (2012) and SpaceX’s DSCOVR launch photograph (2015). See the [public-domain source notes](https://github.com/scikit-image/scikit-image/blob/v0.19.3/skimage/data/_fetchers.py) and [original checksums](https://github.com/scikit-image/scikit-image/blob/v0.19.3/skimage/data/_registry.py). Prism rejects known generator tags and requires an exact SHA-256 match to a reviewed original. This detects file changes and some generation markers. It cannot determine the origin of arbitrary images from pixels.

## Pulse music composer

For images and music, install the optional dependencies from the downloaded wheel in your terminal.

```console
python -m pip install "lia_pi-2.0.0a28-py3-none-any.whl[images,music]"
python -m lia
```

Alternatively, install from this checkout with `python -m pip install -e ".[music]"` on desktop.
Pulse uses NumPy for synthesis and FFmpeg for local MP4 export. A system FFmpeg
with libx264 and AAC takes priority over the imageio-ffmpeg binary.
Cofriend 1.4 on Android uses WAV.

In a LIA chat, try these messages in order.

```text
Make a 30-second lofi song with piano and guitar at 88 bpm seed 61
make it 2 minutes and 30 seconds
add choir and strings
remove guitar and drums
/music remix lofi 12s
/music remix no drums
/music variation
```

For a full track, try `/music lofi piano guitar strings 5m 88 bpm seed 61`.
Durations accept seconds, minutes or a clock value such as `2:30`. A five-minute
render can take a while. Pulse changes the harmony, dynamics and instrumentation
across sections and varies timing and tuning within each phrase.

Choose synthwave, lofi, ambient, house, trap, jazz, folk, classical, arcade, bossa, reggae or cinematic. Use 1–300 whole seconds,
60–180 BPM, an optional 32-bit unsigned seed and happy or dark harmony.
Remix reuses the previous composition settings in the same conversation.
Variation chooses a new seed. Use /music remix to return after changing topics.
You can layer piano, guitar, marimba, strings, bells, flute and choir over the arrangement.
Try `/music house marimba D minor 20s` and then `transpose it to G major`.
The choir synthesizes wordless vowels. Lead singing is limited to the small vocabulary described above.
Pulse renders all audio and a spectrum animation locally. Files remain in
`~/Music/LIA` or the folder specified by `LIA_MUSIC_DIR` until you delete them.

## Cofriend app downloads

- [Cofriend 1.6.0 for Windows](https://github.com/Expstudiooficial/Lia2.0/releases/tag/cofriend-v1.6.0-windows) — download and extract the ZIP, then open Cofriend.
- [Cofriend 1.6.0 for Android](https://github.com/Expstudiooficial/Lia2.0/releases/tag/cofriend-v1.6.0-android) — download and open the APK.

The Windows build is unsigned and the Android build is debug-signed. See [build and launch checks](https://github.com/Expstudiooficial/Lia2.0/actions). Export your chats before upgrading. Android may reject an in-place update when the signing key changes. Both releases include SHA-256 files and use the [full native source snapshot](https://github.com/Expstudiooficial/Lia2.0/tree/cofriend-v1.6.0-windows/cofriend).


## Work with the source

```console
git clone https://github.com/Expstudiooficial/Lia2.0.git
cd Lia2.0
python -m pip install -e .
python -m unittest discover -s tests -v
```

The library exposes the same engine used by the terminal client:

```python
from lia import LiaEngine

engine = LiaEngine()
try:
    chat = engine.memory.create_conversation("Example")
    engine.respond("My keys are in the blue pouch", conversation_id=chat)
    answer = engine.respond("Where are my keys?", conversation_id=chat)
    print(answer.text)
    print("\n".join(answer.trace))
finally:
    engine.close()
```

Try supported tasks such as graph questions, revised deadlines, changing item locations, word counting and simple Python list operations. The work is alpha quality. The starter data has limited coverage, so unrelated answers and missed phrasing remain possible. The test suite checks named behaviors in this public edition.

Read [the NTOC and PI specification](NTOC.md) for the architecture. See [Cofriend downloads and release packaging](docs/COFRIEND-RELEASES.md) for the desktop and Android app. The engine source is licensed under [GNU GPLv3](LICENSE).
