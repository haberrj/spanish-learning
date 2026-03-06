# Spanish Trainer (Flask + PostgreSQL + Docker Compose)

A Spanish vocabulary training app built with **Flask** and **PostgreSQL**, packaged for easy development and deployment using **Docker Compose**.

The app provides:
- A quiz system with progress tracking
- A dashboard with per‑day accuracy stats and learned‑word analytics
- A list of most‑missed words
- Automatic Postgres initialization via SQL scripts

---

## 🧠 Features

- **Two quiz modes**: Spanish ➜ English (`es-en`) and English ➜ Spanish (`en-es`)
- **Accent‑insensitive answer handling**
- **Daily performance dashboard**
- **Word learning history**
- **Wrong‑word tracking** with auto‑increment counters
- **Fully Dockerized** development setup

---

## 🏗 Architecture Overview

- **Flask app** (`app.py`)  
  Serves HTML templates (`quiz`, `results`, `dashboard`, `wrong_words`) and exposes REST endpoints for quiz logic.

- **Postgres database**  
  Auto‑runs any SQL files placed in `postgres/init/` on first startup.

- **Docker Compose**  
  Orchestrates app + DB, including volume persistence.

---

## 🚀 Getting Started

### **Prerequisites**
- Docker + Docker Compose
- (Optional) Python 3.10+ if running without Docker

---

## ⚡ Quick Start (Docker)

1. Clone the repo and ensure this structure exists:

```
.
├─ app.py
├─ docker-compose.yml
├─ postgres/
│  └─ init/        # SQL files go here
└─ templates/
```

2. (Optional) Create a `.env` file for secrets:

```
SECRET_KEY=change-this
DATABASE_URL=postgresql://spanish:mypassword@db:5432/spanishdb
```

3. Start everything:

```bash
docker compose up --build
```

4. Open the app:

👉 http://localhost:5000

5. Stop containers:

```bash
docker compose down
```

6. Reset the database (deletes volume):

```bash
docker compose down -v
```

---

## 🐍 Running Locally (Without Docker)

1. Create virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
pip install flask psycopg2-binary
```

2. Create Postgres DB + user:

```bash
createdb spanishdb
createuser spanish -P
```

3. Set environment variables:

```bash
export DATABASE_URL=postgresql://spanish:mypassword@localhost:5432/spanishdb
export SECRET_KEY=dev-secret
```

4. Run app:

```bash
python app.py
```

---

## ⚙️ Configuration

| Variable       | Meaning                             | Default     |
|----------------|-------------------------------------|-------------|
| `DATABASE_URL` | PostgreSQL connection string         | required    |
| `SECRET_KEY`   | Flask session secret                 | dev-secret  |

---

## 🗄 Database Structure

The app expects:

### `words`
| column   | type | description |
|----------|------|-------------|
| id       | PK   | word ID |
| spanish  | text | Spanish word |
| english  | text | English translation |
| rank     | int  | frequency / difficulty rank |

### `attempts`
Records every quiz attempt.

| column     | type |
|------------|------|
| id         | PK |
| word_id    | FK -> words.id |
| correct    | boolean |
| timestamp  | datetime |

### `wrong_words`
Tracks how often a word was missed.

| column     | type |
|------------|------|
| word_id    | PK + FK |
| wrong_count | int |

### Auto-run SQL
Place SQL in:

```
postgres/init/*.sql
```

These run **only on first DB startup**.

---

## 🧭 App Routes

### `/`
Redirects to `/dashboard`.

### `/dashboard`
Shows:
- Daily quiz accuracy
- Words learned per day

### `/wrong-words`
Table of most-missed words, sorted by wrong_count.

### `/quiz` (GET)
Starts or continues a quiz.

Query parameters:
- `mode` = `es-en` (default) or `en-es`
- `max_rank` = limit words by rank
- `questions` = total number of questions
- `start=1` begins a new quiz

### `/quiz` (POST)
Grades an answer and returns JSON:
```json
{
  "correct": true/false,
  "correct_answer": "...",
  "finished": true/false,
  "final_correct": X,
  "total": Y
}
```

---

## 📡 Example cURL Usage

Start a new 10‑question quiz (rank <= 200):

```bash
curl -i "http://localhost:5000/quiz?mode=es-en&max_rank=200&questions=10&start=1"
```

Start a session and submit an answer:

```bash
curl -c cookies.txt "http://localhost:5000/quiz?start=1"
curl -b cookies.txt -X POST -d "answer=hola" "http://localhost:5000/quiz"
```

---

## 📁 Project Structure

```
.
├─ app.py
├─ docker-compose.yml
├─ postgres/
│  └─ init/
│     ├─ 01_create_tables.sql   # optional
│     └─ 02_seed_words.sql      # optional
└─ templates/
   ├─ dashboard.html
   ├─ wrong_words.html
   ├─ quiz.html
   └─ quiz_result.html
```

---

## 🛠 Troubleshooting

### App can’t connect to database
- Ensure `DATABASE_URL` matches the container hostname `db`.

### Init SQL not running
- They only run **once**. Reset database:
  ```bash
  docker compose down -v && docker compose up --build
  ```

### Session not saved
Ensure:
- Your browser accepts cookies
- `SECRET_KEY` is set

### Port conflict
Edit `docker-compose.yml`:

```yaml
ports:
  - "5001:5000"
```

---

## 📜 License

Add your preferred license here (e.g., MIT).
