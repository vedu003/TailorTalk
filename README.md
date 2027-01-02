# TailorTalk

A phone-friendly web app for tailors. The tailor speaks one whole order, checks the filled form, and
saves it to the customer's record. The full plan is in [REQUIREMENTS.md](REQUIREMENTS.md).
What is done and what is left is in [PROGRESS.md](PROGRESS.md).

**Where the project is now:** Phase 1 is built: a tailor can log in, type an order, find it, edit it and
delete it, on phones and laptops, in English and Hindi. Phase 2, voice, is built too: you can record an order
and the form fills itself in from your words. You check it, and then save. You can add
photos to each garment, before or after you save.

## First-time setup

You do this once.

### 1. Create a Supabase project
Supabase will hold the logins, orders and photos.

1. Go to https://supabase.com, sign up, and create a new free project.
2. Choose the region nearest your tailors.
3. Save the database password somewhere safe. The app does not need it.

### 2. Install the packages
Open a terminal and run:

```
cd ~/Vedant_learning/TailorTalk
conda activate tailortalkenv
python -m pip install -r requirements.txt
```

Always activate `tailortalkenv` first, so packages are installed only there.

### 3. Create your settings file

```
cp .env.example .env
```

Run this only once. Running it again replaces your filled-in `.env` with a blank one.

Open `.env` and fill in these three lines:

| Setting | What to put |
|---|---|
| `SUPABASE_URL` | The Project URL from your Supabase project |
| `SUPABASE_PUBLISHABLE_KEY` | The publishable key. It starts with `sb_publishable_` |
| `VOICE_PIPELINE` | `whisper_gemini` to fill the form from your voice (needs `GEMINI_API_KEY`), `gemini_audio` for the second way, `whisper` for your words only, or `fake` for example orders |

To find the URL and key, open your project in Supabase and look under **Project Settings**, in the API
sections. The **Connect** button at the top of the project page also shows them.

Leave the other lines as they are.

**Keep `.env` private.** Never share it or paste its keys into a chat. Do not use the Supabase
**secret** key: this app does not need it.

### 4. Create the database tables

Run each file **once**, in this order:

1. `supabase/migrations/20261228100000_tables.sql`: the tables, the privacy rules and the photo storage
2. `supabase/migrations/20261228100100_save_order.sql`: the function that saves a whole order

For each file:

1. Open your project in Supabase and click **SQL Editor** in the left menu.
2. Start a new query. Copy everything in the file, paste it in, and click **Run**.
3. You should see `Success. No rows returned`.

To check, open **Table Editor**. You should see seven tables: `customers`, `fabrics`, `measurements`,
`order_items`, `orders`, `photos` and `tailors`. They are empty for now.

### 5. Set up login in Supabase

1. In your project, open **Authentication**, then **URL Configuration**. Set **Site URL** to
   `http://localhost:8001` and save. Links in emails will open this address.
2. Open **Authentication**, then **Sign In / Providers**, then **Email**. Turn **Confirm email** off
   and save. This makes testing easier, because you can sign up without waiting for an email.

**Turn Confirm email on again before real tailors use the app.** Supabase's built-in email service is
only for testing. It sends very few emails, and may send only to members of your Supabase project.

## Start the app

```
cd ~/Vedant_learning/TailorTalk
conda activate tailortalkenv
python -m app
```

Open http://localhost:8001. You should see the login screen.

Press `Ctrl+C` in the terminal to stop the app.

## Try the screens

1. Open http://localhost:8001 and tap **Create account**. Use your own email address and a made-up
   password that you use nowhere else.
2. Fill in **Set up your shop** and save. You arrive at the home screen.
3. Open **Settings**, change **Screen language** to हिन्दी and save. The whole app is now in Hindi.
4. Tap **Log out**, then log in again. Your settings are still there.

### Speak an order (your real words)
1. Open `.env`. Put your Gemini key after `GEMINI_API_KEY=` (see below), and change the voice line to
   `VOICE_PIPELINE=whisper_gemini`. Save, stop the app with `Ctrl+C`, and
   start it again.
2. Wait until the terminal says `whisper model=turbo is ready`. The very first time, the voice model is downloaded
   (about 1.6 GB), so leave the app running until then. You can use the rest of the app meanwhile.
3. In **Settings**, choose the **Language you speak**. This works better than finding it automatically.
4. Tap **Speak an order**, then **Start**. Read out an order with a made-up name, then tap **Stop**.
5. The form opens, filled in from your words. Compare every number with what you said. Yellow boxes must be
   confirmed or corrected. Numbers that were heard but not used are listed at the top.
6. If the form filler is busy, your words are still shown. Tap **Try filling again**, or type the order.

Your voice is turned into words on this computer, and the recording is never sent or saved. The **words** are sent to
Google's Gemini, which puts them in the form. On Gemini's free plan, Google may use them to improve its products, so
**use only made-up customers** until you have the paid plan.

**The second way:** with `VOICE_PIPELINE=gemini_audio`, Gemini listens to the recording itself. It is faster, but
**your voice is then sent to Google**. "Compare the two voice ways" below says which one makes fewer mistakes.

**To get a Gemini key:** open https://aistudio.google.com/apikey, sign in, click **Create API key**, and copy it into
`.env`. Never share it. The free plan allows only a few orders a minute.

**To be understood better:** choose your language in Settings, keep the mic close, speak slowly, and pause a little
after each size. Numbers that sound alike, such as 14 and 40, are the hardest. Check every number.

If your computer is slow, use `WHISPER_MODEL=small` in `.env`. It is faster, but makes more mistakes.

### Speak an order (practice mode)
This shows the filled check screen. It needs `VOICE_PIPELINE=fake` in `.env`, and a restart of the app.

1. On the home screen, tap **Speak an order**, then **Start**. Allow the microphone when the browser asks.
2. Say anything, try **Pause** and **Go on**, then tap **Stop**.
3. **Check the order** opens, already filled. **It is an example, not what you said.**
   Under each size you see the words it came from. Nothing is saved yet.
4. The first recording after starting the app gives a clear order, for Ramesh. Tap **Save order** to save it.
5. Record again. This time the order, for Suresh, is full of doubts. Two numbers are wrong on purpose: the
   shoulder says 13, but the words say 18. The button at the bottom counts what is left to check. For each
   yellow box, correct the number, or tap **It's correct**. Only then can you save. After that, the two
   examples take turns.
6. Try it without a connection: start recording, stop the app with `Ctrl+C`, then tap **Stop**. Your
   recording is kept. Start the app again and tap **Use this recording**.

Recordings are never saved. They are gone when you refresh or close the page.

### Type an order
Use made-up customers while testing.

1. On the home screen, tap **Type an order**. Type the name `Ramesh` and the phone `98000 01234`, and
   choose a delivery date.
2. Tap **Shirt** and type chest `40`, length `29` and sleeve `15 1/2`. Open **Fabric** and fill it in.
3. Tap **Pant** and type waist `34` and length `40`.
4. Change the chest to `102`. The app asks about it, and does not save until you tap **It's correct** or
   **Change to 102 cm**. Put `40` back.
5. Tap **Save order**. Sizes you left empty do not stop you.
6. On the home screen, search for `ramesh` or `1234`. Open the customer, then the order, and try **Edit
   order** and the status buttons.
7. Type another order for `Ramesh`. The app asks whether it is the same customer. Tap **Yes, this one**, then try
   **Copy sizes from last order**. You must confirm each copied size.

If you leave the form or refresh the page, the unfinished order stays until you close the tab or log out.

### See all orders
1. Tap **Orders** in the menu at the top. Every order is there, newest first, under the month in which it was taken.
2. Tap **To do**, **Ready**, **Delivered** or **Cancelled** to see only those, and **All** to see every order again.
3. To find an old order, type the customer's name or phone in the search box. It looks through all orders, and works
   together with the status buttons.
4. Tap an order to open it. After 30 orders, tap **Show more**.

Home still shows only the orders to deliver, with the most urgent first.

### Add photos to an order
**While you type or check an order:**
1. Under each garment, open **Photos**.
2. Choose what the photo will show: the design, the fabric, or an example to follow.
3. Tap **Choose photos**, or on a phone **Take a photo**. A garment can have 6 photos. **Leave it out** removes one.
4. Tap **Save order**. The order is saved first, and then the photos are uploaded. You see them on the order.

**On a saved order:** open it, and use **Photos** under a garment in the same way. Tap a photo to see it large, or to
delete it.

If a photo cannot be uploaded, the order is still saved. The photo says **Photo not uploaded**, and you can tap
**Try again**. Until then, do not refresh or close the page, because the photo is only in the page's memory. If you
do refresh an unfinished order, the form tells you how many photos to choose again.

Photos are private: each link to one works for an hour, and only your login can ask for it. The place and phone that a
camera writes into a photo are removed. When you delete a garment, an order or a customer, their photos are deleted too.
To see the files, open **Storage** in Supabase, then **order-photos**.

### See the phone size on your laptop
Open the app in Chrome, press `F12`, then `Ctrl+Shift+M`. Choose a phone at the top of the window.

### Open it on your real phone
1. Connect the phone and the laptop to the same wifi.
2. Stop the app with `Ctrl+C`, and start it with:
   ```
   python -m app --wifi
   ```
3. On the phone, open the address that the terminal shows after "On a phone on the same wifi".

Do this only on a wifi you trust, such as at home, and only with a made-up password: this link is not
encrypted, and others on the wifi can open the login page. If the phone cannot connect, the laptop's
firewall may be blocking port 8001. The mic will not work this way, because phones allow it only on
`https`. For now, try the mic on the laptop at http://localhost:8001. A phone with `https` comes later.

## The test page

http://localhost:8001/docs shows what the server does behind the screens. You do not need it to use the app. Log in on the normal screens
first. For each action: click its name, click **Try it out**, fill in the box, then click **Execute**. The
answer appears under **Server response**. If the `X-Requested-With` box is empty, type `TailorTalk`.

## Try the size checks

On the test page, open **POST /api/orders/check** and send:

```
{
  "customer": {"name": "Ramesh"},
  "items": [
    {"garment": "shirt", "measurements": [{"key": "chest", "value": "102", "unit": "in"}]}
  ]
}
```

You should see `unit_mismatch` with `"suggested_unit": "cm"`, because 102 inches is too big for a chest
but 102 cm is normal. You also see which shirt sizes are missing. Change `102` to `40` and the warning
goes away. This only checks. It saves nothing.

## Try saving and finding an order

On the test page, logged in and with your settings saved:

1. **POST /api/orders**: save the example order. Use made-up customers while testing.
   ```
   {
     "client_request_id": "11111111-1111-4111-8111-111111111111",
     "customer": {"name": "Ramesh", "phone": "9800001234"},
     "order_date": "2026-12-28",
     "delivery_date": {"value": "2027-01-01", "confirmed": true},
     "items": [
       {"garment": "shirt",
        "fabric": {"type": "cotton", "colour": "blue", "length": "2.5", "source": "shop"},
        "measurements": [{"key": "chest", "value": "40", "unit": "in"},
                         {"key": "length", "value": "29", "unit": "in"},
                         {"key": "sleeve", "value": "24", "unit": "in"}]},
       {"garment": "pant",
        "fabric": {"type": "terry wool", "colour": "grey", "source": "customer"},
        "measurements": [{"key": "waist", "value": "34", "unit": "in"},
                         {"key": "length", "value": "40", "unit": "in"}]}
     ]
   }
   ```
   You get the order's `id`. Send it again: you get the same `id`, because a double tap saves only once.
   To save another order, change any digit of `client_request_id`.
2. **GET /api/customers**: type `ramesh` or `1234` in the `q` box. Ramesh is found.
3. **GET /api/orders/{order_id}**: paste the order's `id`. You see both garments, each with its own sizes.
4. **PATCH /api/orders/{order_id}/status**: send `{"status": "ready"}`.
5. Open http://localhost:8001 again. The order shows under **Orders to deliver** while it is `pending`.
6. **DELETE /api/orders/{order_id}**: removes the order. This cannot be undone.

If you change the chest to `102`, saving is refused with `needs_checking`. That is the app's main rule at work.

## Change the garments and sizes

The lists are in `app/helpers/garments.json`. For each size, `adult` and `child` hold the lowest and highest
usual number, **in inches**. A size outside them is not refused: the tailor is asked to confirm it.

After changing the file, stop the app with `Ctrl+C` and start it again. If the file has a mistake, the
app says where it is. **Please ask a real tailor to review these numbers.** They are only a starting point.

## Run the tests

```
python -m pytest
```

The last line should say that all tests passed. The tests need no internet and no keys.
The number-reading tests also need Node, and are skipped without it.

The database tests are separate because they need Docker. They use a temporary database on this
computer and never touch your Supabase project:

```
python -m pytest -m db
```

The screen tests open the real screens in Google Chrome, at phone and laptop sizes. You do not see a
window. Some of them also need Docker, because they save orders in a temporary database:

```
python -m pytest -m browser
```

One more group reads a few recordings with the real voice model. It downloads the model if you do not have it:

```
python -m pytest -m whisper
```

## Compare the two voice ways

These two tools use the real Gemini, so they need your key and the internet. On the free plan they sometimes wait
for Google. They save nothing in Supabase.

**Text examples.** Sends the example sentences in `eval/text_cases.json` to Gemini, and says which are right:

```
python -m eval.run_text
```

**Recordings.** Try it first with the computer-made recordings of this project:

```
python -m eval.run_audio --pipeline whisper_gemini --folder tests/speech
python -m eval.run_audio --pipeline gemini_audio --folder tests/speech
```

Look first at **WRONG WITHOUT A WARNING**: wrong numbers that nobody would be asked about. The way with fewer of
these is the better one, even if the other gets more sizes right.

**With your own voice.** This tells you far more than a computer voice:

1. Record an order with your phone's voice recorder, with a made-up name. It must be an `.m4a`, `.mp4` or `.webm` file.
2. Copy it to the folder `eval/audio/` (create it once), for example as `order1.m4a`. This folder never goes to GitHub.
3. Beside it, create `order1.json` with what you **really said**:
   ```
   {
     "language": "hi",
     "unit": "in",
     "items": [
       {"garment": "shirt", "sizes": {"chest": 40, "length": 29, "neck": 15.5}},
       {"garment": "pant", "sizes": {"waist": 34, "length": "102 cm"}}
     ]
   }
   ```
   `language` is `hi`, `en`, `gu` and so on, or `auto`. The names of the sizes are those in
   `app/helpers/garments.json`. For another garment, write its name as spoken, such as `"Kurta"`.
4. Run the two commands above without `--folder tests/speech`.

## Add a screen language

1. Copy `static/i18n/en.json` to a new file, such as `gu.json`, and translate the texts on the right.
2. Add one line for it in `static/i18n/languages.json`.
3. Run `python -m pytest`. It tells you if a text is missing.

## Where each file is

```
app/                     the server (Python)
  __main__.py            starts the app: python -m app
  main.py                puts all the parts together, and adds the safety rules for every request
  core/                  START-UP AND SAFETY
    config.py            reads the settings from .env
    auth.py              login cookies, who is logged in, and the wait after wrong passwords
  database/              DATA
    db.py                the connection to Supabase
    models.py            the shape of the data: what a customer, order or size must look like
    photo_files.py       the photo files in Supabase's private storage
  helpers/               SMALL TOOLS THAT MANY FILES USE
    checks.py            finds sizes and dates that look wrong
    garments.json        the lists of garments, sizes and usual ranges. You can change this one
    garments.py          reads garments.json and checks it for mistakes
    uploads.py           receives a recording or photo, and refuses one that is too large
    photos.py            checks a photo, makes it smaller, and removes hidden data such as the place
    names.py             prepares names and phone numbers for saving and searching
    errors.py            the error messages that the server sends to the screens
  voice/                 READING RECORDINGS
    base.py              what every way of reading a recording looks like, so they can be swapped
    fake.py              practice mode: two example orders that take turns
    extracted.py         the shape of what the AI hears in a recording
    draft.py             turns that into a filled form, and marks every doubt
    whisper_stt.py       turns a recording into words, on this computer
    gemini.py            fills the fields with Google's Gemini, from the words or from the recording
    prompt.py            the instructions that Gemini gets
    leftovers.py         finds numbers that were heard but not used
    audio.py             checks that a recording is real and not too long
    limit.py             how many recordings each tailor may send in a day
  routers/               WHAT THE SCREENS CAN ASK FOR, under /api
    auth.py              sign up, log in, log out, reset password
    profile.py           the tailor's settings
    garments.py          sends the garment lists to the order form
    customers.py         search, view, edit and delete customers
    orders.py            check, save, list, view, edit and delete orders
    photos.py            add and delete photos
    voice.py             takes a recording and answers with a filled form to check

static/                  the screens (what the tailor sees)
  index.html             the one page that holds every screen
  css/app.css            colours, sizes and layout. The colours are at the top
  fonts/                 the Poppins letters, for English and Hindi, with their free licence
  art.svg, icons.svg     the drawings on Home, login and create account, and the small pictures on buttons
  i18n/                  all the words, one file for each language
  js/app.js              starts the page and shows the right screen
  js/screens/            LOGIN, SETTINGS, HOME, ORDERS (the list), SPEAK, ORDER FORM, ORDER and CUSTOMER, one file each
                         (the check screen is the order form, already filled)
  js/draft.js            the rules of the order form
  js/photos.js           choosing, sending and showing photos
  js/recorder.js         the microphone
  js/numbers.js          reads typed numbers such as 15 1/2
  js/dates.js            today, late, tomorrow
  js/records.js          how customers, sizes and orders are written on the screens
  js/form.js, dom.js     build the boxes, buttons and messages
  js/api.js              talks to the server
  js/session.js          who is logged in, and which screens are allowed
  js/storage.js          keeps an unfinished order if the page is refreshed
  js/i18n.js             finds the words in the right language

supabase/migrations/     the database tables. Already run in Supabase, so do not change them
eval/                    measures how well voice works, with the real Gemini
  text_cases.json        example sentences, and what must come out
  run_text.py            tries the sentences
  run_audio.py           tries recordings
  compare.py             finds the differences
tests/                   the automatic tests
  speech/                recordings of a computer voice, with what was said
```

Some files share a name on purpose. `core/auth.py` knows **who** is logged in, and `routers/auth.py` is what
the login screen **calls**. In the same way, `helpers/garments.py` reads the list, and
`routers/garments.py` sends it.
`helpers/photos.py` cleans a photo, and `routers/photos.py` is what the page calls.

## If something goes wrong

| What you see | What to do |
|---|---|
| `TailorTalk cannot start. Please fix your .env file` | Fill in the settings it names in `.env`, then start again |
| `already exists` in Supabase's SQL Editor | That file was already run. Do not run it again. Go on to the next one |
| "Check your email" after creating an account | Confirm email is on. Open the link in the email, or see setup part 5 |
| `missing_header` on the test page | Type `TailorTalk` in the `X-Requested-With` box |
| "The form filler did not answer" | Gemini was busy, or the key in `.env` is wrong. Your words are kept. The terminal shows `status=400` for a wrong key, and 503 when Google is busy |
| "Voice is still getting ready" | The voice model is loading or downloading. Your recording is kept, so tap **Use this recording** a little later |
| `whisper model=... did not load` in the terminal | Check the internet and the `WHISPER_` lines in `.env`. The next recording tries again |
| "Too many wrong passwords" | Wait 15 minutes, or restart the app |
| `No module named ...` | Run `conda activate tailortalkenv`, then the install command in setup part 2 |
| `Address already in use` | TailorTalk may already be running in another terminal. Stop it there with `Ctrl+C`. If it is not, change `PORT` in `app/__main__.py` to another number, such as 8002 |

