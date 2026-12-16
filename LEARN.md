# Learning Guide: How Robot Friend Works

Read this alongside the code. Every file also starts with a **LESSON** comment.

## The big picture

A robot friend has three parts, a bit like you do:

| Part | Robot | You |
|---|---|---|
| **Senses** | microphone, camera | ears, eyes |
| **Brain** | Claude (an AI, running on the internet) | brain |
| **Body** | speaker, screen, motors | mouth, face, neck |

In **phase 1** we build only the brain. You type instead of talk, and it types
back instead of speaking. Senses and body get added later, one at a time.

```
 you type ──► main.py ──► brain.py ──► Claude (on the internet)
                │             ▲              │
                │             └── tools ◄────┘  (e.g. "set a reminder")
                ▼
          reminders.py ◄── alarm clock checks every 15 s
```

## The files

| File | What it does |
|---|---|
| `main.py` | Starts everything. Reads what you type, prints replies, and runs the alarm clock. |
| `robot_friend/personality.py` | **Who the robot is.** Change the name and the character here. |
| `robot_friend/brain.py` | Talks to Claude. Holds the memory. Runs the agent loop. |
| `robot_friend/reminders.py` | Plain Python that stores reminders in `reminders.json`. |
| `tests/test_phase1.py` | Checks it all works, using a pretend Claude (free and offline). |

## Five ideas to understand

1. **System prompt:** instructions sent before every chat that set the robot's personality.
2. **Claude has no memory.** We resend the whole conversation every time, and that list *is* the robot's memory. Quit the program and it forgets the chat (reminders are saved to a file, so they survive).
3. **Tools:** Claude can only write words. To *do* something, it asks us to run a tool, we run real Python code, and we tell Claude the result.
4. **The agent loop:** ask Claude, and if it wants a tool, run it and ask again. Repeat until it just talks.
5. **Threads:** two jobs at once. Your typing runs in one, and the alarm clock runs in the other.
6. **Routing (two brains):** a cheap, fast model (Haiku) does the everyday work. When a question is too hard, it uses the `ask_expert` *tool* to pass it to a big, clever model (Opus). The expert is just another tool!

```
 "remind me at 3"      ──► Haiku ──► add_reminder tool           (≈ 0.02p)
 "how do black holes   ──► Haiku ──► ask_expert tool ──► Opus     (≈ 1-2p)
  evaporate?"                 ◄──── answer in Bolt's voice ◄──┘
```

When you see `(robot is using tool: ask_expert)`, Bolt is calling its clever friend.

## Setting it up on your computer

You need **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/)).

**1. Get an API key.** This is a password that lets your program use Claude.
Make an account at [platform.claude.com](https://platform.claude.com), add a little credit,
and create a key. **Never share it or put it in your code.** Anyone who has it can spend your money.

**2. Get the code and install the libraries** (in a terminal, inside the project folder):

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate
```

(On Windows use `.venv\Scripts\activate` instead.)

```bash
pip install -r requirements.txt
```

**3. Give the program your key** (only for this terminal window):

```bash
export ANTHROPIC_API_KEY="paste-your-key-here"
```

(On Windows PowerShell: `$env:ANTHROPIC_API_KEY="paste-your-key-here"`)

**4. Run the tests, then the robot:**

```bash
python -m pytest
```

```bash
python main.py
```

## Running the brain on your mini PC (Docker)

Your mini PC is on all the time, so it's a good home for the brain. Docker
runs Bolt in its own sealed box, next to Home Assistant, without either one
getting in the other's way.

| Word | Meaning |
|---|---|
| **Image** | The sealed box, built from the recipe in `Dockerfile` |
| **Container** | A running copy of the image |
| **Volume** | A saved folder that survives rebuilds (Bolt's reminders live here) |
| **compose.yaml** | The settings for running it: key, time zone, restart rules |

On the mini PC (you'll need `git` installed), run these one at a time:

```bash
git clone https://github.com/thatlukeguy1/robotFriend.git
```

```bash
cd robotFriend
```

```bash
cp .env.example .env
```

```bash
nano .env
```

Put your API key in `.env`, check the time zone, then save (Ctrl+O, Enter, Ctrl+X).

```bash
docker compose up -d --build
```

Bolt's brain is now running in the background as a **web server**.

### Chatting from your phone or computer

1. Find the mini PC's address on your home network:
```bash
hostname -I
```
   The first number, something like `192.168.1.50`, is its address.
2. On your phone (connected to the same Wi-Fi), open a browser and go to
   `http://192.168.1.50:8770`, using your own number. Bookmark it!

If the page shows a **different** program, something else on the mini PC
already uses door 8770. Pick another number for `BOLT_PORT` in `.env` (see
"Port clash" below).

If the page won't load from your phone but works on the mini PC itself
(`http://localhost:8770`), the mini PC's firewall may be blocking door 8770.
On Ubuntu, this opens it:

```bash
sudo ufw allow 8770/tcp
```

**Safety:** Bolt is locked with a password (see "The lock" below). Even so,
**never** set up "port forwarding" for 8770 on your router: the lock is for your
home network, not the whole internet.

### Port clash: "address already in use"

Each door (port) can only be used by one program. To see which doors are taken:

```bash
docker ps --format "table {{.Names}}\t{{.Ports}}"
```

Choose a number that isn't in that list, set `BOLT_PORT=` to it in `.env`, then:

```bash
docker compose up -d --force-recreate
```

### Looking after it

To update Bolt after new code is pushed to GitHub:

```bash
git pull && docker compose up -d --build
```

To see what Bolt has been doing (handy for spotting errors):

```bash
docker logs bolt --tail 30
```

To check it's healthy (it should say `healthy`):

```bash
docker ps --filter name=bolt
```

## Phone notifications via Home Assistant

Reminders show on the web page only while it's open. To make your **phone buzz**
even when it's locked, Bolt can ask Home Assistant to send a notification.
(Read the LESSON at the top of `robot_friend/home_assistant.py` first.)

You need the **Home Assistant Companion app** on your phone, logged in to your HA.

**1. Find your phone's notify action**
In Home Assistant: **Settings → Developer tools → Actions**. Type `notify.mobile_app`
in the search box. You'll see something like `notify.mobile_app_lukes_phone`.
Copy the part after `notify.`, e.g. `mobile_app_lukes_phone`.

**2. Make an access token**
In Home Assistant: click your **name/profile** (bottom left) → **Security** tab →
scroll to **Long-lived access tokens** → **Create token** → name it `Bolt`.
Copy it straight away; HA only shows it once.

⚠️ This token can control your **whole home**. Only ever paste it into `.env` on
the mini PC. Never into a chat, a message, or GitHub. If it ever leaks, delete it
in the same place in HA and make a new one.

**3. Add three lines to `.env`** on the mini PC (`nano .env`):

```
HA_URL=http://192.168.4.58:8123
HA_TOKEN=paste-the-token-here
HA_NOTIFY=mobile_app_lukes_phone
```

**4. Restart Bolt so it reads the new settings:**

```bash
docker compose up -d --force-recreate
```

**5. Send a test notification:**

```bash
docker exec bolt python -m robot_friend.home_assistant "Hello from Bolt!"
```

You should see `✅ Sent!` and your phone should buzz. If you get `❌`, the message
says what's wrong: a bad token, a wrong action name, or a wrong address.

**6. The real test:** lock your phone, and ask Bolt (from a computer) to remind
you of something in 2 minutes.

## Voice: talking to Bolt

Read the LESSON at the top of `robot_friend/voice.py` first. Bolt's voice is two
extra containers that start alongside the brain:

| Container | Job | Port |
|---|---|---|
| `wyoming-whisper` | **Ears:** your voice → text | 10300 |
| `wyoming-piper` | **Mouth:** text → Bolt's voice | 10200 |

```
 🎤 hold to talk ──WAV──► Bolt ──► Whisper ──"remind me…"──► Claude
 🔊 Bolt speaks  ◄──WAV── Bolt ◄── Piper  ◄──"Done! I'll…"──┘
```

### Setting it up

```bash
cd ~/robotFriend && git pull && docker compose up -d --build
```

The **first** start downloads the speech models (a few hundred MB), so give it a
few minutes. Check progress with `docker logs wyoming-whisper`; it's ready when
it says `Ready`. Then test the ears and mouth together:

```bash
docker exec bolt python -m robot_friend.voice selftest
```

Piper says a sentence, Whisper listens to it, and you should see `✅ Voice is working!`
plus how many seconds each part took.

**Change the voice:** listen to the options at
[rhasspy.github.io/piper-samples](https://rhasspy.github.io/piper-samples/), then set
`PIPER_VOICE=` in `.env` and run `docker compose up -d`.

**Talking while thinking.** Bolt doesn't wait for Claude's whole reply any more.
Each sentence is turned into speech the moment Claude finishes writing it, and
played straight away while Claude carries on (read "Talking while thinking" in
`server.py` and the LESSON in `robot_friend/sentences.py`). In testing, Bolt
started talking after about 2 seconds instead of 4½.

**How long does each step take?** After you talk to Bolt, the chat page shows it
under what Bolt heard: *heard in* (Whisper), *first words* (how long until Claude's
first sentence was ready) and *talking after* (from letting go to hearing Bolt).
The same goes in the log: `docker logs bolt | grep "voice:"`. Speed up whichever is slowest:

| Slow step | What to try (in `.env`, then `docker compose up -d`) |
|---|---|
| **heard in** (Whisper) | `WHISPER_MODEL=tiny-int8`: about twice as fast, slightly more mistakes |
| **thought** (Claude) | Usually the internet or a hard question (watch for the expert being asked) |
| **voiced** (Piper) | Use a `low` voice instead of `medium` in `PIPER_VOICE` |

`WHISPER_BEAM=1` (the default) makes Whisper try one guess instead of several:
measured about 15% faster with the same words.

**Accuracy tips** (in `.env`):

- `WHISPER_OPTIONS=--vad-filter` throws away silence and background noise before
  Whisper listens. It stops Whisper inventing words like "Thank you." from hiss.
- `WHISPER_HINT=` lists words Whisper should expect: names, rooms, devices
  (e.g. `WHISPER_HINT=Bolt. Home Assistant. Amy. Desk lamp. Logs.`). It *may*
  help with tricky words; it isn't guaranteed.
- Bolt is told its words come from speech recognition, so it works out what
  you meant from small mistakes ("ham assistant logs").

### Talking from your phone

Hold the 🎤 button, speak, and let go. Bolt shows what it heard, replies, and talks back.

**Microphone:** browsers only allow it on secure `https://` pages. Once your phone
trusts Bolt's HTTPS stamp (see "HTTPS" below), it just works. Before that:

- **Android (Chrome):** go to `chrome://flags/#unsafely-treat-insecure-origin-as-secure`,
  type `http://192.168.4.58:8770` in the box, set it to **Enabled**, and relaunch Chrome.
  (This trusts **only** Bolt's page.)
- **Laptop (Chrome or Edge):** the same flag works.
- **iPhone:** Safari has no such switch, so the mic button will explain it's blocked.
  Typing still works.

### Using the same voice in Home Assistant

1. In HA: **Settings → Devices & services → Add integration → Wyoming Protocol**.
   Host `192.168.4.58`, port `10300`. Do it again with port `10200`.
2. **Settings → Voice assistants →** open your assistant (or add one). Set
   **Speech-to-text** to `faster-whisper` and **Text-to-speech** to `piper`.
3. In the Home Assistant phone app, tap the Assist button and talk. HA's own
   assistant now uses Bolt's ears and mouth, all running on your mini PC.

### "Hey Bolt" (coming with the Pi)

Wake words run on the device with the microphone, so "Hey Bolt" comes in phase 2.
It's a **custom** wake word, so we'll need to train a small model for it.

## Smart home control

Bolt can now find, read and control your Home Assistant devices: "turn the desk
lamp to 40%", "is the lounge warm?", "turn off all the lights". Read the LESSON
at the top of `robot_friend/home_assistant.py`.

It uses the same `HA_URL` and `HA_TOKEN` as phone notifications, so if those work,
this works. After updating, `docker logs bolt` should show:

```
Smart home control: ON (blocked: lock)
```

### What Bolt can't touch

`HA_BLOCKED_DOMAINS` in `.env` lists the kinds of device Bolt can **never see or
control**. It's enforced in Python, so no clever wording can talk Bolt past it.
The default is `lock`. Worth thinking about:

| Domain | Why you might block it |
|---|---|
| `alarm_control_panel` | Bolt could disarm the alarm |
| `cover` | Garage doors and gates are covers too |
| `script`, `automation` | A script that unlocks a door would get around the lock block |

Remember that anyone on your Wi-Fi (and, once the Pi arrives, anyone Bolt can
hear) can ask Bolt to do things. To change the list, edit `.env`, e.g.
`HA_BLOCKED_DOMAINS=lock,alarm_control_panel,cover`, then run `docker compose up -d`.

### Things to try

- "What lights do I have?"
- "Turn the desk lamp on at 30 percent."
- "What's the temperature in the lounge?"
- "Can you unlock the front door?" (it should say it can't)

## Long-term memory

Bolt now keeps a diary of important facts. Read the LESSON at the top of
`robot_friend/memory.py`.

| | Short-term memory | Long-term memory |
|---|---|---|
| What | The current conversation | Facts Bolt chose to write down |
| Where | `brain.messages` (in the computer's memory) | `memories.json` (saved on disk) |
| How long | Until 30 quiet minutes, or New chat | Until you (or Bolt) delete it |

Bolt saves a memory with its `remember` tool. At the start of every new
conversation it reads the whole list, so "Bolt, my sister's called Amy" today
means "How's Amy?" can make sense next week.

**A new memory joins the list from Bolt's *next* conversation.** Claude rejects
a conversation whose beginning has been changed, so we never edit it mid-chat.
To use a memory straight away, press **New chat**.

### Seeing and deleting memories

Tap **🧠** on the chat page to see everything Bolt remembers, and ✕ to delete any
of it. You can also just say "forget that my sister's called Amy".

### Things to try

1. "Remember that I hate mushrooms."
2. Press **New chat** (or wait 30 minutes).
3. "Can you suggest a pizza for me?"
4. Open 🧠 and look at what Bolt wrote down.

**Remember:** everyone who talks to Bolt adds to the same memory. Bolt won't
save passwords or bank details, but it's worth checking 🧠 now and then.

## Bolt's face

Bolt has **one 2.8" screen** (320 × 240) showing two rounded-square eyes,
eyebrows and a small mouth. The face is drawn by code about 60 times a second.
Read the LESSON at the top of `web/face.js`.

| File | What it does |
|---|---|
| `web/expressions.json` | **The personality of the face.** Every expression as a handful of numbers |
| `web/face.js` | Draws the face in a browser (the chat page, login page and Studio) |
| `web/studio-face.js` | The Studio's Face tab |
| `pi/bolt_body/face.py` | Draws the same face in Python, for the robot's screen |

Both drawing programs read the same `expressions.json` and use the same maths,
so what you design on your phone is what the robot will show. To check the
Pi's version: `cd pi && python -m bolt_body.face preview face.png`.

### The Studio: Face tab

Open **`http://192.168.4.58:8770/studio`**, or tap **🎨** (or Bolt's eyes) on the chat page.
The **Face** tab is where you design it.
The eyes stay pinned at the top while you scroll, so you always see your changes.

- **Expressions:** tap one to edit it. **Add** makes a new one (a copy of the
  current one, so you start from something). **Delete** removes one you made;
  the seven Bolt needs can't be deleted.
- **Both eyes / Left / Right:** choose which eye the sliders change. When the
  eyes are set differently, "eyes differ" shows next to that slider. **Make both
  eyes match** undoes one-eye changes for that expression.
- **Eyebrows only when they matter:** brows are hidden normally and **fade in**
  for moods that use them (thinking and confused, to start with). Each expression
  has a **Show eyebrows** slider (0 = hidden), plus raise, arch and tilt.
- **Mouth:** each expression can make it smile, frown, open or change width. The mouth also opens and
  closes by itself in time with Bolt's voice.
- **Colours and shape:** eye, ring, pupil, shine, eyebrow, mouth, screen and
  eyelid colours, and the face's layout: eye size, how rounded the corners are,
  spacing, brow thickness, mouth position. These apply to every expression.
- **Pretend to talk:** makes the eyes bob like they do when Bolt speaks.
- **Bob** works in every expression: along with Bolt's voice while it talks,
  and a slow "breathing" bob the rest of the time.
- **Each eye can blink at its own speed.** If both are the same, they blink together.
- **Calm mode:** if your phone is set to reduce motion ("Remove animations" on
  Android), the chat page moves Bolt's eyes half as much. The studio always
  shows full movement, so you can design it properly.

### Saving

**Save to Bolt** sends your design to the brain. It's **checked first** (see the
LESSON in `robot_friend/expressions.py`), so a broken value can't break the eyes:
you'll get a message saying what's wrong instead. It's saved in Bolt's data
folder, next to reminders and memories, so it survives rebuilds. The chat page
uses it straight away, and the Pi will fetch it from the brain.

- **Undo save** goes back to the design before your last save.
- **Original** goes back to the design that came with the code. (Undo save
  brings yours back.)
- Unsaved changes are kept in your browser, so closing the page doesn't lose them.

Saved designs live on the mini PC, not GitHub. To keep one in the project too,
press **Copy design** and send it to Claude.

### On the chat page

The little eyes next to Bolt's name now react: they **listen** while you hold 🎤,
**think** while Bolt works out a reply, **bob along** while it talks, look
**happy** when it answers, and **confused** when something goes wrong.

### Ideas to try

- Change `iris` in `colors` to Bolt's favourite colour.
- Make `sleeping` look up instead of down, or give `thinking` a wonky lid.
- Add a brand new expression, like `"surprised"`, with `open: 1` and a tiny `pupil`.

## The lock: passwords and keys

Bolt controls your home, remembers things about you and can change its own
eyes, so it's locked. Read the LESSON at the top of `robot_friend/security.py`:
it explains password **hashing**, **cookies** and **API keys**.

| Who | How they get in |
|---|---|
| You, in a browser | Log in once with your password. That browser stays logged in for a year. |
| The Pi | Sends its secret **key** with every request. |
| Anyone else on your Wi-Fi | They can't. They only see the login page. |

**Locked by default:** until a password is set, Bolt does nothing except show
how to set one.

### Setting the password (once)

```bash
docker exec -it bolt python -m robot_friend.security set-password
```

Type it twice (nothing shows while you type, which is normal). Use at least 8
characters; a few random words is good. The password itself is never saved,
only a **hash** of it.

Run the same command any time to **change** it. That logs every browser out.

### Logging out

Tap 🔒 on the chat page, or **Log out** in the Studio.

### The Pi's key

```bash
docker exec bolt python -m robot_friend.security show-key
```

Put the result in `BOLT_KEY=` in the Pi's `bolt.env`. If it ever leaks, make a
new one (the old one stops working straight away):

```bash
docker exec bolt python -m robot_friend.security new-key
```

### Things the lock does for you

- 5 wrong passwords and that device has to wait 5 minutes, so guessing is slow.
- Other websites can't use your logged-in browser to control Bolt.
- `/health` stays open, so Uptime Kuma can still check Bolt is running.

## Bolt's personality

You can't *train* Claude: Anthropic trained it, and that's fixed. What you can
change is its **instructions** (the "system prompt") that it reads at the start
of every conversation. Read the LESSON at the top of `robot_friend/personality.py`.

The prompt has two parts:

| Part | What's in it | Can you change it? |
|---|---|---|
| **Character** | Bolt's name, who it is, how it talks | ✅ Yes, in the Studio |
| **Rules** | How to use reminders, the smart home, memory and the expert, and that it's spoken out loud | 🔒 No. Change these and features break |

### The Studio: Personality tab

Open **`http://192.168.4.58:8770/studio#personality`**.

1. **Start from** a ready-made personality (cheerful sidekick, dry-witted butler,
   curious science buddy, calm companion, pirate robot), or the original.
2. Change the **name**, **who Bolt is** and **how Bolt talks** however you like.
3. **Try it out** in the test chat. It uses your unsaved text, so you can hear the
   new Bolt first. (Test chats can't set reminders or touch the lights.)
4. **Save to Bolt.** Bolt starts a fresh conversation with its new personality.
   **Undo save** and **Original** work like they do for the eyes.

Open **Protected rules** to see exactly what's always added. If your personality
asks for something the rules forbid (like long lists, which don't work out loud),
the rules win.

### Tips for writing a personality

- **Describe, don't list rules.** "Gentle and patient, never pushy" works better
  than "Rule 1: be nice."
- **Say how it should sound,** not just what it should do: "dry humour", "short
  sentences", "calls you captain".
- **Keep it short.** A few sentences is plenty; Bolt reads it every conversation.
- **Test with tricky questions:** "I'm having a bad day", "tell me a joke",
  "turn on the lights" (in a real chat).

## HTTPS: encrypting Bolt's conversations

Read the LESSON at the top of the `Caddyfile`. In short:

- **Caddy** is a small web server that now sits **in front of** Bolt. It does the
  encryption and passes requests on to Bolt inside Docker. Bolt itself can no
  longer be reached directly.
- Caddy runs its own **certificate authority** (a private "stamp of approval")
  because no public company will vouch for a home address like 192.168.4.58.
- Each device that should trust Bolt gets a copy of the **public** stamp,
  `bolt-ca.crt`, once. It's safe to share: it can *check* Bolt's certificate but
  can't make one.

Bolt's address is now **`https://192.168.4.58:8770`** (note the **s**).

### Switching over (on the mini PC)

```bash
cd ~/robotFriend && git pull && docker compose up -d --build --remove-orphans
```

Check the stamp's **fingerprint** (a unique code for it). You'll compare
against this on each device, so you know nobody swapped the file on the way:

```bash
docker exec bolt python -m robot_friend.security ca-fingerprint
```

### Your phone (Android)

1. Open `https://192.168.4.58:8770/bolt-ca.crt` in Chrome. It will warn that the
   connection isn't private: that's expected **this once**, because your phone
   doesn't trust the stamp yet. Tap **Advanced → Proceed**, and save the file.
2. **Settings → Security & privacy → More security settings → Encryption &
   credentials → Install a certificate → CA certificate**, then pick `bolt-ca.crt`.
   Android will warn you about installing a certificate authority. That's the
   right warning for a stranger's certificate, and fine for your own Bolt.
3. Restart Chrome and open `https://192.168.4.58:8770`. No warning, and the 🎤
   works without the Chrome flag (you can turn that flag off again).

Android may show "Network may be monitored" afterwards. That just means a
certificate authority you installed yourself is present.

### The Pi

```bash
cd ~/robotFriend && git pull
```

```bash
curl -sk https://192.168.4.58:8770/bolt-ca.crt -o ~/robotFriend/pi/bolt-ca.crt
```

```bash
openssl x509 -in ~/robotFriend/pi/bolt-ca.crt -noout -fingerprint -sha256
```

The fingerprint **must match** the one the mini PC printed. Then in
`~/robotFriend/pi/bolt.env` set:

```
BRAIN_URL=https://192.168.4.58:8770
BOLT_CA=/home/luke/robotFriend/pi/bolt-ca.crt
```

Test it (it should print `{"robot": ..., "status": "ok"}`):

```bash
curl --cacert ~/robotFriend/pi/bolt-ca.crt https://192.168.4.58:8770/health
```

### Things that change

- **Old `http://` bookmarks stop working.** Use `https://`.
- **Uptime Kuma:** change the monitor to `https://192.168.4.58:8770/health` and
  tick **Ignore TLS/SSL errors** (or give it the stamp).
- **Login cookies are now HTTPS-only,** so they can't leak over plain HTTP.

## The printed body

Riley's body is **3D printed** now: bending and soldering brass tube turned out too hard to do
well by hand. A closed CRT-monitor head sits on an open desktop-case base, and the neck turns
and nods. `docs/print/PRINTING.md` is the whole story: what to measure before ordering, which
file is which part, what to tell the printer, and the screws to buy. `docs/print/render-hero.png`
shows how she'll look.

**What changed from the brass design:**

* **Every mount is printed in.** The screen screws to 4 bosses behind the face, the camera
  looks out through a small hole in the face, the Pi and servo board stand on standoffs, the speaker has its
  own bracket. No nuts to solder, nothing to bend.
* **Tilt is direct.** The tilt servo sits in the yoke's right arm and its horn screws straight
  to the head; the left side turns on an M3 bolt. No pushrod, no eye, no 1.5 mm rod.
* **The pan servo tucks into a pocket** under the deck, so its shaft reaches above the deck
  and the horn turns there, on a printed hub that goes down through the bearing's hole. (The
  brass design had a 7 mm gap here that nobody had spotted.)
* **The camera hides behind the face,** under the screen like a laptop's webcam, looking out
  through a cone-shaped hole (wide at the front, so the edges of its view aren't cut off). The
  mic and the power light sit either side of it in one row.
* **The head is as small as the screen allows** (98 × 94 mm), so the screen fills the face. The
  2 screws that join its halves sit low in the chin, out of the screen board's way. The fit
  check makes sure every corner of the screen's board clears the head's rounded inside corners.
* **Her face is drawn bigger** to match: eyes about 20 % larger and a little lower (so the
  surprised eyebrows stay on the screen), a wider mouth. Those are the defaults in
  `web/expressions.json`; a design you've saved in the Studio keeps its own sizes.
* **The head hangs from one of 3 holes,** so you pick the one it balances on.
* **The Pi faces the standard way** (USB and network to the RIGHT, pins at the BACK). The
  brass plan asked for USB on the left with the pins at the back, which a Pi can't do
  unless it's upside down.

**LESSON: a parametric model.** `docs/print/make_parts.py` builds every part from named sizes
by adding and cutting simple solids ("constructive solid geometry"), then checks they fit:
the pan servo against the Pi, the hub through the bearing, the head nodding past the yoke.
`tests/test_print_parts.py` runs that check, and also makes sure each part is one solid piece
that fits a 180 mm printer. That test caught two real mistakes while it was being written: a
servo block left floating in mid-air, and a sealed bubble inside the disc.

### The neck's servos

`pi/bolt_body/servos.py` drives the two servos through the PCA9685 board (read its LESSONs: how a
pulse's length is the servo's position, and why moves ease in and out). Stop Riley first
(`sudo systemctl stop bolt-body`), then:

```bash
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.servos centre
```

holds both servos in the middle while you fit the horns (the assembly booklet says when), and

```bash
.venv/bin/python -m bolt_body.servos sweep pan
```

moves one slowly to each end and back. Every command stays inside what the printed neck allows
(90° each way to turn, 20° each way to nod): `docs/print/audit.py` checked exactly those. If a
servo turns the wrong way, set `SERVO_PAN_REVERSE=1` or `SERVO_TILT_REVERSE=1` in `bolt.env`; if
a horn sat one tooth off, nudge the middle with `SERVO_PAN_TRIM` / `SERVO_TILT_TRIM` (degrees).

## The brass frame template (old: kept for reference)

The brass design below was replaced by the printed body above. Its files are still in
`docs/frame/`.


Bolt is a **hollow brass retro PC**: a CRT-monitor head on a turning, nodding neck, sitting
on a desktop-case base. No panels, so every part and wire is on show
(`docs/frame/concept.png` shows how it should look).

`docs/frame/frame-template.pdf` is a **full-size bending template** on two A4
sheets: sheet 1 is the CRT head, sheet 2 is the base, the tilt yoke and the cut list. The neck
itself (top plate, bearing, servos) has its own flat-pack booklet, `docs/frame/neck-instructions.pdf`.
Lay the tube on a shape and bend it to follow the grey band; the red ticks show
where each bend starts and ends. Sheet 1 also says what order to solder it in.

**Building order that works:** the screen ring (test-fit the screen), then the
bezel rings with the screen ring inside, then the back ring and the slanted
struts, then the base box. Leave the neck until last: the head's **crossbar** is soldered
under its two bottom tubes at the balance point, so find it first by resting the finished head
on a pencil laid across them.

**No touch bar.** The screen's touch layer is the resistive kind, so it needs a firm press
(or a fingernail) to wake her; "Hey Riley" works too. A brass touch bar was planned once and
dropped as not worth the extra sensor and wiring.

**Buying and cutting the tube.** The whole frame is **4 mm tube** (5 mm only comes in
200 mm lengths, too short for anything ring-shaped), bought in **400 mm lengths** (405 mm
ones work the same). The frame uses **8**; buy **10**, so two are spares in case a ring goes
wrong. Cut each length like this, longest piece first. Add ~10 mm to each **bent** piece for
trimming after bending, ~2 mm to each straight one; the plan already allows for that, plus
1 mm per saw cut, so there's very little left over: measure twice.

| Length | Cut from it |
|---|---|
| 1, 2 | a bezel ring (367) + a bezel strut (14) |
| 3, 4 | a base ring's long U (357) + a bezel strut (14) + a yoke eye (6) |
| 5 | the screen ring (277) + the head crossbar (104) |
| 6 | the back ring (222) + the tilt yoke (151) |
| 7 | both base back pieces (70), both top taper struts (64), a bottom taper strut (56), the 2 bottom spokes (14) + a side spoke (4) |
| 8 | the other bottom taper strut, the 4 base posts (46) + the other side spoke; the rest (about 140 mm) is your offcut for mistakes |
| 9, 10 | spares |

The **3 mm tube** (0.3 m) covers the webcam cradle, the camera's 2 bars, the 4 joint sleeves,
the 2 hinge pins and the pushrod eye. Run `python docs/frame/make_template.py plan` to see the
plan worked out again after changing a size.

**The two joints on each base ring.** A base ring is 428 mm, longer than any tube, so it's a
long U (front, sides and corners) plus a straight 70 mm back piece, joined on the back
straight where nobody sees. Join with an **inner sleeve**: a 20 mm piece of 3 mm tube
pushed halfway into each end, soldered, then filed smooth. Check a 3 mm tube slides snugly
inside your 4 mm one before you buy (it does when the 4 mm tube's wall is 0.45 mm thick).

**A realistic picture of the finished robot** (`docs/frame/render.png`, plus `render-close.png`
and `render-front.png`) is made from the same measurements and base layout as the template, by a
real 3D engine (three.js) with proper materials: polished brass, glossy circuit boards, clear
acrylic, soft shadows. Her screen shows her actual current face. After changing a size:

```bash
python3 docs/frame/make_render.py && node docs/frame/render_realistic.js
```

(Add `close` or `front` at the end for the other views.)

**What goes in the base (sheet 2, dashed boxes).** The pan servo hangs down into the
middle of the base, so only flat things can go under it. The layout that fits: the Pi at the
back-left with its USB and network sockets on the LEFT and GPIO pins along the BACK (only its
flat middle passes under the servo, with about 3 mm to spare), the servo board down the right,
the amp front-right, and the speaker along the front, facing out. The boards sit on nylon
standoffs on a **2 mm clear plate** (acrylic) laid on the bottom ring: cut it to the ring's
inside shape. `fits()` in `docs/frame/make_template.py` checks that nothing collides or pokes
into the rounded corners, and the template prints a red warning if a change breaks that.

**How the screen, camera and speaker are held (no bare brass touches a board).**

* **Screen:** its edges carry bare solder joints (the 14 pins on the right, the SD-card pads on
  the left), so it's held only at its four bare corner holes. Solder a brass M3 nut inside each
  corner of the screen ring, turned so a FLAT side touches the tube, then the board sits in front
  of the ring with 4 M3 nylon screws (and nylon washers) through its corners into the nuts. Its
  glass ends up a little proud of the bezel, like a CRT's bulging glass. To line the nuts up, push
  a stainless steel M3 screw through each hole of the printed sheet into its nut while you solder
  (solder doesn't stick to stainless steel; nylon would melt). Fit the screen last.
* **Camera:** two bars of 2 mm rod across the back of the webcam cradle at its hole rows, four
  M2 nylon standoffs (5 mm) epoxied to them, and the camera screwed onto the standoffs (its
  holes are M2: the M2.5 nylon kit is too big). The ribbon runs down into the head.
* **Speaker:** screwed through rubber washers to a short piece of plastic angle (about 15 × 15
  mm, 70 mm long) whose foot is screwed to the base's clear plate: it never touches the brass,
  and the rubber stops it buzzing into the frame.

**The mic goes in the head's chin** (sheet 1), behind the front ring on a bit of foam, facing
out: as far from the speaker as Riley allows, so she hears you more than herself.

**Because it's hollow, the wiring is part of the look.** Plan it before you
solder: one black braided sleeve from the head down the neck, short wires inside
the case, nylon standoffs under every board (brass conducts electricity!).

1. **Print at 100% / "Actual size"**, never "Fit to page", and check the 70 mm
   line with a ruler before you trust anything else on the sheet.
2. **Measure your real parts first,** especially the screen board. The sizes are
   published ones, not measured.
3. To change a size, edit the numbers at the top of `docs/frame/make_template.py`, then:

```bash
python3 docs/frame/make_template.py && node docs/frame/print_pdf.js
python3 docs/frame/make_concept.py && node docs/frame/render_concept.js
```

## Power: one supply for the whole robot

Riley runs from **one 5 V plug-top supply** (a Mean Well GE40I05-P1J: 5 V, 4 A, with a UK
plug clip). The rule that makes that safe:

> **Every part takes its power from the rail, never through another part.**
> Servos must never be powered from the Pi's 5 V pin.

**Why?** When a servo starts moving it gulps current for a split second. If that
gulp comes through the Pi, the voltage on the Pi dips, and the Pi reboots or
damages its SD card. Fed from the rail, the gulp comes straight from the supply.

### How much power? (the "power budget")

| Part | Typical | Worst moment |
|---|---|---|
| Pi 4 + camera + screen + fan | 1.2 A | 2.5 A |
| Speaker amp (MAX98357A, loud) | 0.3 A | 1.0 A |
| Two MG90S micro servos | 0.3 A | 1.4 A |
| **Total** | **about 2 A** | **about 5 A** |

The worst moment adds up to about 5 A, but only if everything peaks at once, so the
**servo code keeps it under 4 A** (big moves one servo at a time, gently started; see
below). That lets a small **4 A** plug-top supply do the job instead of a 6 A brick on a
lead. The official Pi charger (3 A) is fine for testing, not for the finished robot.

### The wiring

```
5V 4A supply ──► fuse (4A) ──► power rail (Wago / terminal block)
                                 ├──► USB-C pigtail ──► Pi 4
                                 ├──► servo board V+   (+ 1000 µF capacitor across V+ and GND)
                                 └──► amp VIN
                all the minus (GND) wires join at the rail too
```

1. **Fuse straight after the supply.** In a hollow brass frame, a bare wire
   touching the brass is a short circuit. The fuse blows instead of the wiring melting.
2. **Feed the Pi through its USB-C socket** with a USB-C-to-screw-terminal lead,
   not the GPIO 5 V pin. The USB-C socket keeps the Pi's own protection in use.
3. **The 1000 µF capacitor** sits on the servo board's power terminal. It's a tiny
   tank of electricity that covers each servo's gulp. Electrolytic capacitors have
   a minus stripe: that leg goes to GND. **Backwards, they can pop.**
4. **Join all the grounds.** The Pi talks to the servo board with signals measured
   against GND, so they must share it.
5. **Thick (20 AWG), short wires** from the supply to the rail. Thin, long wires
   waste voltage; the Pi then shows a lightning-bolt warning.

### Dimming without flicker (hardware PWM)

Dimming the backlight from software on pin 16 flickers, because when the Pi is busy each on/off flick
comes a little late (tried at 200, 1000 and 5000 flicks a second: all flicker). Pin 32 (GPIO 12) has a
PWM chip behind it that does the flicking itself. To use it: move the screen's LED wire from pin 16 to
pin 32, then in `/boot/firmware/config.txt` change `dtparam=audio=on` to `dtparam=audio=off` (the Pi's
headphone socket shares that chip; Riley's sound goes through her own card) and add
`dtoverlay=pwm,pin=12,func=4`. In `bolt.env`: `SCREEN_BACKLIGHT_PWM=hardware`. Restart.

**All three go together** (wire on 32, config.txt lines, `bolt.env` line). Any one on its own
gives a dark screen. If you rebuild the Pi or move the wire back to 16, comment out
`SCREEN_BACKLIGHT_PWM` too.

### A full health check

`bash ~/robotFriend/pi/healthcheck.sh` checks every part of the Pi and prints PASS or FAIL for each
(about 20 minutes; add `quick` for about 3): power and temperature, the memory (memtester), the chip and
memory under full load with every answer checked (stress-ng), ten 300 MB copies to the SD card read back
byte for byte, the USB stick, every system file (debsums), her code (git fsck), the kernel's storage
log, and her parts (sound card, servo board, screen bus, camera, dimming chip, the mini PC). Riley is
stopped while it runs and started again after. Run it on any new Pi before trusting it.

A **WARN** isn't a fault: "got too hot" means the Pi reached its 80 °C soft limit and slowed itself
down (the power was fine). On a bare Pi with no heatsink that's normal under full load; inside her
head, fit a heatsink or fan. Only *low voltage* counts as a power FAIL.

**Why it exists:** in December 2026 her first Pi 4 had a faulty memory data line. One bit flipped now
and then, but only when it worked hard: downloads arrived damaged, git files went corrupt, a system
copy onto a USB stick wouldn't start. Every quiet test passed. Copying a 300 MB file and comparing it
byte for byte (`cmp -l`) caught it, and memtester confirmed it: the same single bit wrong every time.
The rail's lower voltage made it happen far more often, which is why it first looked like a power fault.

### Nightly backups to the USB stick

A USB stick (formatted ext4, labelled `RILEYBACKUP`, mounted at `/mnt/riley-backup`) holds a backup
of the files that only exist on the Pi: `bolt.env`, `~/.config/riley` (taught faces, the echo setting)
and the brain's certificate. `pi/backup.sh` makes one small file a night, readable by you only, and
keeps the last 14; `pi/enable_backup.sh` turns on the timer (3:17 every night, or at the next start-up
if she was off). To restore one: `tar xzf /mnt/riley-backup/riley-pi-DATE.tgz -C ~`.

### She's on the screen but not on the network

If SSH and `bolt.local` stop answering but her face still shows, the Pi is running and only its
Wi-Fi is down. Plug an Ethernet cable into the router, SSH to the address the router shows, and run
`nmcli device status`. If `wlan0` says `disconnected` and the NetworkManager log shows no attempt
to join, its saved Wi-Fi settings no longer match the router (a router update can do this). Join
again on the Pi itself (the password is typed at the hidden prompt, never pasted anywhere):

```bash
sudo nmcli --ask device wifi connect "YourWifiName"
```

then `nmcli connection show`, and delete any old Wi-Fi entry (often `preconfigured`).

### Is it working? Ask the Pi

```bash
vcgencmd get_throttled
```

`throttled=0x0` means the power has been fine since the Pi started. Anything else
means the voltage dipped at some point: check the wiring, the capacitor and the supply.
(Once the MQTT sensors are set up, Home Assistant shows this too, as **Power problem**.)

### Finding a bad connection: measure along the way

When the Pi's red light flashes or `get_throttled` isn't `0x0`, the supply is rarely the problem:
a connection somewhere is losing volts. With everything running, keep the meter's black probe on
the GND lever connector and touch the red probe on each point in turn: the barrel adapter's +
screw, the + lever connector, each board's VIN, then the Pi's pin 2. **The reading drops at the bad
joint.** Riley's first run on the rail had two:

* the amp read 4.4 to 4.7 V against the rail's 5.2 (and made no sound): its jumper-wire ends weren't
  gripped by the lever connectors. Bare, stripped, twisted wire fixed it.
* the Pi's pin 2 read 4.7 V against the rail's 5.1: the USB-C lead's screw terminals were loose.
  Reseated, it read 5.1.

Lever connectors grip bare stranded wire, not jumper ends; screw terminals need bare copper, no
insulation under the screw. And never move the amp back to the Pi's pin 2: its loud words pulled
the Pi's power down every time she spoke.

### The Pi gets its own branch

Sharing the rail's lever connectors with the servos let every servo surge drag the Pi's voltage
down (the head following you set it off). The fix that worked, keeping one plug: the Pi's USB-C
lead has its **own short pair of thick wires** back to the supply, so only the supply itself is
shared. Take the Pi's + from the **output side of the fuse** (not straight from the barrel adapter),
so a short in the Pi's lead still blows the fuse. The servo board and the amp stay on the lever
connectors.

### An alert when the power dips

`pi/bolt_body/power.py` checks the power once a second (read its LESSON on catching short dips).
When it dips, Riley writes `⚡ POWER DIP at …` in her log, shows ⚡ on her screen for a few seconds,
holds her head still for a minute (the servos are the biggest sudden load), and tells Home
Assistant straight away. Its **Power dips** sensor (on the Riley device) counts them since she
started, so this automation sends your phone a notification (Settings → Automations → Create →
three dots → Edit in YAML; change `notify.mobile_app_your_phone` to your phone's):

```yaml
alias: Riley power dip
triggers:
  - trigger: state
    entity_id: sensor.riley_power_dips
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.state | int(0) > trigger.from_state.state | int(0) }}"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "⚡ Riley's power dipped"
      message: "Dip number {{ trigger.to_state.state }} since she started. Check her wiring."
```

### The code helps too (coming with the servo code)

- **Big moves use one servo at a time**, easing in and out, so the current never spikes
  much. Small gestures (a nod, a head tilt) may use both: the power budget above
  already allows for both servos at once.
- **A servo's signal switches off once it's in place**, so it stops buzzing and
  drawing current while Bolt sits still.
- **Bolt checks for power warnings** and writes them in its log.

## The Studio's Live tab

The Studio opens on **Live**: a strip of how she is right now (online, awake or dozing, mood, Wi-Fi,
CPU temperature, power and dips, where her head points), her camera's view with boxes (only while
you press Start watching, and her screen shows 📷 meanwhile), a tile for each face to show it for
5 seconds, **Say it** (she speaks your words) and **Ask her** (her brain answers, and she says it out
loud with the right face and gesture), and sliders to point her head (back to her moods after 20 s),
with Centre and Follow my face. **She hears** is a sound meter of the last 8 seconds: gold where it was
loud enough to be talking, grey for other sound, red for her own voice, and a dashed line at how loud
talking must be (`pi/bolt_body/meter.py`). Only loudness numbers leave the Pi, and only while the Live
tab is open: then the Pi sends them every half second instead of every 3.

**Rest:** Wake up / Go to sleep send her straight to her sleepy face or out of it (asleep, she still
hears her name). **Focus:** pick 15 to 60 minutes; she watches for your phone with the object finder
every 1.5 s and tells you to put it down once she's seen it in 2 of the last 3 looks (about 3 seconds),
at most every 45 s, then sums up when the time's up (read `pi/bolt_body/focus.py`). Pictures stay on
the Pi; she only notes "phone or no phone".

**LESSON: the brain sits in the middle** (read `robot_friend/live.py`). Your browser only talks to the
brain, and the brain never calls the Pi. Every 3 s the Pi hands in a status note; twice a second it
collects any commands the page left. Every command is checked by the brain before it's queued (only
known kinds, faces by name, at most 300 characters to say, angles inside the neck's limits), and the Pi
won't talk over a conversation that's already going.

## Body language: moving with her moods (the servo plan)

Riley's two servos aren't only for looking around: moving when she *feels* something is
what makes a robot seem alive (it's why Huy Vector's WALL-E is so charming). So every
mood the face already shows gets a matching head movement.

**The two servos:** **pan** turns her head left and right (on the turntable in the base);
**tilt** nods it up and down (the head's crossbar turns on two pins in the tilt yoke).

| When | Head movement | Why it reads well |
|---|---|---|
| "Hey Riley" | turns towards you (the middle, until she can tell where you are), lifts slightly | "I'm listening to *you*" |
| Listening | tiny slow nods every few seconds | how people show they're following |
| Thinking | tilts to one side and up a little, with the 🤔 hand | the classic "hmm" pose |
| Speaking | small bobs on the louder words (from the same loudness the mouth uses) | speech without a body looks stiff |
| Happy | a quick double bob | a little bounce of joy |
| Confused / didn't catch that | head tilt to the side, held, then back | a dog's puzzled look |
| "No" / can't do that | a small, slow shake | |
| Reminder going off | a lift and a look around, then towards you | "excuse me!" |
| Idle | a slow glance left or right now and then, like the eyes | so she never looks frozen |
| Dozing off | the head sinks slowly forward, over about 3 seconds | |
| Waking up | lifts back up, a little faster | |
| Turning off (screen held) | sinks forward and stays down | goodnight |

**How it's built** (`pi/bolt_body/head.py`, read its LESSONs):

* **The head watches the face.** 25 times a second it reads the face's mood, whether she's
  dozing, where her eyes are glancing and how loud her voice is, and works out a pose. So every
  mood gets a movement without touching the code that sets moods.
* **The neck turns and nods; it can't lean sideways.** So "confused" and "thinking" use a turn
  plus a nod (down and aside; up and away) instead of the sideways tilt in the table above.
* **The eyes lead, the head follows:** 40 % of an eye glance, a third of a second later.
* **Gentle on the servos:** every move eased and speed-limited (sinking off to sleep takes
  about 3 s), nothing sent while she's still, and the pan servo goes limp after 3 s still (the
  bearing holds the head). Tilt keeps holding, or her head would droop.
* **Safe limits:** everything goes through `servos.Neck`, which never passes the printed neck's
  limits (90° turn, 20° nod), whatever the pose says.
* **The Studio's Movement tab** switches each kind of movement on or off (idle glancing, the sleepy droop,
  listening nods, the thinking look, talking bobs, mood poses, shake and nod, the announcement look-around,
  turning to face you), plus the whole head and a size slider. It's the same settings store as the Body tab
  (each group in `body_settings.py` says which tab it's on), and they take over from `bolt.env` once saved.
* **Settings in `bolt.env`:** `HEAD_MOVES=off` keeps her still; `HEAD_MOVE_SIZE` (0 to 1.5)
  makes every move smaller or bigger. The poses themselves are `POSES` in `head.py`.
* **Stopping her** turns her head back to the middle, slowly, before letting the servos go.

* **Shaking "no" and nodding "yes"** are stage directions, like the moods: Claude writes `[shake]` or
  `[nod]` at the start of a sentence (`[shake] I can't open the front door.`), the brain sends it to
  the Pi as a "gesture" event, and the head shakes or nods on top of her pose. They don't change her
  face, so a reply has its mood cue as well.

* **The look-around:** when she announces something (a reminder, a timer, a Home Assistant
  message), her head lifts, looks one way, then the other, then comes back to the middle, while
  the chime plays: "excuse me!". It's a list of keyframes (`KEYFRAMES` in `head.py`), so it's easy
  to reshape.

* **Turning to face you** (`follow_speaker` in `main.py`): all through a conversation (listening,
  thinking and answering) (never while idle: no following people round the room), the camera looks twice a
  second, finds the biggest face, and she turns towards it. The camera turns WITH her head, so the
  maths is "where the head is now, plus how far off-centre the face is" (the camera sees 66° across).
  Changes under 3° are ignored and bigger ones go half way at a time, so she settles on you instead
  of hunting from side to side. Lose you for 8 s and she comes back to the middle. Only face
  POSITIONS are found (not who), and no picture leaves the Pi. `HEAD_FOLLOW=off` turns it off;
  `HEAD_FOLLOW_REVERSE=1` if she turns away from you. **But check the camera first:** if
  it's mounted upside down in her head, the picture is flipped too, and that's what makes her
  turn the wrong way. Fix that with `CAMERA_ROTATION=180` and keep `HEAD_FOLLOW_REVERSE=0`
  (using both cancels out, and she turns away again). On Riley the camera IS upside down.
* **Looking round for you** (`search()` in `head.py`): if you've spoken and the camera can't see
  a face (two pictures in a row), she slowly sweeps her head 60° one way, then the other, then back (a sine wave, so she's
  slowest at the ends where the camera gets its best look). The moment a face turns up, the sweep
  stops and the following above takes over. Two sweeps with nobody
  found and she gives up, comes back to the middle, and won't try again for 30 s. `HEAD_SEARCH=off`
  turns it off. She never sweeps while she's *listening*: the servos whirr
  and the mic would record that instead of you. `HEAD_SEARCH_RANGE`, `HEAD_SEARCH_SPEED` and `HEAD_SEARCH_PASSES` tune it.

**Later, with the camera (and maybe the second mic):** turning towards whoever is
speaking. The camera can find a face; two microphones a few centimetres apart can tell
left from right by which one hears you first. Until then she turns to the middle.

## Phase 2: Bolt's body (the Raspberry Pi)

The code for the Pi is ready and waiting in the `pi/` folder, before the parts
have even arrived. Read the LESSONs at the top of each file in `pi/bolt_body/`:

| File | What it does |
|---|---|
| `main.py` | The **state machine**: sleeping → listening → thinking → speaking |
| `wake.py` | Listens for the wake word, on the Pi itself |
| `audio.py` | Microphone, speaker, beeps, and knowing when you've stopped talking |
| `brain_link.py` | Talks to the brain on the mini PC (same routes as the phone page) |

```
 Pi (on your desk)                                  mini PC
 ─────────────────                                  ───────
 mic ─► wake word? ──yes──► record until quiet ──► /voice ──► Whisper → Claude → Piper
 speaker ◄──────────────────────────────────────── reply audio ◄──┘
 speaker ◄── reminder ◄── /notifications (checked every 10 s)
```

**Privacy:** nothing leaves the Pi until it hears the wake word. Only what you
say *after* the wake word is sent, and only to your mini PC.

**Which machine?** From here on, every command box starts with a comment saying where
to type it: `# PI` (Riley's Raspberry Pi), `# MINI PC` (the brain, luke-MINI-S) or
`# LUKE'S PC` (your Ubuntu computer). A `#` line is ignored if you paste it, so copy the
whole box. If the prompt in your terminal doesn't match the label, stop: the same
command can do very different things on a different machine (a disk called `sda` on one
is the main drive on another).

### Setting up the Pi (when it arrives)

1. **Flash the SD card** with **Raspberry Pi Imager** (free, from raspberrypi.com) on
   your computer. Choose *Raspberry Pi 4* → *Raspberry Pi OS Lite (64-bit)*. Before
   writing, open the settings (⚙ or "Edit settings") and set:
   - hostname: `bolt`
   - a username and password
   - your Wi-Fi name and password
   - **Services → Enable SSH**

   This is the "headless" setup: no screen or keyboard needed.
2. Put the card in the Pi, power it on, wait two minutes, then from the mini PC:
```bash
# MINI PC
ssh your-username@bolt.local
```
3. On the Pi:
```bash
# PI
sudo apt install -y git && git clone https://github.com/thatlukeguy1/robotFriend.git
```
```bash
# PI
bash robotFriend/pi/install.sh
```
4. Edit `robotFriend/pi/bolt.env`: check `BRAIN_URL`, and put the brain's key in
   `BOLT_KEY` (see "The Pi's key" above). Then restart and watch Bolt's body run:
```bash
# PI
sudo systemctl restart bolt-body
```
```bash
# PI
journalctl -u bolt-body -f
```

**Be patient: Riley takes about 2 minutes to start** (after a reboot or a restart).  A
blank screen and a quiet log for the first minute or two is normal. Only start
troubleshooting if nothing has happened after 3 minutes.

**Rebuilding on a fresh SD card?** `install.sh` doesn't do everything. Three things live
outside the `robotFriend` folder and have to be done again by hand, or she won't work:
- the sound lines in `/boot/firmware/config.txt` (see "Telling the Pi about BOTH" below),
- **`/etc/asound.conf`** (see "Making it everyone's default" below). Without it `bolt-body`
  crash-loops with **"Invalid sample rate"**,
- `pi/bolt.env`, `hey_riley.onnx` and your taught faces (copy them back from a backup).

Wiring the microphone is a separate step, for when it arrives. The speaker
amplifier comes first, below, with your first soldering.

### First soldering: the speaker amplifier (MAX98357A)

The amp arrives with a loose strip of pins (a "header") that you solder on. It's
the perfect first job: small, cheap if it goes wrong, and you'll hear if it worked.

**Before you start**
- Iron at **330 °C** for leaded solder, **360 °C** for lead-free. Hotter isn't
  better: it burns the flux and lifts the board's copper pads.
- Wet the tip cleaner, tin the tip (melt a little solder onto it), ventilate,
  safety glasses on.

**Soldering the header**
1. Push the header's **long** pins into a breadboard (or hold them in the helping
   hands), then sit the amp on top, pins poking up through its holes.
2. Touch the iron to **both the pin and the copper pad** for 1 to 2 seconds.
3. Feed solder into the joint (the pin and pad, **not** the iron). Stop when it
   flows round the pin. Lift the solder, then the iron.
4. A good joint is a shiny little **volcano** hugging the pin. A ball sitting on
   top means the pad wasn't hot enough: reheat it with a dab of flux.
5. Do the two end pins first, check the board sits flat, then the rest.
6. **Check for bridges** (solder joining two pins): the multimeter's beep mode
   between neighbouring pins should stay silent.

**Wiring it to the Pi** (Pi switched OFF; jumper wires are fine for testing)

| Amp pin | Pi pin | What it carries |
|---|---|---|
| VIN | the power rail's + (pin 2 only for a first test) | power. On the Pi's pin 2 its loud words pulled the Pi's power down: move it to the rail as soon as the rail exists |
| GND | pin 6 (GND) | ground |
| BCLK | pin 12 (GPIO 18) | the "beat": one tick per bit of sound |
| LRC | pin 35 (GPIO 19) | says "left" or "right" sample |
| DIN | pin 40 (GPIO 21) | the sound itself, as numbers |
| GAIN, SD | **leave empty** | default volume, and both channels mixed together. Don't wire GAIN to anything: on the rebuild, a wire on GAIN made the speaker go completely silent, and taking it off fixed it |

Speaker **+** and **−** go to the amp's two speaker terminals (red wire to +).

**LESSON: I2S.** The Pi sends sound as numbers down three wires: a clock (BCLK),
a left/right flag (LRC) and the data (DIN). The amp turns the numbers back into a
voltage and drives the speaker. No analogue wiring, so no hiss.

**Telling the Pi about the amp**
```bash
# PI
sudo nano /boot/firmware/config.txt
```
At the bottom, add this line, save (Ctrl+O, Enter, Ctrl+X) and reboot:
```
dtoverlay=max98357a
```
```bash
# PI
sudo reboot
```
Then check it's there and play a test voice:
```bash
# PI
aplay -l
```
```bash
# PI
speaker-test -D plughw:CARD=MAX98357A -c 2 -t wav -l 1
```
You should hear "front left… front right". If `aplay -l` shows a different card
name, use that name instead, and put it in `SPEAKER_DEVICE` in `pi/bolt.env`.

**If it's silent:** check BCLK/LRC/DIN aren't swapped (the most common mistake),
check every joint with the meter, and check the speaker wires are tight.

### Second job: the microphone (INMP441)

Do this **after** the speaker works, so if something breaks you know which part did it.

**Soldering:** the same as the amp: header pins, volcano joints, check for bridges.
One extra rule: the microphone listens through a **tiny hole** in the board. Keep
solder, flux and fingers away from it, and never blow on it to cool a joint.

**Wiring** (Pi OFF). The mic and the amp **share** the clock wires: both listen
to the same "beat", one talks and one listens.

| Mic pin | Pi pin | Notes |
|---|---|---|
| VDD | pin 1 (**3.3V**) | **NOT 5V.** 5V can kill the mic instantly |
| GND | pin 9 (GND) | |
| L/R | a ground pin: 9 too, or 34 | GND = "I'm the left channel". **Never pin 5**: that's the servo board's clock wire, and it would flicker the mic between channels |
| SCK | pin 12 (GPIO 18) | shared with the amp's BCLK |
| WS | pin 35 (GPIO 19) | shared with the amp's LRC |
| SD | pin 38 (GPIO 20) | the mic's sound, going IN to the Pi |

Two wires on one Pi pin: use a breadboard, or a jumper wire with a "Y" splice.

**Telling the Pi about BOTH.** The amp-only line can't record, so swap it for one
that does both (it was made for Google's voice kit, which used these same chips):
```bash
# PI
sudo nano /boot/firmware/config.txt
```
Change `dtoverlay=max98357a` to:
```
dtoverlay=googlevoicehat-soundcard
```
```bash
# PI
sudo reboot
```
Check the new card's name, then record five seconds and play it back:
```bash
# PI
arecord -l
```
```bash
# PI
arecord -D plughw:CARD=sndrpigooglevoi -c 1 -r 16000 -f S16_LE -d 5 test.wav
```
```bash
# PI
aplay -D plughw:CARD=sndrpigooglevoi test.wav
```
If the card name is different, use the one `arecord -l` shows, here and below.

**Making it everyone's default, with a converter.** The card itself only works
at one speed (48,000 samples a second, in stereo). Bolt listens at 16,000 in mono
and Piper speaks at 22,050. ALSA's **plug** layer converts between them, so we
make "plug + this card" the Pi's default sound device.
**A fresh SD card doesn't have this file**: if `journalctl -u bolt-body` says
**"Invalid sample rate"**, this is what's missing.
```bash
# PI
sudo nano /etc/asound.conf
```
```
pcm.!default {
    type asym
    playback.pcm "plughw:CARD=sndrpigooglevoi"
    capture.pcm "plughw:CARD=sndrpigooglevoi"
}
ctl.!default {
    type hw
    card sndrpigooglevoi
}
```
Leave `MIC_DEVICE` and `SPEAKER_DEVICE` **empty** in `pi/bolt.env`: Bolt then
uses the default, converter included. (Naming the card there would skip the
converter, and Bolt would complain about the sample rate.)

**"Error querying device -1" when you start Bolt by hand?** Bolt's background
service already has the mic open (only one program can record at once). Either
watch the service with `journalctl -u bolt-body -f`, or stop it first with
`sudo systemctl stop bolt-body`.

**If the recording is silent:** check VDD is on 3.3V, SD is on pin 38 (not 40,
that's the amp's), and L/R is on GND. **If it's very quiet,** that's normal for
this mic; we'll turn it up in software.

**Heatsinks:** wipe the Pi's chips with a little isopropyl alcohol first, then
press each heatsink on for 10 seconds: the big one on the processor (the square
silver chip), the others on the memory and the USB chip beside it.

### Bolt's face on the screen (ILI9341, 2.8")

Wire it with the Pi **off** (USB sockets on your right, counting from the left):

| Screen | Pi pin | Where |
|---|---|---|
| VCC | 4 (5 V) | edge row, 2nd |
| GND | 20 | edge row, 10th |
| CS | 24 | edge row, 12th |
| RESET | 22 | edge row, 11th |
| DC | 18 | edge row, 9th |
| SDI (MOSI) | 19 | inner row, 10th |
| SCK | 23 | inner row, 12th |
| LED | **16 (GPIO 23)** | edge row, 8th. This is the default, and what Riley uses now. (Pin 32, GPIO 12, gives flicker-free dimming, but ONLY after the setup in "Dimming without flicker". Move the wire and change the settings together, never one without the other) |

Switch on SPI and test it:
```bash
# PI
sudo apt install -y python3-spidev && sudo raspi-config nonint do_spi 0 && sudo reboot
```
```bash
# PI
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.screen test
```
- **Completely dark:** no power: check VCC, GND and LED with the multimeter (5 V and 3.3 V).
- **Dark, but she still talks:** the program is fine; the LED (backlight) wire and the settings
  disagree. Wire on pin 16? Then `bolt.env` must **not** have `SCREEN_BACKLIGHT_PWM=hardware`
  (put a `#` in front of it). Wire on pin 32? Then you need that line AND the config.txt lines
  in "Dimming without flicker". (This is exactly what happened on the rebuild: the restored
  `bolt.env` still said `hardware`, but the wire was on pin 16.)
- **Flickering fast:** the LED wire is on the wrong pin, usually pin 18 (DC) next door, which
  switches thousands of times a second while the screen draws.
- **White but no picture:** the data isn't arriving: beep-test CS, RESET, DC, SDI and SCK.
  (This happened once: the DC wire on pin 18 had slipped off while the LED wire next to it was
  being reseated. Jumper wires on neighbouring pins knock each other loose: check both.)
- **Speckles or stripes:** slow it down with `SCREEN_MHZ` in `bolt.env` (12 is the default).

Once it works, Bolt's body animates the face by itself (read the LESSON in
`pi/bolt_body/animate.py`): **idle** while waiting, **listening** after the wake word,
**thinking**, **speaking** with the mouth following the voice, **confused** if something
went wrong, and **sleeping** after `SLEEP_AFTER_MINUTES` with nobody talking. Designs you
save in the Studio are used next time Bolt's body starts.



### The touch screen

Riley's screen has a second chip for touch (the **XPT2046**). It only needs to know
*whether* you're touching it, not where, so there's nothing to calibrate:

* **Tap** (under a second): she wakes up and listens, like "Hey Riley". Tapping while
  she's talking stops her.
* **Hold for 5 seconds**: she turns the Pi off safely. A ring fills up while you hold;
  let go before it's full and nothing happens.

Both timings are in the Studio's **Body** tab: **ignore touches shorter than** (raise it
if brushes or the cat wake her) and **seconds to hold to turn her off**.

**Wiring** (Pi **off**; same counting as above). Two of these share a pin with the screen,
so use Y-cables like you made for the mic:

| Touch pin | Pi pin | Where |
|---|---|---|
| T_IRQ | 15 (GPIO 22) | inner row, 8th: goes LOW when you touch |
| T_CS | 26 (CE1) | edge row, 13th: the touch chip's own "chip select" |
| T_DO | 21 (MISO) | inner row, 11th: the touch chip talking back |
| T_DIN | 19 (MOSI) | **shared** with the screen's SDI |
| T_CLK | 23 (SCK) | **shared** with the screen's SCK |

The touch chip gets its power from the screen's own VCC and GND, so no extra power wires.

**Let her turn the Pi off** (once): the body needs permission to shut down without a
password. Run `bash ~/robotFriend/pi/install.sh` again, or just:

```bash
# PI
echo "$USER ALL=(root) NOPASSWD: /usr/bin/systemctl start bolt-body, /usr/bin/systemctl stop bolt-body, /usr/bin/systemctl restart bolt-body, /usr/bin/systemctl poweroff" | sudo tee /etc/sudoers.d/bolt-body && sudo chmod 440 /etc/sudoers.d/bolt-body && sudo visudo -c
```

**Test it** (stop Riley first so the test can use the wire):

```bash
# PI
sudo systemctl stop bolt-body
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.touch test
```

Tap and hold: it prints `down`, `tap`, `holding: 25%`... `off`. (The test only prints; it
doesn't turn anything off.) Ctrl+C, then `sudo systemctl start bolt-body`.

**Have to press really hard?** First peel off the clear protective film if it's still on.
Then compare the two "pull-up" settings (stop Riley first, as above). It counts your light
taps both ways, and checks for touches that happen by themselves:

```bash
# PI
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.touch compare
```

If "OFF" catches more light taps and 0 by themselves, add `TOUCH_PULL_UP=off` to `bolt.env`.
(This kind of screen always needs a firm press: it works by pressing two layers together.
A fingernail or the tip of a pen cap works with much less force than a fingertip.)

**After turning off:** wait for the Pi's green light to stop flashing, then switch the
power off. To turn her back on, switch the power on again.

### The wake button: turning her back on

Holding the screen shuts Riley down properly, but then nothing on her can switch her back on
except pulling the plug. The Pi has a trick built in: **while it's shut down (but still
plugged in), connecting GPIO3 to ground starts it up.** No code needed.

Wire a small push button (momentary, "normally open") between:

* **pin 5** (GPIO3), and
* **pin 14** (ground; any ground pin works).

Shut her down, wait for the green light to stop flashing, press the button: she boots.

**One thing to know for later:** GPIO3 is also one of the two wires the servo board
(PCA9685) talks on ("I²C"). They share happily, because the button only matters while she's
off, and the Pi's built-in resistor keeps the wire "high" while nobody presses it. But a press
WHILE she's running can scramble a message to the servos for a moment (a twitch), so the
button belongs somewhere you won't knock it: under the base or at the back, not on top.

### The camera (Camera Module 3)

Riley's camera does two jobs, kept very different on purpose (read the LESSON in
`pi/bolt_body/camera.py`):

* **Noticing you (stays on the Pi).** Twice a second it compares two tiny grey pictures.
  If a person-sized chunk changes for about 1.5 seconds, her face wakes up and the screen
  comes back on. Lights switching on don't count. No picture leaves the Pi for this.
* **Looking when asked (goes to Claude).** "Riley, what's this?", "what can you see?",
  "read this label": she focuses, takes one photo, and Claude looks at it. Photos are only
  taken when you ask and are never saved. A photo stays in that one conversation (Claude
  is sent the whole chat each time), so a conversation with a photo in it is forgotten
  after 5 quiet minutes instead of the usual 30. Ask her to read something by holding it about
  20 cm from the camera.

**Connecting it** (Pi **off**): the camera socket is the long thin one between the HDMI
sockets and the audio jack. Gently lift its plastic clip, slide the ribbon in with the
**silver contacts facing the HDMI sockets**, and press the clip back down. The ribbon
should sit straight and not pull out with a gentle tug.

**In the head:** the camera moves when her head does, so use a 30-50 cm cable with a gentle
loop at the neck (never a sharp fold), and clip it either side of the joint.

**Setting it up and testing** (on the Pi):

```bash
# PI
sudo apt install -y python3-picamera2
sudo systemctl stop bolt-body
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.camera test
sudo systemctl start bolt-body
```

The test saves a photo to `~/riley-photo.jpg` and then reports movement for 20 seconds
(keep still, then wave). If the photo is upside down, put `CAMERA_ROTATION=180` in
`bolt.env` (Riley's camera is, so hers says 180). That also makes her turn the right way to
follow you: don't use `HEAD_FOLLOW_REVERSE` for an upside-down camera. In the Studio's **Body** tab: **screen on when she sees you** (on/off) and
**how small a movement** counts.

Seeing you keeps her SCREEN on, but not her eyes open: she still dozes off after the
Studio's **Doze off after** minutes with nobody talking to her, even with you sitting right
there. Saying her name or tapping the screen wakes her up.

You can run the body on any computer, using a recording instead of a microphone:

```bash
# LUKE'S PC
cd pi && python -m bolt_body.main --mic-file test.wav --speaker-folder out/
```

### The wake word: "Hey Riley"

"Hey Bolt" is a **custom model**: openWakeWord trains it from computer-generated voices
saying "Hey Riley" in thousands of different ways, mixed with background noise and room
echo. It's done in Google Colab (free, in your browser, with a graphics card).

**Training it**
1. In Colab: **Runtime → Change runtime type**: **T4 GPU**, and an older **Runtime
   version** with **Python 3.12** (the newest Python breaks the training tools).
2. Paste all of `pi/training/train_wake_word_colab.py` into ONE cell and press ▶.
   Allow Google Drive when asked. Keep the tab open and click in it now and then.
3. It ends with `DONE!`, and `hey_riley.onnx` lands in Google Drive (`bolt_wake_word`).

**Why that file has so many fixes in it:** the example notebook it's based on was
written for older versions of a dozen tools, and several have changed since (Python,
PyTorch, a moved dataset, a reorganised clip maker). Every fix has a comment saying why.
If training ever breaks again, it'll be another tool that moved: read the error from the
bottom up.

**Putting it on the Pi**
```bash
# LUKE'S PC
scp ~/Downloads/hey_riley.onnx your-username@YOUR-PI-IP:~/robotFriend/pi/
```
Then in `pi/bolt.env`: `WAKE_MODEL=/home/your-username/robotFriend/pi/hey_riley.onnx`, and
`sudo systemctl restart bolt-body`.

**Tuning it with the log.** `journalctl -u bolt-body -f` shows two kinds of line:
- `(wake word score 0.62)`: it woke up.
- `(nearly woke: score 0.41, needs 0.50)`: it heard something close, but not enough.

If your real "Hey Bolt"s keep nearly waking it, **lower** `WAKE_THRESHOLD` (we use 0.3).
If it wakes up by mistake, **raise** it. If no threshold works well, retrain with bigger
settings: `n_samples` 10000 and `steps` 50000 (openWakeWord's recommended size; about an
hour longer on Colab).

## How the server works

Read the LESSON at the top of `server.py`. The short version:

```
 phone browser ──POST /chat {"text":"hi"}──►  mini PC :8770  ──► Haiku / Opus
               ◄────── {"reply":"Hi!"} ──────   (server.py)
 phone browser ──GET /notifications────────►  "any reminders gone off?"
```

The web page (`web/index.html`) is a **client**: it does exactly what the Pi
will do later, just with a keyboard instead of a microphone.

Two more things the server does to keep costs low:

- **Prompt caching:** Claude keeps the start of the conversation in a short-term cache, so resending it is about 10x cheaper.
- **Forgetting on purpose:** after 30 quiet minutes, Bolt starts a fresh conversation. You can also press **New chat**. Reminders are always kept.

The keyboard version still works on a laptop: `python main.py`.

## Things to try

- Open the web page and say "Hi! What's your name?"
- "Remind me to stretch in 2 minutes." Then wait for the 🔔.
- "What reminders do I have?" and "Cancel that one."
- Ask something hard ("Explain how a rainbow forms, step by step") and watch for `ask_expert`.
- **Experiment:** change `ROBOT_NAME` and the personality in `personality.py`. Make it grumpy, or a pirate. Run it again and see how different it feels.

## How much does it cost?

You pay a tiny amount for every message. Everyday chat runs on Haiku, at roughly 0.02p a message.
Only questions passed to the expert cost more (about 1–2p each). Expect well under £1 a month
of normal use. Note that a Claude.ai subscription does **not** include API credit: you buy that
separately at platform.claude.com, under Billing.
You can set a monthly spending limit on the Claude platform website so there are no surprises.

## Coming next

- **Phase 2:** move the brain onto a Raspberry Pi, and add a microphone and speaker so you can *talk* to it.

## Bolt reads your home's diary (logbook, history, errors, calendars)

(Read the second LESSON at the top of `robot_friend/home_assistant.py` first.)

Bolt has four new **read-only** tools. Looking never changes anything:

| Ask Bolt… | Tool it uses | What it reads from Home Assistant |
|---|---|---|
| "When did the back door last open?" | `home_logbook` | the logbook |
| "How cold did the lounge get last night?" | `home_history` | a sensor's history |
| "Why didn't my morning automation run?" | `home_error_log` | the error log |
| "What's on this week?" | `calendar_events` | every calendar HA knows about |

It can also list your **automations** and switch them on or off, because in HA an
automation is just another entity (`automation.morning_lights`).

**The locks are still invisible.** The same `HA_BLOCKED_DOMAINS` rule hides a lock's
logbook entries, history and error-log lines, so Bolt can't learn about the front
door by reading the diary instead.

**The error log needs an admin token.** HA only shows it to administrators. If
Bolt says "the error log needs a token made by an ADMIN user", make a new token while
logged in as an admin (your profile → Security → Long-lived access tokens).

**Privacy:** whatever Bolt reads is sent to Claude so it can understand it. Long logs
are trimmed and anything that looks like a password or token is blanked out first,
but logs can still contain things like names of people and places.

### Automations, scripts and scenes: checked before they run

(Read the LESSON "Automations, scripts and scenes" in `robot_friend/home_assistant.py`.)

Before Bolt runs one, it reads the recipe from Home Assistant and follows every step,
including other scripts and scenes it calls. If anything touches a lock, it refuses.
If it can't read the recipe, it refuses too.

| You ask… | What happens |
|---|---|
| "Run my morning automation" (lights only) | ✅ runs |
| "Run leaving home" (lights off **and** lock the door) | ❌ refused: it touches a lock |
| A script that runs a scene that unlocks the door | ❌ refused: Bolt checks all the way down |
| An automation written in a YAML file | ❌ refused: Bolt can't read it, so it can't check it |
| "Turn off the leaving-home automation" | ✅ allowed: on/off only decides whether it runs *by itself later* |

Reading recipes needs an **admin** token (the same as the error log).

### Closing the back doors

(Read the LESSON "Closing the back doors" in `robot_friend/home_assistant.py`.)

Checking before running still left two sneaky routes, so now:

| You ask… | What happens |
|---|---|
| "Turn off the night lock automation" | ❌ any automation that touches a lock is hidden, like a lock |
| "Turn off away mode" (and an automation unlocks the door when away mode goes off) | ❌ away mode is **read-only**: Bolt can tell you it's on, not change it |
| "Run going-out" (a script that flips away mode) | ❌ it changes a read-only helper, so it's hidden too |
| "Turn on the lights in the porch area" | ❌ Bolt must name devices one by one, never a whole area |
| "Turn on the desk lamp" | ✅ nothing about it can reach a lock |

Bolt works out this protected list itself, from your automations, and remembers it for
5 minutes. So if you change an automation in Home Assistant, Bolt notices within 5
minutes (or straight away if you restart Bolt).

**What Bolt still can't see:** automations written in YAML files. Bolt hides those
completely (better safe than sorry), but it can't tell what *they* watch. If a YAML
automation unlocks the door when a helper changes, move it into HA's editor (Settings →
Automations → ⋮ → Edit in YAML, paste, save) so Bolt can protect its helper too.

## Home Assistant talks through Riley

Any Home Assistant automation can make Riley say something out loud: "the washing's
finished", "someone's at the door", "it's going to rain". The brain has a door for it,
`POST /announce`, and Riley's body checks for new things to say every 3 seconds.

**1. Tell Home Assistant how to reach Riley.** Add this to HA's `configuration.yaml`:

```yaml
rest_command:
  riley_say:
    url: "https://192.168.4.58:8770/announce"
    method: POST
    headers:
      Authorization: !secret riley_key
    content_type: "application/json"
    payload: '{"message": {{ message | tojson }}, "rephrase": {{ (rephrase | default(false)) | tojson }}, "camera": {{ (camera | default("")) | tojson }}, "image": {{ (image | default("")) | tojson }}}'
    verify_ssl: false
```

and this to HA's `secrets.yaml` (the same key the Pi uses, from
`docker exec bolt python -m robot_friend.security show-key`, with `Bearer ` in front):

```yaml
riley_key: "Bearer paste-the-key-here"
```

`verify_ssl: false` is OK here because Home Assistant and Riley's brain are on the **same
mini PC**: the message never leaves the machine. The key still has to be right.

Then in HA: **Developer tools → YAML → Check configuration**, then **Restart**.

**2. Use it in any automation** (Settings → Automations → an action → "Call service"):

```yaml
action: rest_command.riley_say
data:
  message: "The washing machine has finished."
  rephrase: true
```

- `rephrase: true`: Riley says it in her own words and personality (she keeps the facts).
- leave it out: she says your exact words (a little quicker).

Try it straight away from **Developer tools → Actions → `rest_command.riley_say`**.

### Quiet hours 🌙

Overnight (11pm to 7am unless you change it: Studio → Body tab → **Quiet hours**), messages
from Home Assistant and welcome-homes don't wake the house: they appear on the chat page
with a 🌙 instead of being said, and her screen stays dark. Reminders and timers you set
yourself still speak, and so does anything for someone actually at her desk.

### With a camera picture

Add `camera:` and Riley fetches that camera's snapshot from Home Assistant herself, shows it
on her screen while she says the message (20 seconds; change it in the Studio's Body tab),
and puts it in the chat page's notification too. "Hey Riley" or a tap brings her face back.

```yaml
action: rest_command.riley_say
data:
  message: "There's someone at the front door."
  camera: camera.front_door
```

Already sending a picture to your phone? Use the same address it uses: `image:
/api/camera_proxy/camera.front_door` (or a saved snapshot like `/local/snapshots/door.jpg`).
Add the step to the same automation, next to the phone notification.

Pictures are kept in the brain's memory only (the newest 5) and never saved to disk. If you
block cameras (`HA_BLOCKED_DOMAINS=lock,camera`), she refuses to fetch them. If the picture
can't be fetched, she still says the message.

## Morning briefing

Say **"Hey Riley, good morning"** (or "what's on today?"). One tool, `morning_briefing`,
gathers everything at once, so she starts talking quickly:

- the **weather** now and today's forecast (from your first `weather.` entity in HA)
- today's **calendar** and today's **reminders**
- anything notable **overnight** from the logbook (doors, the alarm; routine sensor chatter is skipped)
- how many **errors** Home Assistant logged overnight (needs the admin token)

**Without asking:** the first time her camera recognises you between **5am and noon**, she
gives you the briefing instead of a hello, with the weather on her screen. Once a day each
(the date's saved, so a restart doesn't repeat it), and if you asked for it yourself first,
that counts. Switch it in the Studio: Body tab → People → **Morning brief**. It only works
for faces she's been taught (see "Who's home, and who's at the desk").

Each part is checked on its own, so if one is missing (say, no calendar) she still tells you
the rest. Change how she does it in the Studio's Personality tab: the rules are at the bottom.

## Stop!

Say **"Hey Riley"** (or tap the screen) while she's talking and she stops straight away and listens. ("Stop" on its own doesn't work: she can only listen for her name while she talks.) If she carries on, her log says how close you got ("while talking: best ... score"); lower **How sure she must be WHILE SHE'S TALKING** in the Studio's Body tab to just below that number. While she's
talking she has to be extra sure it was her name (her own voice reaches the mic too), so say
it clearly.

### Echo cancelling: hearing you over her own voice

Her speaker is centimetres from her microphone, so while she talks the mic mostly hears HER.
But she knows exactly what she's saying, so she can subtract it: `pi/bolt_body/echo.py`
lines her voice up with the mic (to the sample), learns what the speaker and the room do to
it, and takes it out. What's left is mostly you. Every phone on speaker does the same.

After each sentence the Pi's log says how well it went:

```
   (echo cancelling: her voice 18 dB quieter at the mic)
```

Every 10 dB is ten times less of her. 15 to 25 is good for a small speaker; it starts low on
the very first sentence (it's still learning the room) and improves. It's switched on in the
Studio (Body tab, **Hearing her name** → **Echo cancelling**); switch it off to compare.

**Is it working on YOUR robot?** Stop Riley and run the self-test: it plays 5 seconds of
sound, records it, and reports the three things echo cancelling needs (the mic not
overloaded, the delay steady, and how much quieter it made her):

```bash
sudo systemctl stop bolt-body
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.echo test
sudo systemctl start bolt-body
```

With it on, "Hey Riley" while she talks should score higher, so you may be able to raise
**Interrupting her** back up (fewer false stops) and still be heard.

## Who's home, and who's at the desk

**Who's home** comes from Home Assistant: your phones already tell it (person.luke:
home / not_home). Riley checks every 30 seconds; when someone changes to "home", she
welcomes them back in her own words. Ask her "who's in?" any time.

**Who's at the desk** comes from her camera, which can recognise faces you teach it
(`pi/bolt_body/faces.py`). When she sees someone she knows, she says hello (at most once
every 3 hours each, and not straight after a welcome-home), and Claude is told who's at the
desk, so memories get saved against the right person.

**Privacy, by design:** only NUMBERS describing a face are kept, on the Pi only, in
`~/.config/riley/faces.json` (readable by you only). No photos, not even while teaching.
Faces she doesn't know are ignored and never stored. Only a NAME ever leaves the Pi. Only
teach her people who've said yes, and `forget NAME` deletes someone completely.

**Teaching her a face** (on the Pi; the first time also downloads the two models, ~39 MB):

```bash
sudo systemctl stop bolt-body
cd ~/robotFriend/pi && .venv/bin/python -m bolt_body.faces enroll Luke
sudo systemctl start bolt-body
```

Look at the camera from about an arm's length and slowly turn your head a little left and
right; she takes 10 looks. Other commands: `faces list` (who she knows), `faces test` (who
she can see right now, with how sure she is), `faces forget Luke`.

In the Studio's Body tab, under **People**: **Greetings** (when people get home, when she
sees them, both, or off) and **Recognise faces** (on/off).

### 📷 See what she sees

The 📷 button on the chat page opens her camera, refreshed about once a second, with boxes:

* **green** round faces: the name if she knows them, otherwise "someone" (just "someone"
  for everyone if **Recognise faces** is off);
* **amber** round everyday things she recognises, with how sure she is: people, cups,
  phones, laptops, books, cats, chairs... (80 kinds, from a model called NanoDet, run on the
  Pi; it downloads once, about 4 MB, the first time you press 📷, so the first look can
  take a few seconds).

How it travels: the page asks the brain, the brain leaves a "view" request on the same desk
the `look` tool uses, the Pi picks it up, finds the faces and things itself, and sends back
the picture plus the boxes. The page draws the boxes. **Nothing is saved, and none of it goes
to Claude.** While anyone's watching, her own screen shows 📷, so nobody watches in secret.
It only asks while the panel is open and the tab is on screen; close it and she stops.
While she's in a conversation the boxes pause (you still see the picture): finding things is
hard work for the Pi, and listening and talking come first. OpenCV is also only allowed 2 of
the Pi's 4 cores, so the other two are always free for her ears and voice.

It's not perfect: it guesses, and a bit of the room can be called a "chair" or "TV" at 50%.
The percentage is how sure it is; it only shows boxes it's at least 45% sure of.

## Riley's Pi in Home Assistant (MQTT)

Riley's Pi can show up in Home Assistant as a device called **Riley**, with:

| Sensor | What it is |
|---|---|
| CPU use, CPU temperature | how hard the Pi's working, and how hot it is (over 80 °C it slows itself down) |
| Memory use, SD card use | how full they are |
| Wi-Fi signal | in dBm: -50 is great, -70 is OK, -80 is poor |
| Power, Power problem | from the Pi's own power check: "under-voltage" means the supply's too weak |
| Started | when the Pi last switched on |
| Riley | awake, dozing, talking, screen off, turning off |
| Minutes sitting | how long you've been sitting in front of her (the move reminder; only if it's on) |

If her program stops (or the Pi loses power), they all go **unavailable**, which you can
use in an automation ("tell me if Riley's been unavailable for 10 minutes").

How it works is in `pi/bolt_body/ha_sensors.py` (the lesson at the top explains MQTT).

### How it's set up at home

Home Assistant runs in **Docker** on the mini PC, so there are **no add-ons** (the
"Mosquitto broker add-on" you'll see in most guides doesn't exist here). Instead the
**broker** (the post office that MQTT messages go through) is its own Docker container:

| | |
|---|---|
| Container name | `mosquitto` (image `eclipse-mosquitto`) |
| Runs on | the mini PC, `luke-MINI-S`, 192.168.4.59, port 1883 |
| Its settings | `/mosquitto/config/mosquitto.conf` (inside the container) |
| Its passwords | `/mosquitto/config/passwd`, named by `password_file` in that settings file |

Neither the `mosquitto` nor the Home Assistant container is in this repo's `compose.yaml`:
they're set up separately on the mini PC.

**LESSON: two separate lists of passwords.** Mosquitto keeps its OWN list of users and
passwords in that `passwd` file. Home Assistant's users (Settings → People → Users) have
nothing to do with it: changing a Home Assistant password does NOT change an MQTT one, and a
Home Assistant user can't log in to MQTT. Riley's Pi logs in to Mosquitto as **`sysriley`**.

### Setting it up (once)

1. **Give Riley an MQTT user** (or reset its password; it's the same command). The `-it`
   lets it ask you for the password twice:

```bash
# MINI PC
docker exec -it mosquitto mosquitto_passwd /mosquitto/config/passwd sysriley
```

```bash
# MINI PC
docker restart mosquitto
```

   Mosquitto only reads the password file when it starts, hence the restart.

2. **On the Pi**, add these to `pi/bolt.env` (type the password in there, nowhere else).
   `MQTT_HOST` is the mini PC, because that's where Mosquitto runs:

```bash
# PI
nano ~/robotFriend/pi/bolt.env
```

```
MQTT_HOST=192.168.4.59
MQTT_PORT=1883
MQTT_USER=sysriley
MQTT_PASSWORD=the-password-from-step-1
```

3. **Test the login before blaming Riley's code.** This sends one message by hand, using the
   same settings Riley will. No output means it worked; `Not authorized` means the user name
   or password doesn't match the `passwd` file (go back to step 1):

```bash
# PI
for v in MQTT_HOST MQTT_USER MQTT_PASSWORD; do export $v="$(grep "^$v=" ~/robotFriend/pi/bolt.env | cut -d= -f2-)"; done
mosquitto_pub -h "$MQTT_HOST" -u "$MQTT_USER" -P "$MQTT_PASSWORD" -t test -m hi
```

   (The first line copies the three MQTT settings out of `bolt.env` into the terminal, so
   `$MQTT_HOST` and friends have values. If `mosquitto_pub` isn't found: `sudo apt install -y mosquitto-clients`.)

4. Run the update as usual (`pi/update.sh`). Give her the usual 2 minutes to start. The log
   should say `(Home Assistant sensors: connected to MQTT)`, and within a minute **Riley**
   appears in Home Assistant under Settings → Devices & services → MQTT. (Home Assistant's
   MQTT integration has to be pointed at the same broker, 192.168.4.59, with an MQTT user of
   its own from the `passwd` file.)

`update.sh` also makes `bolt.env` readable by you only, as it now holds two passwords.

## The move reminder: "time to get up!"

Like the Uno R3 desk reminder, but Riley's camera is the sensor. The decisions are in
`pi/bolt_body/move.py` (read its LESSONs); `main.py` does the looking and the talking.

1. When she sees a face, she starts counting. She checks every 2 seconds.
2. **One missed picture never counts.** Only after 20 s with no face (`MOVE_LOST_SECONDS`) does she
   wonder where you went, and then she **looks round for you** with her head (the same sweep as
   "Looking round for you" above) before deciding anything. Found you to one side? She keeps facing you.
3. Gone for 2 minutes (`MOVE_BREAK_MINUTES`)? That's a break, and the count starts again, but only
   after she's **looked round one more time** to be sure.
4. Sitting for 45 minutes (`MOVE_SIT_MINUTES`)? If she can't see you right then, she looks round
   first (no nagging an empty chair). Then a little tune, a 🚶 on her screen, and she tells you.
5. She listens for 6 seconds: **"I moved"** (or "done", "I'm back") starts the count again;
   **"later"** snoozes 10 minutes, **"give me 5 minutes"** snoozes 5; **"okay"** checks again in 5.
   A **tap** or the **button** (up to 2 minutes after) means "I moved". Anything longer goes to the
   brain as a normal chat. No answer? She asks again in 10 minutes (`MOVE_REPEAT_MINUTES`).
6. She keeps quiet while you're talking to her, during focus mode, and in quiet hours
   (`MOVE_QUIET_FROM` 23 until `MOVE_QUIET_UNTIL` 7).

**In the Studio:** the Body tab has a **Move reminder** group (on/off, sitting time, break, snooze,
ask again, quiet at night), applied within 30 seconds with no restart. Once you've saved the Body tab,
those win over `bolt.env`. The Live tab shows **Sitting** (minutes) as it counts.

`MOVE_PERSON=Luke` makes only your taught face count (slower, and it needs `faces enroll`).
To try it quickly, put `MOVE_SIT_MINUTES=2` and `MOVE_BREAK_MINUTES=1` in `bolt.env`, restart, and
watch: `journalctl -u bolt-body -f | grep move`. Put them back afterwards!

## Moods, props and timers on her screen

**Moods.** Riley's face follows what she's SAYING, not just that she's talking: sad for
a cancelled train, happy for a sunny weekend, surprised, confused. Claude starts each
reply with a hidden "stage direction" like `[sad]`; `robot_friend/stage.py` takes it out
before anything is spoken and sends it to her face instead. The new **sad** and
**surprised** faces can be redesigned in the Studio's Face tab like the others.

**Props.** When something is easier to see than hear, she holds it up in the bottom
corner of her screen while she talks: `[show:🌧️ 8°]`, `[show:🕒 14:05]`, `[show:🗑️]`.
They're emoji, drawn from a colour emoji font on the Pi (`fonts-noto-color-emoji`), so
there are hundreds of them without anyone drawing anything. "Hey Riley" puts it down.

**Timers.** "Hey Riley, set a timer for 10 minutes": a line round the edge of her screen
starts full and shrinks back towards the top as the time runs out, blinking in the last
10 seconds; then she announces it. Unlike reminders (checked every 15 seconds), timers
are checked every second, and they survive a restart. You can have up to 10;
"how long's left on the pasta?" and "cancel the tea timer" work too.

## Christmas hat 🎅

Studio → **Body** tab → **Christmas hat and snow**, then **Save**. With the hat comes a
snow drift along the bottom of her screen (piled up in the left corner, kept low under her
mouth and where props show their text) and a few still snowflakes. Both are drawn straight
after the background, so her eyes, mouth and props are always in front. The shape is a sum
of curves (`snow_height()` in `pi/bolt_body/face.py`, the same in `web/face.js`): a "bump"
for the corner pile, plus two gentle waves so it doesn't look ruled with a ruler.

* **Automatic** (the default): she puts it on by herself on **25 November** and takes it
  off after **6 January** (Twelfth Night), every year. Dates that wrap round New Year are
  a nice puzzle: see `christmas_time()` in `robot_friend/body_settings.py`.
* **On** / **Off**: whenever you like.

It slides down onto her screen within 30 seconds (and onto the chat page and the Face
tab's preview). With the hat on, her sleepy Zs float from her other eye so they don't
hit the pom-pom.

### Stickers: how the hat and the thinking hand are drawn

They're **pictures**, not shapes worked out in code. Each one lives in `web/stickers/`:

* `hat.svg`, `hand.svg`: the drawings. SVG is a picture made of curves, so it stays sharp
  at any size. Open one in a web browser to see it big.
* `hat.png`, `hand.png`: the same, turned into ordinary pictures with see-through
  backgrounds by `make_stickers.js`. These are what Riley actually uses.
* `stickers.json`: where each one goes: how wide, which point of the picture sits where,
  its tilt, and whether it's coloured in her colour. The hand is drawn in greys and
  coloured at draw time ("tint"), so it matches whatever colours you give her face.

The Pi (`face.py`) and the browser (`face.js`) both just place, tilt and fade the
pictures, so they look the same everywhere. To nudge one, change its numbers in
`stickers.json` (e.g. `"y"` to move it down, `"width"` to make it bigger), then run
`git pull` and the update scripts as usual. To redraw one, edit its `.svg` and run
`node make_stickers.js` (or ask me).

Preview it without the Pi's screen: `python -m bolt_body.face preview hat.png hat`

## Backing Riley up

`backup.sh` saves everything that makes Riley *her* into one dated file: memories,
personality, reminders, face designs, body settings, her password and keys, the HTTPS
certificate authority, and `.env`. It keeps the newest 14. `restore.sh` puts one back.

```bash
bash ~/robotFriend/backup.sh
```

**Every night, automatically:** `crontab -e` (pick nano if it asks), and add this line at the
bottom (3:17am every night; change `luke` if your username is different):

```
17 3 * * * /home/luke/robotFriend/backup.sh >> /home/luke/riley-backups/backup.log 2>&1
```

**A second copy somewhere else** (a backup on the same disk can't survive that disk
dying): put the folder in front of the command, e.g. a USB stick:

```
17 3 * * * RILEY_BACKUP_COPY_TO=/media/luke/USB /home/luke/robotFriend/backup.sh >> /home/luke/riley-backups/backup.log 2>&1
```

**Restoring** (Riley's brain stops for a moment while it happens):

```bash
bash ~/robotFriend/restore.sh ~/riley-backups/riley-2026-11-23_0317.tar.gz
```

The backup holds passwords and API keys, so it's made readable by you only. Never upload it
anywhere public.

### A copy in Google Drive (encrypted first)

The backup holds your API key and passwords, so it is **scrambled on the mini PC before it
leaves** (gpg, AES-256, with a passphrase only you have). Google only ever sees noise. The
tool that does the uploading is `rclone`; Drive keeps the newest 14, like the local folder.

1. Install the tools: `sudo apt install -y rclone gnupg`
2. Make the passphrase (a long random one, readable by you only):
   `mkdir -p ~/.config/riley && (umask 077; openssl rand -base64 32 > ~/.config/riley/backup-passphrase)`
   Then `cat ~/.config/riley/backup-passphrase` and **save it in your password manager**.
   If the mini PC dies, that's the only way to unscramble the Drive copies.
3. Connect rclone to Drive: `rclone config`, then `n` (new), name `gdrive`, storage `drive`,
   leave client id/secret empty, scope `drive.file` (it can only see files it made), leave
   the rest as default, and say **yes** to auto config: a browser opens, sign in and allow.
4. Try it: `RILEY_BACKUP_CLOUD=gdrive:riley-backups bash ~/robotFriend/backup.sh`
   It should end with "Encrypted copy uploaded". Look in Drive for a `riley-backups` folder.
5. Every night: change your crontab line to
   `17 3 * * * RILEY_BACKUP_CLOUD=gdrive:riley-backups /home/luke/robotFriend/backup.sh >> /home/luke/riley-backups/backup.log 2>&1`

**Restoring from Drive:** `rclone copy gdrive:riley-backups/riley-2026-11-23_0317.tar.gz.gpg ~/`
then `bash ~/robotFriend/restore.sh ~/riley-2026-11-23_0317.tar.gz.gpg`. On a new machine
with no passphrase file it asks you to type it. A wrong passphrase stops before anything changes.
