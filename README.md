# Rumbo

A self-hosted language studio for learners, teachers and schools. Spanish is the default and Hebrew is a starter pack. Django owns the learner history, grades and review schedule. A React and TypeScript client provides the dashboard, exercises, audio controls, conversations and progress reports.

See [ticket coverage and remaining checks](docs/backlog.md), the [deployment and recovery guide](docs/operations.md) and [security policy](SECURITY.md). Existing installations should back up and follow the upgrade steps before the first rebuild. The sensitive-field migration is one-way.

## First launch

Use Docker Compose v2 with Python 3 for the one-time local credential generator. From the repository root on the `refactor/new-website` branch, run

```sh
python3 init_env.py
docker compose up --build -d --wait
docker compose exec web python manage.py createsuperuser
```

Open [Rumbo](http://localhost:8000) and sign in with that account. At [Administration](http://localhost:8000/admin/), choose **Users → Add user** to create learner accounts. Leave staff and superuser status disabled for learners. Admins can deactivate users, reset passwords and manage permissions. A profile is created on first visit. Use **Profiles** to set a daily provider request limit, **Usages** to check calls, and **Stories** to add news items.

The generator creates a private `.env` and preserves an existing one. If you already have an older `.env`, merge the keys in `.env.example` and use independent random hex values for `SECRET_KEY` and `DB_PASSWORD`. Do not commit credentials. Keep your database password consistent with the previously initialized volume.

Compose uses a new project named `rumbo`, a private PostgreSQL service, and a web server bound to the local machine. The old Flask quiz volume is left alone. All 1,017 vocabulary rows are carried forward. The previous database's shared attempts lack learner IDs, so there is no automatic conversion to individual proficiency.

## New web features

On first visit, choose which optional processing to allow. You can reopen **Cookie settings** from the footer or your profile. Learning analytics start off and a sponsor option appears only when enabled.

- Select your profile initial to open **Settings**. Choose a language, theme, interface locale and optional AI or microphone permissions. These permissions start off. Existing users need to opt in again. Manage MFA, spending limits and sessions here.
- In **Trainers**, practise 16 verbs across five tenses, listen to regional passages and create personal flashcards. **Phrases** has 48 original Spanish examples in six situations. Reveal the meaning and save one example or an entire set to a deck. Use Anki plain text with one tab between front and back. The offline page downloads the current lesson pack and up to 500 cards.
- In **Classes**, learners review invitations and course listings. Assign the Django permission study.teach to unlock Manage and Studio. A separate moderator approves listings. Registration, payments and advertising are disabled by default.
- In **Help**, send private support requests or suggest features. Grant study.analytics to view **Operations**, study.support to answer tickets and study.moderate to handle reviews and listings.
- Compose now starts a worker. For local development run python manage.py studio_worker in another terminal. Configure SMTP before enabling email registration. The public notices are at /about/.

## Try a session

1. Set a target, starting band, interests, dialect, tutor style and daily XP goal in **Settings**. For Puerto Rican Spanish choose **Puerto Rico**. Device voice availability varies.
2. Open **Level tests**. Choose placement, quick check, full assessment, challenge or single skill. A new test replaces any paused test. Resume an unfinished test from Today. For a first check without a microphone, choose a reading or writing skill test.
3. In **Lessons**, choose Pre-A1 through C2 and explore the guided scenarios. Practice reading for meaning, listening without a transcript, writing or speaking. The assessment bank is separate from lessons.
4. Use **Practice** for vocabulary in either direction, journaling, personalized AI exercises and review. Tap **Too easy**, **Just right** or **Too hard** after practice to adjust that skill. The buttons are optional.
5. In **Conversation**, enter a topic or leave it blank. Try “más despacio”, “too easy” or “this is too challenging”. These requests change the current conversation. Adjust persistent defaults in Settings. Wrap up for corrections or choose immediate feedback.
6. Review weak topics, earlier answers, test results and skill changes in **Progress**. Save corrections and teacher notes in **My library** to reuse them as writing prompts. The export includes full activity, preferences, notes and saved chats.

## Configure AI

Rumbo’s AI Watchdog runs inside Django. Each task has a site-wide route. Start with one provider, assign the same model to several tasks, then switch individual tasks as needed. With no models assigned, Rumbo still offers guided lessons and tests, a journal, browser audio, spaced review and scripted conversations.

### Upgrade an existing installation

Keep the existing `.env`, `DB_PASSWORD` and `SECRET_KEY`. Back up your database and [prepare your DATA_KEYS before rebuilding](docs/operations.md#upgrade-safely). Migration 0004 is irreversible. In the repository root, run

```sh
git switch refactor/new-website
git pull --ff-only
```

Add only the provider settings you need to `.env`. Keys and URLs stay on the server. Avoid putting keys in model names or other admin fields.

| Provider in Admin | Server setting | Use |
|---|---|---|
| `mistral` | `MISTRAL_API_KEY` | Hosted Chat Completions |
| `openai` | `OPENAI_API_KEY` | Responses, compatible Chat Completions or audio |
| `ollama` | `OLLAMA_URL=http://ollama:11434/v1` | Optional Ollama service below |
| `default` | `AI_URL` and `AI_KEY` | Existing compatible endpoint |

Rebuild after pulling this change. Compose runs the database migration at startup and creates seven routes. Existing users, learning records and environment defaults stay in place.

```sh
docker compose up -d --build --wait
```

After future credential changes, run `docker compose up -d --wait` to recreate the web container. Changes made in Admin take effect on the next request without a restart.

### Assign models in the AI Watchdog

1. Open [Admin → AI models](http://localhost:8000/admin/study/aimodel/) and add one entry per provider, model ID and protocol. Use an exact model ID available to your account. For example, try `mistral-small-2603` with `mistral` and **Chat Completions · JSON**. Leave both optional rates blank unless you know the input and output prices in USD per million tokens.
2. Open [Admin → AI task routes](http://localhost:8000/admin/study/taskroute/). Select **Conversation**, choose **Use selected model**, select the primary model and save. Repeat for **Grammar and practice feedback** if you want corrections. Register a second model and select it for **CEFR assessment** to have a separate grader.
3. Start a conversation in **Tutor leads** mode. Send a message like “Ayer voy al mercado.” Check [Admin → Usages](http://localhost:8000/admin/study/usage/) for the chosen providers, validation results, latency and token counts. For separate routes, expect a conversation row and a correction row after sending the message. Model registration alone never makes a paid request.
4. To disable a route or return to **Use environment defaults**, clear its primary, fallback and reviewer fields and save the desired mode. To switch a model that is in use, create a new model entry and reassign the relevant routes. Learners can see the configured features and request count under **Settings → Account**.

| Task | What the selected model does | When disabled |
|---|---|---|
| Conversation | Generates natural replies and recognizes difficulty changes | Scripted prompts |
| Exercise generation | Builds practice around a topic or weakness | Curated exercises |
| Grammar and practice feedback | Corrects chat, grades open practice and reviews journals | Guided practice and saved journal entries |
| CEFR assessment | Grades open writing and speaking answers in level tests | Guided test questions |
| Speech recognition | Turns a recording into a Spanish transcript | Browser recognition where available |
| Voice generation | Creates MP3 playback using the selected voice | Browser synthesis where available |
| Memory extraction | Suggests preferences for learner approval when opted in | No extraction or use of stored memories |

Text routes support **Chat Completions · JSON** (`/chat/completions` with JSON object output, `temperature` and `max_tokens`) or **Responses · JSON** (`/responses` with JSON object output and `store=false`). Audio routes use **Audio transcriptions** (`/audio/transcriptions`) or **Audio speech · MP3** (`/audio/speech`). Supply a compatible model and voice ID for the chosen provider. A blank voice uses `SPEECH_VOICE`.

**Environment defaults** use `AI_MODEL` for all text tasks with Chat Completions, `TRANSCRIBE_MODEL` for recognition and `SPEECH_MODEL` for playback. They share `AI_URL` and `AI_KEY`. An empty model name leaves the corresponding default off. When conversation, feedback and memory inherit the defaults, they share one call per turn as before. Selecting models separately can produce up to three primary calls per turn. With a scripted conversation, only explicitly selected feedback and memory routes run.

For additional compatible providers, set `AI_EXTRA_PROVIDERS` to a single-line JSON object in `.env`. Choose distinct lowercase names. For example, `AI_EXTRA_PROVIDERS='{"studio":{"url":"https://provider.example/v1","key":"replace-me"}}'` adds `studio`. Extra endpoints with keys require HTTPS. Keep unauthenticated HTTP endpoints on a private network.

### Watchdog checks and cost controls

- Each call must pass task-specific checks. For example, generated reading questions need three distinct choices. Grades require an integer from 0 to 4, a reliability flag and an explanation. These checks cannot guarantee correct Spanish or a fair grade.
- **Fallback** is optional. The Watchdog can try one selected backup after a connection problem, timeout, HTTP 408, 429, 5xx or malformed output. Authentication failures, explicit refusals and exhausted local quotas stop the request. Network inactivity times out after 35 seconds per attempt.
- **Reviewer** is optional for open CEFR answers. It gets the same question, answer and rubric for a blind second grade. Both scores must match exactly. A missing, invalid or disputed grade leaves the question open with XP and level unchanged. Failure of an optional chat correction or memory suggestion still lets the learner read the tutor’s reply.
- Set each learner’s daily allowance under **Admin → Profiles**. Every provider call counts, including failed attempts, backups, reviewers and audio. A limit of zero blocks all server AI calls. Provider charges may apply. Set per-account USD limits under Accounts and configure provider-side limits as well.
- The [usage report](http://localhost:8000/admin/study/usage/) groups the filtered calls by task, provider and model. Open a row to see the request ID linking a primary attempt with a backup or review. Estimates use configured token or audio rates. Caching, discounts and actual invoices can differ. The report stores operational metadata without prompts, replies, recordings or API keys.

### Local model with Ollama

Set `OLLAMA_URL=http://ollama:11434/v1`, then run

```sh
docker compose --profile local-ai up -d --build --wait
docker compose exec ollama ollama pull qwen2.5:7b
```

Register `ollama`, `qwen2.5:7b` and **Chat Completions · JSON** in Admin. Choose a model that fits your hardware. The example download takes several gigabytes. Use the same Compose profile on subsequent launches. You can run just one task locally while the other routes use hosted models.

### Voice and data handling

- Open the site on localhost, 127.0.0.1 or HTTPS. In a speaking exercise or conversation, click **Enable microphone** and allow access in the browser. The first permission check releases the microphone immediately. Click **Speak** to dictate. To check the signal, select your profile initial and use **Check microphone**. This eight-second level check stays on the device.
- If Chrome previously blocked the microphone, select the site controls next to the address, allow Microphone and reload. Check the operating system permissions too. Native browser recognition may use a remote service. Configure the transcription route if the browser lacks a working speech service.
- Playback tries the enabled synthesis provider, then matching device voices. Remote browser voices require audio permission. The Docker image includes a local eSpeak NG fallback for machines without a matching voice. It synthesizes plain text on your own server with no AI key or speech quota. If running outside Docker, install the espeak-ng executable for the same fallback.
- With server transcription, recordings are capped at one minute in the UI and 8 MB in the API. Audio passes to the provider and is not retained by Rumbo. Transcript grading covers wording. The separate read-aloud option requires an approved audio model and dialect. Voice input can be re-recorded before submission.
- A backup or reviewer may receive the same data as the primary model. Conversation can include preferences, recent turns, confirmed memories and selected story data. Separate chat correction calls include the latest message, level, dialect and explanation language. Separate memory extraction receives only the latest message. Each provider has its own data handling terms.
- Persistent tutor memory starts off. Enable it in Settings. Suggestions remain pending until approved under **My library → Tutor memory**. Edit or delete memories there. Only the 15 most recently updated confirmed entries are included.
- Temporary chats skip saved history, personal memories, skill observations and XP. They use transient database rows for multi-turn context. Finish or sign out to remove them. Abandoned rows are cleared at the next state load after 24 hours of inactivity. Clearing saved chats retains XP, skill statistics and independently saved notes.

### Current events

Add a published HTTPS link, title, source summary and timestamp in **Admin → Stories**. Alternatively set both NEWS_FEEDS and NEWS_RIGHTS to a space-separated list of trusted HTTPS RSS or Atom URLs, recreate the web container and run

```sh
docker compose exec web python manage.py refresh_news
```

The worker runs the feed refresh hourly. Only dated headlines from the last seven days appear in **Current events**. The conversation links to the original source. AI summaries and corrections may contain errors.

## How progress works

- XP records effort. Vocabulary earns 5 XP, reading and listening 10, writing and speaking 20, and a saved conversation reply 5. Completing a test adds 50. Changing difficulty does not directly change proficiency.
- Each independent, graded response updates topic mastery. The newest observation has a weight of 35%. Successful attempts schedule reviews at 1, 3, 7, 14 and 30 days. A miss returns the topic to the review queue. Assisted practice earns XP only.
- Each skill has a heuristic score from 0.1 to 6.9. The integer bands map to Pre-A1 through C2. Normal independent practice at the learner's current difficulty nudges the estimate once per curated item and skill per day. Generated exercises and free journals are excluded from level calculation.
- Tests use the curated question bank. Each skill adapts independently, with large initial steps and smaller subsequent changes. Quick checks make small adjustments. A challenge starts higher and preserves the previous estimate if the result is lower. The dashboard requires four skill estimates and caps the overall average at 0.8 above the weakest skill.
- These are unofficial, uncalibrated estimates. A guided fill-in exercise provides limited evidence of spontaneous language production. The user-selected starting point, question repetition, speech recognition and model behavior can affect results. Use the same assessment mode for comparisons.

## Local development and tests

Use Python 3.12 and Node 24. Without a DATABASE_URL Django uses a local SQLite database. Local Python processes read environment variables directly. Compose reads `.env`.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(40))')"
(cd frontend && npm ci && npm run build)
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
python manage.py runserver
```

Rebuild and collect static files after UI changes. For Vite development, start Django with `TRUSTED_ORIGINS=http://localhost:5173`, run `npm run dev` in frontend, then open [the Vite client](http://localhost:5173/static/). The Django server on port 8000 serves the API.

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python verify_upgrade.py
pip install playwright
python -m playwright install chromium
python e2e.py
```

The browser smoke test starts its own temporary server and SQLite database. It exercises login, dashboard, practice, feedback, library, journaling, test resume, conversation, preferences, mobile navigation, administration and logout. It registers three models in Admin and routes conversation, correction and transcription through local HTTP fixtures. CI runs full Chromium with a synthetic input device, checks denied and granted microphone permissions, inspects the accessibility tree on desktop and mobile layouts, exercises MediaRecorder and WAV conversion, simulates native recognition, checks microphone release and plays a real local voice sample when eSpeak NG is installed. The API tests mock provider HTTP responses. To exercise PostgreSQL, supply a test DATABASE_URL with permission to create a test database.

## Implementation map

| Location | Responsibility |
|---|---|
| frontend/src | Responsive client, voice and playback controls |
| study/content.py and study/data | Lesson bank, vocabulary, selection and accepted alternatives |
| study/learning.py | Assessment, scoring, answer history, mastery and scheduling |
| study/tutor.py | Topics, conversation modes, feedback and memory candidates |
| study/ai.py | Task context, instructions and validation |
| study/providers.py | Server credentials and provider protocol adapters |
| study/watchdog.py | Routing, quota reservation, retries, review and metering |
| study/views.py and study/models.py | Authenticated API, per-user state and persistence |
| study/admin.py | Models, task routes, account limits, usage reports and news |
| config | Django settings, routing and WSGI |

The supplied configuration targets a personal installation. Before exposing it beyond localhost, set up HTTPS and a trusted reverse proxy, configure host and origin lists, enable secure cookies with HTTPS=1, add perimeter rate limits for login and admin, and arrange PostgreSQL backups. Keep 127.0.0.1 in ALLOWED_HOSTS for the container health check. Run Django's deployment checks against your deployment settings.
