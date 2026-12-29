# Rumbo

A self-hosted Spanish learning studio for individual accounts. Django owns the learner history, grades and review schedule. A React and TypeScript client provides the dashboard, exercises, audio controls, conversations and progress reports.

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

## Try a session

1. Set a target, starting band, interests, dialect, tutor style and daily XP goal in **Settings**. For Puerto Rican Spanish choose **Puerto Rico**. Device voice availability varies.
2. Open **Level tests**. Choose placement, quick check, full assessment, challenge or single skill. A new test replaces any paused test. Resume an unfinished test from Today. For a first check without a microphone, choose a reading or writing skill test.
3. In **Lessons**, choose a band and explore one of 32 original scenarios. Practice reading for meaning, listening without a transcript, writing or speaking. The guided question bank reuses scenarios and is intentionally small.
4. Use **Practice** for vocabulary in either direction, journaling, personalized AI exercises and review. Tap **Too easy**, **Just right** or **Too hard** after practice to adjust that skill. The buttons are optional.
5. In **Conversation**, enter a topic or leave it blank. Try “más despacio”, “too easy” or “this is too challenging”. These requests change the current conversation. Adjust persistent defaults in Settings. Wrap up for corrections or choose immediate feedback.
6. Review weak topics, earlier answers, test results and skill changes in **Progress**. Save corrections and teacher notes in **My library** to reuse them as writing prompts. The export includes full activity, preferences, notes and saved chats.

## Configure AI

With blank model names, the app runs in guided mode. You can use exercises, tests, journals, browser audio, spaced review and scripted conversation prompts. Free conversation, personalized generation and automatic feedback on open responses require a configured chat model.

### Hosted provider

Set these values in `.env` for a provider exposing an OpenAI-compatible API. The example uses model IDs that must be enabled on your account. Choose a chat model that supports JSON object responses, temperature and max_tokens.

```dotenv
AI_URL=https://api.openai.com/v1
AI_MODEL=gpt-4o-mini
AI_KEY=replace_with_your_provider_key
TRANSCRIBE_MODEL=whisper-1
SPEECH_MODEL=tts-1
SPEECH_VOICE=alloy
```

Run `docker compose up -d --wait` to apply changes. All three model features use the same base URL and key. Each is optional. Provider requests may incur charges. The daily limit counts calls per account, including failures, generated exercises and audio. Set a provider spending cap separately. An unavailable or malformed grading response leaves the answer pending for retry.

### Local model with Ollama

For a local chat provider, set the following in `.env`. Leave speech models blank to use browser voices.

```dotenv
AI_URL=http://ollama:11434/v1
AI_MODEL=qwen2.5:7b
AI_KEY=
TRANSCRIBE_MODEL=
SPEECH_MODEL=
```

```sh
docker compose --profile local-ai up -d --wait
docker compose exec ollama ollama pull qwen2.5:7b
```

The model download takes several gigabytes. Choose a model appropriate for your hardware. Start the same Compose profile on subsequent launches. Model quality and response times vary. Provider calls time out after 35 seconds of network inactivity.

### Voice and data handling

- Microphone access requires localhost or HTTPS and browser permission. Turn-based voice input uses browser speech recognition by default, which may rely on a remote service. Browser speech synthesis uses an available Spanish voice. If the device lacks support, configure the corresponding provider model.
- With server transcription, recordings are capped at one minute in the UI and 8 MB in the API. Audio passes to the provider and is not retained by Rumbo. Speech assessment uses the transcript and cannot grade pronunciation. Voice input can be re-recorded before submission.
- With AI enabled, exercise responses and relevant context are sent to the configured endpoint. For conversation, this can include preferences, recent turns and selected story data. The provider has its own data handling terms.
- Persistent tutor memory starts off. Enable it in Settings. Suggestions remain pending until approved under **My library → Tutor memory**. Edit or delete memories there. Only the 15 most recently updated confirmed entries are included.
- Temporary chats skip saved history, personal memories, skill observations and XP. They use transient database rows for multi-turn context. Finish or sign out to remove them. Abandoned rows are cleared at the next state load after 24 hours of inactivity. Clearing saved chats retains XP, skill statistics and independently saved notes.

### Current events

Add a published HTTPS link, title, source summary and timestamp in **Admin → Stories**. Alternatively set `NEWS_FEEDS` to a space-separated list of trusted HTTPS RSS or Atom URLs, recreate the web container and run

```sh
docker compose exec web python manage.py refresh_news
```

Run that command periodically from your scheduler if desired. Only dated headlines from the last seven days appear in **Current events**. The conversation links to the original source. AI summaries and corrections may contain errors.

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
pip install playwright
python -m playwright install chromium
python e2e.py
```

The browser smoke test starts its own temporary server and SQLite database. It exercises login, dashboard, practice, feedback, library, journaling, test resume, conversation, preferences, mobile navigation, administration and logout. Speech input is simulated. The API tests mock provider HTTP responses. To exercise PostgreSQL, supply a test DATABASE_URL with permission to create a test database.

## Implementation map

| Location | Responsibility |
|---|---|
| frontend/src | Responsive client, voice and playback controls |
| study/content.py and study/data | Lesson bank, vocabulary, selection and accepted alternatives |
| study/learning.py | Assessment, scoring, answer history, mastery and scheduling |
| study/tutor.py | Topics, conversation modes, feedback and memory candidates |
| study/ai.py | Chat, exercise generation, grading, speech and daily request quotas |
| study/views.py and study/models.py | Authenticated API, per-user state and persistence |
| study/admin.py | Account limits, usage and news |
| config | Django settings, routing and WSGI |

The supplied configuration targets a personal installation. Before exposing it beyond localhost, set up HTTPS and a trusted reverse proxy, configure host and origin lists, enable secure cookies with HTTPS=1, add perimeter rate limits for login and admin, and arrange PostgreSQL backups. Keep 127.0.0.1 in ALLOWED_HOSTS for the container health check. Run Django's deployment checks against your deployment settings.
