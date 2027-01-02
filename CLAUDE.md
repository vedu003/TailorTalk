# TailorTalk

A phone-friendly web app where a tailor speaks one whole order, checks the filled form, and saves it.
The full brief is in [REQUIREMENTS.md](REQUIREMENTS.md). Read it before changing anything.

## The rule above all others
A wrong number spoils cloth, while an empty field only needs typing. The app must never guess,
never silently change a number, and never save anything before the tailor has checked it.

## How to work
- [PROGRESS.md](PROGRESS.md) says what is done and what is next. Read it first, and update it after
  every step.
- Build in small steps, inside the phases of REQUIREMENTS.md section 15. Stop after each step, run
  the tests, and explain in plain English how to try it. The owner is new to coding.
- Install packages only in the conda environment `tailortalkenv`, and pin them in `requirements.txt`.
- Secret keys go only in `.env`. Never print them, commit them, or ask for them in chat.

## Commands
```
conda activate tailortalkenv
python -m pip install -r requirements.txt
python -m app        # http://localhost:8001 (--wifi: also from a phone on the same wifi)
python -m pytest          # normal tests, no internet or keys
python -m pytest -m db    # database tests, in a throwaway Postgres (needs Docker)
python -m pytest -m whisper   # real voice model on tests/speech/ (downloads 1.6 GB the first time)
python -m eval.run_text       # text examples with the real Gemini. README has the one for recordings
python -m pytest -m browser   # the screens in Google Chrome, at phone and laptop sizes (some need Docker)
```

## Code
- Folders in `app/`: `core/` (settings, login), `database/` (Supabase, data shapes), `helpers/` (checks,
  garments, names, errors), `voice/` (reading recordings), `routers/` (API). The owner chose this over the flat layout in REQUIREMENTS.md.
  Put a new file in the folder that fits, and add it to "Where each file is" in README.md.
- Errors: raise `AppError` (`app/helpers/errors.py`). The page translates by `code`.
- Take `CurrentTailor` (`app/core/auth.py`) in every route that needs login, and use its `tailor.db`. Never
  share a Supabase client between requests.
- Never log or return names, phones, sizes, transcripts or tokens. `app/main.py` logs each request.
- `app/helpers/checks.py` only reports. It must never change a value or unit. Use `Decimal`, never float.
- Photos: removing a row does not remove its file. Whoever deletes rows that can have photos collects the paths first
  and calls `photo_files.remove` after. Every photo goes through `clean_photo`, which removes hidden data.
- Photos chosen on the order form stay in the page's memory until the order is saved. `sendChosen` in `js/photos.js`
  finds a new garment's id by its place in the order, and `placePhotos` refuses if the garments differ. Never guess.
- Typed numbers are read only in `static/js/numbers.js`, tested by Node through pytest. The server
  accepts plain decimals and refuses more than two decimal places.
- `tests/db/test_records.py` runs the whole app on a real Postgres and PostgREST, with only login faked.
  Test every new database query there: the real data service answers in ways a fake one hides.
- Tests use `tests/fake_supabase.py`, which stands in for Supabase over HTTP, with its photo storage. Extend it for new calls.

- Voice: every reader has the `VoicePipeline` shape in `app/voice/base.py`, and `make_pipeline` in
  `app/routers/voice.py` picks one. An example answer must always be marked `practice`, and shown as such.
- `app/voice/draft.py` turns what a reader heard into the form. Nothing is dropped silently: what fits no box goes
  to `unplaced`. The page enforces doubts about the recording; the server checks only ranges and dates on save.
- `av` opens only the two kinds in `app/voice/audio.py`. Never let it guess: some kinds can read other files. So
  Whisper gets sound from `decode()`, never the file, because its own reader guesses.
- Change `prompt.py` only when real answers show a need, and run `eval.run_text` after it. Judge voice by "wrong
  without a warning", not by how much is right. The free plan allows few requests, so run `eval` sparingly.
- `leftovers.py` guards against what Gemini leaves out. Never
  log an error's own text from Gemini: it can hold the words.
- `HINTS` in `whisper_stt.py` holds no numbers or names, because Whisper could write them down unspoken. After
  changing it, run the `whisper` tests.
- The Whisper model loads in a thread that `start()` begins. Import `faster_whisper` only inside `load_model`.

## Screens (`static/`)
- One page, no build step. `js/app.js` picks the screen from the address after `#`, `js/session.js` says
  which screens are allowed, and each file in `js/screens/` builds screens with `el()` from `js/dom.js`.
- Every text goes through `t("key")`, with the key in every file of `static/i18n/`. Never use `innerHTML`.
- Must work at 360 px and on a laptop: phone styles first, wider ones at the end of `css/app.css`. Buttons
  and inputs are at least 48 px high. Test each new screen at both sizes in `tests/browser/`.
- The look: `hero()` in `js/dom.js` makes the teal sheet with the heading, and `.content` below it starts with a `.card`
  that lies over its edge. Use the colour names at the top of `app.css`. Red, yellow and green only mean late or wrong,
  doubtful, and good. Each screen has one `.main` button, the peach one. Fonts are our own files: the CSP blocks others.
  `ART` in `js/dom.js` lists the parts of each large drawing in `art.svg`. The animations are in `app.css`.
- The order form's rules are in `js/draft.js`, with no page or network, and tested in `tests/js/`. A tap on
  "It's correct" is stored with the exact value, unit and reason, so any later change needs a new tap.
  `draftFromVoice` fills the same draft from a recording. Its doubts are the `marks` of a size.
- When the draft's shape changes, raise the number in `PREFIX` in `js/storage.js`.
- An order whose save got no answer (`pending`) must be sent again unchanged. Never let it be edited first.
- `tests/db/test_order_screens.py` runs the order screens on a real database (marks `db` and `browser`).
- Over `--wifi` the page is not on `https`, so the mic and `crypto.randomUUID` do not exist there.

## Database
- SQL files are in `supabase/migrations/`. The owner runs them by hand in Supabase's SQL editor, so
  never edit one that may already have been run. Add a new file instead.
- Orders are saved only through `save_order`. Its payload is described at the top of its file.
