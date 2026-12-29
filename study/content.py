import csv
import random
from collections import defaultdict
from pathlib import Path

from .models import Attempt

DATA = Path(__file__).parent / "data"
SKILLS = ("reading", "listening", "writing", "speaking")
BANDS = ["Pre-A1", "A1", "A2", "B1", "B2", "C1", "C2"]
BANK = []
for line in (DATA / "scenarios.txt").read_text().splitlines():
    if not line or line.startswith("#"):
        continue
    band, topic, passage, question, correct, others, task, phrase, answer, tip = (
        line.split("|")
    )
    BANK.append(
        dict(
            id=f"scene-{len(BANK)}",
            level=int(band),
            topic=topic,
            passage=passage,
            question=question,
            correct=correct,
            others=others.split(";"),
            task=task,
            phrase=phrase,
            answer=answer.split("/"),
            tip=tip,
        )
    )
with (DATA / "words.csv").open(encoding="utf-8-sig") as file:
    WORDS = list(csv.DictReader(file))
TRANSLATIONS = defaultdict(list)
for row in WORDS:
    for source, dest in (("Word", "Translation"), ("Translation", "Word")):
        TRANSLATIONS[source, row[source].lower()].extend(
            row[dest].split("/") if dest == "Translation" else [row[dest]]
        )


def vocabulary(direction, rank, term):
    col = "Word" if direction == "es-en" else "Translation"
    words = [
        w for w in WORDS if int(w["Rank"]) <= rank and (not term or w["Word"] == term)
    ]
    word = random.choice(words or WORDS[:rank])
    answers = TRANSLATIONS[col, word[col].lower()]
    return dict(
        item="word-" + word["Rank"],
        direction=direction,
        rank=rank,
        topic=word["Word"],
        level=1,
        skill="vocabulary",
        prompt=word[col],
        answers=sorted(set(answers)),
        tip=" · ".join(
            filter(
                None,
                [
                    word["Article"],
                    word["Word"],
                    word["Part of Speech"],
                    word["Translation"],
                ],
            )
        ),
    )


def exercise(user, skill, level, topic="", production=False, exclude=()):
    recent = list(
        Attempt.objects.filter(user=user, skill=skill)
        .order_by("-created")
        .values_list("item", flat=True)[:12]
    )
    options = [
        s for s in BANK if (s["topic"] == topic if topic else s["level"] == level)
    ]
    if not options:
        options = [s for s in BANK if s["level"] == level]
    random.shuffle(options)

    def priority(s):
        return (
            s["id"] in exclude,
            (12 - recent.index(s["id"])) if s["id"] in recent else 0,
        )

    s = min(options, key=priority)
    q = dict(item=s["id"], skill=skill, topic=s["topic"], level=s["level"])
    if skill in ("reading", "listening"):
        choices = [s["correct"], *s["others"]]
        random.shuffle(choices)
        q.update(
            prompt=s["question"],
            choices=choices,
            passage=s["passage"],
            answers=[s["correct"]],
            tip=s["passage"],
        )
    elif production:
        q.update(prompt=s["task"], open=True)
    else:
        q.update(prompt=s["phrase"], answers=s["answer"], tip=s["tip"])
    return q
