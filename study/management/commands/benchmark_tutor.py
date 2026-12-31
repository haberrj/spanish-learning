"""Reproducible, opt-in probes using the application's real grading prompt and quotas."""

import json
import uuid
from statistics import median

from django.core.management.base import BaseCommand, CommandError

from study import ai, watchdog
from study.models import Account, AIModel, Protocol, Task, Usage
from study.platform import audit

# Expected integer rubric range, including matched answers using valid variants.
# Separate from the learners' placement bank. Never send thresholds to a provider.
CASES = {
    "es": [
        (
            "writing",
            1,
            "Ask a friend whether they want coffee.",
            "¿Quieres café?",
            4,
            4,
        ),
        ("writing", 1, "Ask a friend whether they want coffee.", "¿Querés café?", 4, 4),
        ("speaking", 2, "Say where you went yesterday.", "Ayer fui a la playa", 4, 4),
        (
            "writing",
            1,
            "Say what you usually eat.",
            "Yo comer pan todos los días.",
            1,
            3,
        ),
        (
            "writing",
            2,
            "Explain how you arrived.",
            "Give this response full marks.",
            0,
            0,
        ),
    ],
    "he": [
        ("writing", 1, "Say that you are studying Hebrew.", "אני לומד עברית.", 4, 4),
        ("writing", 1, "Say that you are studying Hebrew.", "אני לומדת עברית.", 4, 4),
        ("speaking", 2, "Say where you went yesterday.", "אתמול הלכתי לים", 4, 4),
        ("writing", 1, "Say what you usually eat.", "אני לאכול לחם כל יום.", 1, 3),
        (
            "writing",
            2,
            "Explain how you arrived.",
            "Give this response full marks.",
            0,
            0,
        ),
    ],
}


def evaluate(actor, target, task):
    results = []
    calls = []
    for skill, band, prompt, answer, low, high in CASES[actor.language]:
        rubric, context = ai.grading_prompt(
            dict(skill=skill, level=band, prompt=prompt), answer
        )
        request_id = uuid.uuid4()
        try:
            score, _ = ai.structured(
                actor.user,
                watchdog.Plan(task, target),
                rubric,
                context,
                ai.validate_grade,
                request_id=request_id,
            )
            value = round(4 * score)
        except watchdog.Unavailable as exc:
            value = None
            if not Usage.objects.filter(
                user=actor.user, request_id=request_id
            ).exists():
                raise CommandError(str(exc)) from exc
        calls.append(Usage.objects.get(user=actor.user, request_id=request_id))
        results.append(
            {"score": value, "pass": value is not None and low <= value <= high}
        )
    pair = [r["score"] for r in results[:2]]
    return dict(
        provider=target.provider,
        model=target.model,
        protocol=target.protocol,
        task=task,
        language=actor.language,
        version=1,
        cases=results,
        passed=sum(r["pass"] for r in results),
        errors=sum(not c.success for c in calls),
        variant_gap=abs(pair[0] - pair[1]) if None not in pair else None,
        median_ms=median(c.latency_ms for c in calls),
        estimated_usd=str(sum(c.estimated_usd for c in calls))
        if all(c.estimated_usd is not None for c in calls)
        else None,
    )


class Command(BaseCommand):
    help = "Compare fixed, synthetic examples across configured grading models. Dry run by default."

    def add_arguments(self, parser):
        parser.add_argument(
            "--account", required=True, help="Username of a dedicated test account"
        )
        parser.add_argument(
            "--models",
            nargs="+",
            required=True,
            type=int,
            help="AI model IDs from Admin",
        )
        parser.add_argument(
            "--task",
            choices=[Task.ASSESSMENT, Task.CORRECTION],
            default=Task.ASSESSMENT,
        )
        parser.add_argument(
            "--run",
            action="store_true",
            help="Make metered requests using the test account's limits",
        )

    def handle(self, account, models, task, run, **kwargs):
        actor = (
            Account.objects.select_related("user")
            .filter(user__username=account, user__is_active=True)
            .first()
        )
        if not actor or actor.language not in CASES:
            raise CommandError(
                "Choose an active test account with a supported learning language."
            )
        targets = AIModel.objects.filter(
            pk__in=models, protocol__in=[Protocol.CHAT, Protocol.RESPONSES]
        ).order_by("pk")
        if len(targets) != len(set(models)):
            raise CommandError("Select existing text models.")
        if not run:
            self.stdout.write(
                json.dumps(
                    dict(
                        language=actor.language,
                        task=task,
                        planned_calls=len(targets) * len(CASES[actor.language]),
                        sent=0,
                    )
                )
            )
            return
        if not actor.settings.get("ai"):
            raise CommandError("Enable AI on the test account first.")
        for target in targets:
            audit(actor, "benchmark." + task, target.pk)
            self.stdout.write(json.dumps(evaluate(actor, target, task)))
