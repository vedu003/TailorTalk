# TailorTalk progress

What is finished and what is left. Updated at the end of every step.

**Last updated:** 2 January 2027
**Done so far:** all of Phase 1, all of Phase 2, all of Phase 3, the new look, and the Orders menu
**Next:** Phase 4, step 1, measuring accuracy. It needs your recorded sample orders (see Phase 4 below)

## Coming back after a break

1. Read "To check or do" below.
2. Start the app:
   ```
   cd ~/Vedant_learning/TailorTalk
   conda activate tailortalkenv
   python -m app
   ```
   Then open http://localhost:8001. You should see the login or home screen.
3. If the app cannot reach Supabase, open your project at supabase.com. Free projects pause after about
   a week without use, and you can restart them there.
4. Tell Claude Code: "Read PROGRESS.md and do the next step."

## To check or do (owner)

- [x] Create the Supabase project and fill in `.env`
- [x] Run both database files in Supabase
- [ ] Set **Site URL** to `http://localhost:8001` in Supabase (README, setup part 5)
- [ ] Turn **Confirm email** off while testing (README, setup part 5)
- [x] Try a real sign up and save settings (README, "Try the screens")
- [x] Type and save an order yourself (README, "Type an order")
- [ ] Find, edit and delete a made-up order, and try the app on your own phone
- [ ] Try the mic and check screens on the laptop, with both example orders (README, "Speak an order")
- [x] Create a Gemini key and put it in `.env`
- [ ] Set `VOICE_PIPELINE=whisper_gemini` in `.env` and speak a few orders. Note which numbers it gets wrong (README,
      "Speak an order (your real words)")
- [ ] Choose a photo while typing a made-up order and save it. Then delete the order, and see in Supabase **Storage** that the file is gone
- [ ] Ask someone who reads Hindi well to check the Hindi screens (`static/i18n/hi.json`)
- [ ] Ask a real tailor to review the sizes and ranges in `app/helpers/garments.json`

## Phase 1: records without voice

- [x] **Step 1: project skeleton.** The app starts, reads `.env`, and names any missing setting.
- [x] **Step 2: database.** Tables, privacy rules, photo storage, customer search, and `save_order`,
      which saves a whole order or nothing.
- [x] **Step 3: login and settings.** Sign up, log in, log out, stay logged in, password reset, tailor
      settings, and a wait after too many wrong passwords.
- [x] **Step 4: garment lists and number checks.** Shirt and pant sizes, usual ranges, inches and cm,
      feet, delivery dates, and typed numbers such as 15 1/2 and ४०.
- [x] **Step 5: customers and orders.** Save, search, view, edit, delete and change status. They work on
      the test page, but have no screens yet.
- [x] **Step 6a: first screens, in English and Hindi, for phones and laptops.** Login, sign up, password
      reset, settings, and home with customer search and the orders to deliver.
- [x] **Step 6b: order screens.** Typed order form with several garments, warnings for doubtful sizes,
      choosing between customers with the same name, copying old sizes, customer page and order page.

**Phase 1 is finished when** a tailor can, on a phone-sized screen, sign up, type the example order, find
it by name and phone, and edit it, while a second tailor sees nothing of it.

## Phase 2: voice and check screen

- [x] **Step 1: recording.** Mic screen with timer, pause, time limit and retry. The recording is checked by the
      server and answered with example words (practice mode).
- [x] **Step 2: check screen.** The form opens already filled, still from the practice answer. Each value shows
      the words it came from, and doubtful ones must be confirmed.
- [x] **Step 3: voice to text (Whisper).** Your real words appear. Typing still works if it fails.
- [x] **Step 4: text to order (Gemini).** Real words fill the form. Try again if it fails.
- [x] **Step 5: compare.** Send the recording straight to Gemini as a second way, run the 14 text examples from
      the requirements, and report the results.

**Phase 2 is finished when** practice mode shows every kind of warning, a spoken order fills two garments, and typing
still works when Gemini fails.

### Results of the comparison (30 December 2026)

Text examples: all 14 from the requirements were right, and 7 more in English, Hindi and Gujarati. The answers can
differ a little each time.

Recordings: 7 made by a **computer voice**, some with noise. This is few, and a computer voice is not a tailor.

| | `whisper_gemini` | `gemini_audio` |
|---|---|---|
| **Wrong without a warning** | **2** of 40 | **4** of 38 |
| Wrong, with a warning | 4 | 0 |
| Left empty | 4 | 0 |
| Right, English | 24 of 26 | 24 of 26 |
| Right, Hindi | 6 of 14 | 10 of 12 |
| Seconds for each | 16 | 5 |
| What Google receives | the words | your voice |

`whisper_gemini` stays the normal way, because it had fewer wrong numbers without a warning. `gemini_audio` was much
better in Hindi, but it twice turned a real 14 into 40, and 34 into 32. Neither reaches the goal of 1 in 100. Real
recordings must decide (Phase 4).

## Phase 3: photos

- [x] **Step 1: photos on a saved order.** Add up to 6 for each garment, see them, delete them, and try again if an
      upload fails. Hidden data, such as the place, is removed. Deleting a garment, order or customer also deletes
      the photo files.
- [x] **Step 2: photos on the order form.** Choose photos while typing, checking or editing an order. They are sent after
      it is saved, each to its own garment.

**Phase 3 is finished when** photos show on the right garment, a failed upload can be repeated, and deleting an order
leaves no files behind.

## New look (extra, asked for by the owner)

- [x] **New design on every screen**, from the owner's three example websites: teal and peach, round cards, a drawing
      of a tailor's stand, and one large peach button for the main action. The name
      is a sewn label with a button as its "o", and a tap on it opens Home. Checked in English and Hindi, on a phone and
      a laptop.
- [x] **An eye in the password box**, in place of the Show button, and a moving drawing of its own for each page: the
      tailor's stand on Home, a sewing machine on login, and a voice, shirt and ticked order on create account.

## Orders menu (extra, asked for by the owner)

- [x] **Orders in the menu.** Every order, newest first, under month headings, with search by customer, a choice of status and
      **Show more**. Home still shows only the orders to deliver.

## Phase 4: accuracy

- [ ] Tool that measures how often voice gets sizes right, wrong or empty
- [ ] Compare both voice ways for each language, and improve from the results

Needs from the owner: about 20 recorded sample orders with made-up names.

## Phase 5: publish (only when the owner asks)

- [ ] Hosting with https, backups and a privacy notice
- [ ] Turn **Confirm email** on again, and set up a real email service
- [ ] Set `COOKIE_SECURE=true`, use the paid Gemini tier, and check the Supabase plan

## Questions still open

The app uses these answers until the owner decides.

| Question | Used for now |
|---|---|
| Which garments, and which sizes for each? | Shirt and pant lists from the requirements |
| Do most tailors use inches? | Yes |
| Which languages first? | English and Hindi screens, automatic speech language |
| Is email login fine for tailors? | Yes |

## Choices made while building

- The app runs on port 8001, because another program uses 8000 on this computer.
- The Gemini key is needed only when `VOICE_PIPELINE` is not `fake`.
- A size without a unit is refused by the database, never guessed.
- An edit that arrives without its garments, sizes or fabric is refused, so saved sizes are not wiped.
- Saving an order does not change its status. Status has its own action.
- A typed number that is unclear, such as `1,000` or `151/2`, is not read. The tailor types it again.
- A garment outside the list may use any known size name, but its sizes get no range check.
- A delivery date is checked against today in the tailor's own timezone.
- A doubtful size or date is saved only if it is marked as confirmed. The server checks this again.
- Phone search uses the last ten digits, so a number is found with or without its country code.
- The orders list shows at most 200 orders, and customer search at most 20 customers.
- Changing a garment keeps the typed sizes, but each must be confirmed, because a shirt's length is not a pant's.
- Copying sizes from the last order leaves out the fabric and notes. Each copied size must be confirmed.
- Editing an order does not ask again about sizes and dates that were confirmed before and did not change.
- An unfinished order is kept until it is saved, the tab is closed, or the tailor logs out. After a lost login it
  is given back only to the same tailor.
- If no answer comes while saving, the form is locked until it is sent again, so nothing is saved twice or lost.
- A recording stays in the page's memory until it has been read. It survives other screens, but not a refresh.
- A phone call, or anything else that cuts off the mic, ends the recording and keeps the part before it.
- The daily limit of recordings is counted in memory, so restarting the app starts the count again.
- The check screen is the order form, already filled. Practice mode has two example orders that take turns.
- A garment that was heard without a number or an age group is filled in as 1 and adult.
- Words that fit no box are shown at the top of the check screen. They do not stop the tailor from saving.
- If the words and the number differ, the tailor must confirm. For Hindi "paune", the app also accepts the next
  whole number in the words, because "paune solah" means 15.75.
- Only one unfinished spoken order is kept. The app asks before a new recording replaces it.
- "Copy sizes from last order" is not offered for a spoken order.
- `VOICE_PIPELINE=whisper` was added: words only, with no Gemini key. It is useful if Gemini is not wanted.
- The voice model loads beside the app, so login and typing work meanwhile. A recording sent too early is kept.
- Recordings are read one at a time. One that waits longer than a minute is kept, to be sent again.
- A recording that the app could not read, for example while loading, does not count towards the daily limit.
- When the language is found automatically, the check screen names it, because a wrong guess spoils the words. In a
  try with a computer voice, Hindi was once taken for English or Latin. Choosing the language avoids this.
- Whisper gets a hint with tailoring words in English and Hindi, so that "sleeve" is not heard as "slim" or "sleep".
  It does not fix numbers that sound alike, such as 14 and 40. The tailor must check every number.
- Every number that was heard but not used is shown at the top of the check screen, even another person's size. Gemini
  once left out all the sizes of an unclear order without saying so. Numbers spoken as words are not found this way.
- Gemini gets a list of the next 14 days, so that it reads a delivery date instead of calculating it.
- Only the words go to Gemini, never the recording. "Try filling again" counts towards the daily limit.
- When the name of a size was garbled, Gemini says so, and the tailor must confirm the size. Gemini had once guessed
  "hip" for an unclear word, and nothing had warned.
- With `gemini_audio`, silence is found on this computer and not sent. If Gemini fails, the recording is kept.
- A photo is made smaller on the phone before it is sent, to at most 1600 pixels, and cleaned again on the server.
- A photo that is not uploaded yet stays in the page's memory. It survives other screens, but not a refresh.
  After a refresh, the order form says how many photos to choose again.
- The order is saved first, and photos after it. A photo that fails never undoes or delays the order.
- A wrong file stops the save, so that the tailor notices it before the order is saved without that photo.
- If the order was changed on another phone before its photos could be sent, they are not put on a guessed garment.
  The tailor is asked to add them again.
- The same photo sent twice, because an answer was lost, is saved once.
- If a photo file cannot be deleted, its path is written in the terminal, so that it can be removed by hand.
- The red and yellow of one example website were left out of the design: here red means late or wrong, and yellow
  means doubtful.
- ¼, ½ and ¾ are shown in the phone's own font, because the new font draws them too small to read safely.
- The search on Orders finds every customer whose name or phone contains the text, and also the 20 that are spelt most
  like it. The customer search on Home gives 20 at most.
- Home shows the first 12 orders to deliver, with a button for the rest.
- A speaking language is chosen from 14 common in this region. The list is in `static/js/screens/settings.js`.
- The app can be opened only from this computer, unless it is started with `--wifi`.
- Passwords need at least 8 characters. After 5 wrong ones, there is a wait of up to 15 minutes.
- Resetting a password logs out every phone.

## Where to find things

| File | What it is for |
|---|---|
| [README.md](README.md) | How to set up, start and try the app |
| [REQUIREMENTS.md](REQUIREMENTS.md) | The full plan |
| [CLAUDE.md](CLAUDE.md) | Rules and commands for Claude Code |
| [app/](app/) | The server's code. README, "Where each file is", explains every file |
| [static/](static/) | The screens: page, look, and texts in each language |
| [supabase/migrations/](supabase/migrations/) | The database files |
| [tests/](tests/) | The automatic tests |
