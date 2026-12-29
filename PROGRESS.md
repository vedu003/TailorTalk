# TailorTalk progress

What is finished and what is left. Updated at the end of every step.

**Last updated:** 29 December 2026
**Done so far:** all of Phase 1 is built
**Next:** try Phase 1 yourself (see below), then Phase 2, voice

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

- [ ] Recording in the page, with pause, timer and retry
- [ ] Voice to text (Whisper), then text to order fields (Gemini)
- [ ] Sending the recording straight to Gemini, as a second way to compare
- [ ] Check screen: doubtful values marked, and confirmed by the tailor before saving
- [ ] Typing still works when voice fails
- [ ] Run the 14 text examples from the requirements and report the results

Needs from the owner: a Gemini key in `.env`.

## Phase 3: photos

- [ ] Add up to 6 photos per garment, and try again if an upload fails
- [ ] Remove hidden data, such as location, from photos
- [ ] Delete the photo files when a garment, order or customer is deleted (marked `PHASE 3` in the code)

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
