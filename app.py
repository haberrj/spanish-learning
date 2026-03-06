from flask import Flask, render_template, request, redirect, jsonify, session
import psycopg2
import random
import os
import unicodedata
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-secret")


def remove_accents(s):
    return "".join(
        c for c in unicodedata.normalize("NFKD", s)
        if not unicodedata.combining(c)
    )


def db():
    return psycopg2.connect(os.getenv("DATABASE_URL"))


@app.route("/")
def home():
    return redirect("/dashboard")


@app.route("/dashboard")
def dashboard():
    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT DATE(timestamp) AS day,
               AVG(CASE WHEN correct THEN 1 ELSE 0 END) * 100 AS pct
        FROM attempts
        GROUP BY day
        ORDER BY day
    """)
    score_data = cur.fetchall()

    cur.execute("""
        WITH first_correct AS (
            SELECT word_id, MIN(DATE(timestamp)) AS learned_day
            FROM attempts
            WHERE correct = TRUE
            GROUP BY word_id
        )
        SELECT learned_day, COUNT(*)
        FROM first_correct
        GROUP BY learned_day
        ORDER BY learned_day
    """)
    learned_data = cur.fetchall()

    con.close()
    return render_template(
        "dashboard.html",
        score_data=score_data,
        learned_data=learned_data
    )


@app.route("/wrong-words")
def wrong_words():
    con = db()
    cur = con.cursor()

    cur.execute("""
        SELECT words.spanish, words.english, wrong_words.wrong_count
        FROM wrong_words
        JOIN words ON words.id = wrong_words.word_id
        ORDER BY wrong_words.wrong_count DESC
    """)

    rows = cur.fetchall()
    con.close()

    return render_template("wrong_words.html", words=rows)


# =====================================================
#                      QUIZ
# =====================================================
@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    con = db()
    cur = con.cursor()

    q = session.get("quiz")

    # --- read args / defaults from existing quiz if present ---
    mode = request.args.get("mode", q["mode"] if q else "es-en")
    max_rank = request.args.get("max_rank", q["max_rank"] if q else None)
    start = request.args.get("start")
    cont = request.args.get("continue")
    questions = request.args.get("questions")

    # --- safe parsing ---
    try:
        max_rank = int(max_rank) if max_rank else None
    except:
        max_rank = None

    try:
        questions = int(questions) if questions else None
    except:
        questions = None

    # ==========================================================
    # 1) Start NEW quiz (process start=1) THEN redirect to ?continue=1
    #    This PRG step removes start=1 from the URL to prevent loops.
    # ==========================================================
    if (start and not cont) or not q:

        # Build candidate set
        if max_rank:
            cur.execute(
                "SELECT id FROM words WHERE rank <= %s ORDER BY rank ASC",
                (max_rank,),
            )
        else:
            cur.execute("SELECT id FROM words ORDER BY rank ASC")

        ids = [row[0] for row in cur.fetchall()]
        random.shuffle(ids)

        if questions:
            ids = ids[:questions]

        if not ids:
            con.close()
            return "No words available.", 500

        session["quiz"] = {
            "ids": ids,
            "i": 0,
            "correct": 0,
            "mode": mode,
            "max_rank": max_rank,
            "questions": questions,
        }
        # IMPORTANT: redirect to drop start=1 from URL
        con.close()
        return redirect("/quiz?continue=1")

    # ==========================================================
    # 2) If quiz exists AND is complete → show results
    #    (At this point, URL no longer has start=1 due to redirect.)
    # ==========================================================
    q = session.get("quiz")  # re-read after possible reset
    if q and q["i"] >= len(q["ids"]):
        con.close()
        return render_template(
            "quiz_result.html",
            correct=q["correct"],
            total=len(q["ids"]),
            mode=q["mode"],
            max_rank=q["max_rank"],
            questions=q["questions"],
        )

    # ==========================================================
    # 3) POST → Grade answer
    # ==========================================================
    if request.method == "POST":

        if q["i"] >= len(q["ids"]):
            con.close()
            return jsonify({"finished": True})

        current_id = q["ids"][q["i"]]
        user_answer = request.form["answer"].strip().lower()

        cur.execute("SELECT spanish, english FROM words WHERE id=%s", (current_id,))
        spanish, english = cur.fetchone()

        correct_answer = english if q["mode"] == "es-en" else spanish

        is_correct = (
            remove_accents(user_answer) == remove_accents(correct_answer.lower())
        )

        cur.execute("""
            INSERT INTO attempts (word_id, correct, timestamp)
            VALUES (%s, %s, %s)
        """, (current_id, is_correct, datetime.now()))
        con.commit()

        if not is_correct:
            cur.execute("""
                INSERT INTO wrong_words (word_id, wrong_count)
                VALUES (%s, 1)
                ON CONFLICT (word_id)
                DO UPDATE SET wrong_count = wrong_words.wrong_count + 1
            """, (current_id,))
            con.commit()
        else:
            q["correct"] += 1

        q["i"] += 1
        session["quiz"] = q

        finished = q["i"] >= len(q["ids"])

        con.close()
        return jsonify({
            "correct": is_correct,
            "correct_answer": correct_answer,
            "finished": finished,
            "final_correct": q["correct"],
            "total": len(q["ids"]),
        })

    # ==========================================================
    # 4) GET → Show current question
    # ==========================================================
    current_id = q["ids"][q["i"]]
    cur.execute("SELECT spanish, english FROM words WHERE id=%s", (current_id,))
    spanish, english = cur.fetchone()

    question = spanish if q["mode"] == "es-en" else english

    con.close()
    return render_template(
        "quiz.html",
        word_id=current_id,
        question=question,
        mode=q["mode"],
        max_rank=q["max_rank"],
        questions=q["questions"],
        index=q["i"],
        total=len(q["ids"])
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
