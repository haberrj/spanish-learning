import math
import unicodedata
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import ai, watchdog
from .assessment import draw
from .content import SKILLS, exercise, lessons, vocabulary
from .models import Attempt, Mastery, Profile, Run, Task
from .packs import PACKS, account, owned

DEFAULTS = dict(
    dialect="es-MX",
    interests="",
    avoid="",
    goal="Everyday fluency",
    style="Friendly",
    explanation="English",
    speed=0.9,
    corrections="End",
    memory=False,
    starting=2,
    target=4,
    mode="Adaptive",
    offsets={},
    fixed=2,
    daily=50,
)


def prefs(p):
    return {**DEFAULTS, "dialect": PACKS[p.language]["dialects"][0][0], **p.preferences}


def overall(scores):
    vals = [scores[k] for k in SKILLS if k in scores]
    if len(vals) < 4:
        return None
    return round(min(sum(vals) / 4, min(vals) + 0.8), 1)


def clamp(value, lo=0, hi=6):
    return min(hi, max(lo, value))


def estimate(p, skill):
    return p.scores.get(skill, prefs(p)["starting"])


def difficulty(p, skill):
    cfg = prefs(p)
    base = cfg["fixed"] if cfg["mode"] == "Manual" else math.floor(estimate(p, skill))
    return clamp(base + cfg["offsets"].get(skill, 0))


def public(run):
    q = run.current
    visible = {k: v for k, v in q.items() if k not in ("answers", "tip")}
    if q.get("skill") == "vocabulary":
        visible.update(topic="Vocabulary", item="word")
    return dict(
        id=str(run.id),
        mode=run.mode,
        position=run.cursor,
        total=len(run.sequence),
        current=visible,
        finished=run.finished,
        result=run.result,
    )


def choose(run, p):
    skill = run.sequence[run.cursor]
    lev = clamp(math.floor(run.estimates[skill]))
    return draw(
        p.user,
        skill,
        lev,
        account(p.user).settings.get("ai") and watchdog.enabled(Task.ASSESSMENT),
    )


def start(p, data):
    mode = data.get("mode", "practice")
    skill = data.get("skill", "reading")
    if skill not in (*SKILLS, "vocabulary", "journal") or mode not in (
        "practice",
        "placement",
        "quick",
        "full",
        "skill",
        "challenge",
    ):
        raise ValidationError("Invalid activity")
    if mode != "practice":
        if skill not in SKILLS:
            raise ValidationError("Choose a language skill")
        n = {"placement": 3, "quick": 1, "full": 5, "skill": 6, "challenge": 3}[mode]
        seq = ([skill] if mode == "skill" else list(SKILLS)) * n
        estimates = {
            s: clamp(estimate(p, s) + (1 if mode == "challenge" else 0), 0.1, 6.9)
            for s in seq
        }
        run = Run(**owned(p.user), mode=mode, sequence=seq, estimates=estimates)
        run.current = choose(run, p)
    else:
        lev = difficulty(p, skill)
        topic = str(data.get("topic", ""))[:100]
        custom = topic and not any(s["topic"] == topic for s in lessons(p.language))
        generate = data.get("generate") is True
        if generate and (
            skill not in SKILLS
            or not (
                account(p.user).settings.get("ai") and watchdog.enabled(Task.EXERCISE)
            )
        ):
            raise ValidationError("AI exercise generation is unavailable.")
        if skill in SKILLS and (
            generate
            or (
                custom
                and (
                    account(p.user).settings.get("ai")
                    and watchdog.enabled(Task.EXERCISE)
                )
            )
        ):
            q = ai.personalized(
                p.user, skill, lev, topic or "Everyday conversation", prefs(p)
            )
        elif skill == "vocabulary":
            rank = data.get("rank", 1017)
            if type(rank) != int or not 1 <= rank <= 1017:
                raise ValidationError("Choose a rank from 1 to 1017")
            q = vocabulary(data.get("direction", "en-es"), rank, topic, p.language)
        elif skill == "journal":
            q = dict(
                item="journal",
                skill="writing",
                topic="Free writing",
                level=difficulty(p, "writing"),
                prompt=str(
                    data.get("prompt") or "Write a short journal entry about your day."
                )[:400],
                open=True,
                journal=True,
            )
        else:
            q = exercise(
                p.user,
                skill,
                lev,
                topic,
                production=data.get("open") is True
                and account(p.user).settings.get("ai")
                and watchdog.enabled(Task.CORRECTION),
            )
        run = Run(**owned(p.user), mode=mode, sequence=[skill], current=q)
    run.save()
    return public(run)


def normalize(text):
    return " ".join(
        unicodedata.normalize("NFC", text).casefold().strip(" .¡!¿?").split()
    )


def evaluate(user, q, answer, *, assessment):
    if q.get("open"):
        if (
            not assessment
            and not (
                account(user).settings.get("ai") and watchdog.enabled(Task.CORRECTION)
            )
            and (q.get("journal") or q.get("generated"))
        ):
            return None, dict(
                explanation="Saved to your history for comparison. Connect a model for writing feedback."
            )
        return ai.grade(user, q, answer, assessment=assessment)
    correct = normalize(answer) in [normalize(a) for a in q["answers"]]
    return float(correct), dict(
        correction="" if correct else " / ".join(q["answers"]), explanation=q["tip"]
    )


def observe(user, skill, topic, score):
    now = timezone.now()
    m, _ = Mastery.objects.get_or_create(
        **owned(user), skill=skill, topic=topic, defaults={"due": now}
    )
    m.count += 1
    m.strength = round(m.strength * 0.65 + score * 0.35, 3)
    m.streak = m.streak + 1 if score >= 0.75 else 0
    m.due = now + timedelta(days=[0, 1, 3, 7, 14, 30][min(m.streak, 5)])
    m.save()


def update_test(run, p, q, score):
    skill = q["skill"]
    # Larger initial steps explore the range. Later answers refine the estimate.
    index = run.sequence[: run.cursor].count(skill)
    step = [1.0, 0.7, 0.45, 0.3, 0.2, 0.15][min(index, 5)]
    if run.mode == "quick":
        step = 0.2
    if run.mode == "challenge" and not index:
        # Passing the harder probe earns the jump. Do not add a second band for that same answer.
        step = 0 if score >= 0.75 else 1
    if Attempt.objects.filter(
        **owned(p.user),
        skill=skill,
        item=q["item"],
        created__gte=timezone.now() - timedelta(days=30),
    ).exists():
        step = 0
        if not index:
            run.estimates[skill] = estimate(p, skill)
    run.estimates[skill] = round(
        clamp(run.estimates[skill] + step * (score - 0.60) / 0.40, 0.1, 6.9), 2
    )
    if run.cursor + 1 == len(run.sequence):
        for s, value in run.estimates.items():
            previous = estimate(p, s)
            # Challenges must demonstrate the extra level. A missed challenge is not a demotion.
            if run.mode == "challenge":
                value = max(previous, value)
            p.scores[s] = round(value, 1)
        run.result.update(scores=p.scores, level=overall(p.scores))


def submit(user, run, data, *, analytics_version=0):
    answer = data.get("answer", "")
    if not isinstance(answer, str) or not 0 < len(answer.strip()) <= 3000:
        raise ValidationError("Provide an answer of up to 3,000 characters.")
    if run.finished or run.cancelled or data.get("position") != run.cursor:
        raise ValidationError("This question is no longer active.")
    q = run.current
    assisted = data.get("assisted") is True or (
        q["skill"] == "speaking" and data.get("voice") is not True
    )
    if assisted and run.mode != "practice":
        raise ValidationError(
            "Use the microphone for speaking tests. You can take a single-skill test instead."
        )
    score, fb = evaluate(user, q, answer, assessment=run.mode != "practice")
    with transaction.atomic():
        p = Profile.objects.select_for_update().get(**owned(user))
        run = Run.objects.select_for_update().get(pk=run.pk, user=user)
        if run.finished or run.cancelled or data.get("position") != run.cursor:
            raise ValidationError("Already submitted.")
        skill = q["skill"]
        xp = {"vocabulary": 5, "writing": 20, "speaking": 20}.get(skill, 10)
        before = overall(p.scores)
        if score is not None and not assisted:
            if run.mode == "practice":
                observe(user, skill, q["topic"], score)
            if (
                fb.get("pattern")
                and fb.get("correction")
                and fb["pattern"] != q["topic"]
                and score < 1
            ):
                observe(user, skill, fb["pattern"], min(score, 0.5))
            if run.mode != "practice":
                if q.get("open"):
                    run.result["kind"] = "Open responses"
                update_test(run, p, q, score)
            elif skill in SKILLS and not q.get("journal") and not q.get("generated"):
                old = estimate(p, skill)
                # Repeated easy items do not propel a learner through higher bands.
                repeated = Attempt.objects.filter(
                    **owned(user),
                    skill=skill,
                    item=q["item"],
                    created__date=timezone.localdate(),
                ).exists()
                delta = (
                    (score - 0.65) * 0.20
                    if not repeated and q["level"] == clamp(math.floor(old))
                    else 0
                )
                p.scores[skill] = round(clamp(old + delta, 0.1, 6.9), 3)
        run.cursor += 1
        run.finished = run.cursor == len(run.sequence)
        if run.finished and run.mode != "practice":
            xp += 50
            run.result.update(previous=before)
            run.result.setdefault("kind", "Guided responses")
        p.xp += xp
        p.save()
        attempt = Attempt.objects.create(
            analytics_version=analytics_version,
            **owned(user),
            run=run,
            position=run.cursor - 1,
            skill=skill,
            topic=q["topic"],
            level=q["level"],
            item=q["item"],
            prompt=q["prompt"],
            answer=answer,
            feedback=fb,
            score=score,
            assisted=assisted,
            xp=xp,
            snapshot=p.scores,
        )
        run.current = {} if run.finished else choose(run, p)
        run.save()
        return dict(
            run=public(run),
            feedback=dict(
                **fb,
                score=score,
                xp=xp,
                id=attempt.id,
                assisted=assisted,
                skill=skill,
                topic=q["topic"],
            ),
        )
