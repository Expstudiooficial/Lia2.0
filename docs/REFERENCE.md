# LIA Alpha 28 and Cofriend 1.6

## Try a conversation

Ask “What are we gonna do?” and reply “the second one” or “you pick”. Follow a coding suggestion with “how do I run it?” or “something for students”. In Slovak try “Čo by si chcel robiť dnes?” followed by “vyber ty”. An invitation and a definition have different meanings. “What does gonna mean?” asks for the definition.

The conversation rules keep a proposed activity, available choices and the current step in the conversation. They also cover some casual greetings, expressions of agreement, corrections and requests to listen. A reply can accept an idea in chat without granting permission to run a command. An old Roast mode preference no longer changes ordinary replies. Ask “roast me” for a light joke.

The engine uses explicit rules. A new phrasing, an unusual reference, a long story or an abrupt change of subject can still lead to an irrelevant answer. These examples describe tested behavior. They do not measure general intelligence.

## Use the new controls

* Drag the effort bar in the composer from Auto through Ultra high. The infinity button opens separate resource limits.
* Chat, Prism, Pulse and Voice can share one regular conversation. The Voice dialog has optional **Review before sending**. Edit the final transcript, send it or discard it. New microphone chunks are ignored during review. Mute or end the session to stop recording. Open Voice settings to change the input device, recognition language, voice or speech rate.
* Open **Cofriend Code** in the sidebar. Code has its own search, conversations and drafts. Choose a folder to grant the current thread access. Try “project summary”, “open invoice.py”, “find function total”, “review this file” or “rename total to subtotal”. Open the editor to see files, diffs, command output and undo points.
* The folder picker needs access to a local filesystem path. Some mobile document providers only expose virtual paths. Project commands require a supported executable on the device. Desktop development tools are not bundled with the Android APK.

| Folder permission | Project edits | Commands |
| --- | --- | --- |
| Ask (default) | Review proposed changes first | Confirm each command |
| Accept edits | Apply eligible edits inside the project | Confirm each command |
| Auto | Apply eligible edits and inspect supported changed files | Reuse an exact supported test command only after you explicitly trust it |

Rollbacks and destructive proposals still need review. A trusted command can run project code with your account's access to other files and the network. Only trust projects you know. Disconnecting, changing folders or leaving the Code thread clears access and command trust. The folder grant is never exported in a chat backup. The messages themselves can include file names and project information. Save work before closing a project session.

## What the template count means

Every counted template has stored text and an ID. The audit compares hashes of normalized texts across all sources. The numbers count different texts including short factual answers, word senses and inflections. Several texts can describe one subject. The total gives no accuracy estimate.

| Data set | Texts | What to try |
| --- | ---: | --- |
| Starter | 383 | What is the capital of France? |
| WordNet | 690,159 | What does bank mean? → as in the river → an example |
| CMUdict | 438,034 | How many syllables does strawberry have? → pronounce it |
| GeoNames | 644,333 | Where is Bratislava? → its time zone → its population |
| Unicode CLDR | 151,597 | How do you say Wednesday in Slovak? → and in German? |
| **Python wheel subtotal** | **1,924,506** | Includes all four reference files |
| Additional full packs | 1,081,920 | General, multilingual and programming material |
| **Full Cofriend catalog** | **3,006,426** | Includes the wheel subtotal and additional packs |

The four compressed reference files use about 40 MiB. The loader checks file sizes, hashes and directory counts, then reads small pages on demand. A bounded cache keeps eight decoded pages. Exact subject lookups stay separate from the SQLite keyword index. This preserves the keyword frequency calculations and lets Cofriend answer reference queries while it indexes the older packs. The first full SQLite build can still take time and several GiB of disk space. Two windows opening the same empty seed database now serialize the check and insert operation.

## Sources and limitations

All four data sets are transformed into local text and metadata records by [the builder](../tools/build_reference.py). The original license notices and [per-book manifest](../src/lia/data/reference/manifest.json) are bundled alongside them. The third-party data retain their own terms.

* [Princeton WordNet 3.0](https://wordnet.princeton.edu/) via the NLTK corpus archive. [License](../src/lia/data/reference/WordNet.txt). Word senses, examples and relationships reflect an older English dictionary. Some entries are dated or offensive.
* [Carnegie Mellon Pronouncing Dictionary](https://github.com/cmusphinx/cmudict) via cmudict 1.1.3. [License](../src/lia/data/reference/CMUdict.txt). Stress, syllables and rhyme groups come from US English pronunciations. Speakers and regional accents vary.
* Modified [GeoNames](https://www.geonames.org/) data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), from the cities1000 snapshot in geonamescache 3.0.2. [Attribution and changes](../src/lia/data/reference/GeoNames.txt) and [package license](../src/lia/data/reference/geonamescache.txt). Populations are snapshots, and distances are straight-line estimates between coordinates. Specify a country to disambiguate a place name.
* [Unicode CLDR](https://cldr.unicode.org/) via Babel 2.17.0. [Unicode terms](../src/lia/data/reference/Unicode.txt) and [Babel license](../src/lia/data/reference/Babel.txt). These are localized names of languages, places, currencies, weekdays and months. They cover a small part of translation.

## Reproduce the reference files

Use Python 3.11 in an isolated environment. The build checks input SHA-256 values before processing. Keep the four files under their original names. The installed engine uses only the standard library for lookup.

```sh
mkdir -p inputs
python -m pip download --only-binary=:all: --no-deps -d inputs cmudict==1.1.3 geonamescache==3.0.2 Babel==2.17.0
curl -fL https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip -o inputs/wordnet.zip
python -m pip install --no-deps inputs/babel-2.17.0-py3-none-any.whl
python tools/build_reference.py inputs rebuilt
```

Run the following checks from the public repository root on Linux. The full audit reads every reference page and holds the set of text hashes in memory. Allow space for the staged packs and SQLite snapshot.

```sh
PYTHONPATH=src python benchmarks/reference_audit.py
python cofriend/stage.py
PYTHONPATH=build/native/src python benchmarks/reference_audit.py
```

The Python wheel has the smaller catalog. A local clone with only seed data also reports the smaller total. The [full pack manifest](https://github.com/Expstudiooficial/Lia2.0/blob/main/cofriend/packs/manifest.json) describes the additional native packs.
