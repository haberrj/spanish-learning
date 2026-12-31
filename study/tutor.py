import random
import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from . import ai, watchdog
from .content import BANDS
from .learning import clamp, difficulty, observe, prefs
from .models import Attempt, Conversation, Mastery, Note, Profile, Story, Task
from .packs import account, owned

TOPICS = {
    "Travel": "Imagina que llegas a Lima con un día libre. El hotel te ofrece una bici o un boleto de tren. ¿Qué eliges?",
    "Food": "Imagina una cena en la que cada invitado trae un plato de su infancia. Yo empezaría con una sopa. ¿Y tú?",
    "Sport": "Imagina que tu amigo juega al golf por primera vez y consigue un hoyo en uno. ¿Qué le dices?",
    "Technology": "Imagina un teléfono que solo funciona una hora al día. Yo guardaría diez minutos para escuchar música. ¿Qué harías tú?",
    "Music": "Una canción puede cambiar el ambiente de una fiesta. ¿Qué pondrías para que todos bailen?",
    "Daily life": "Hoy vamos a imaginar un domingo sin internet. Yo saldría a caminar por el barrio. ¿Qué plan te gustaría?",
    "Work": "Imagina que mañana puedes trabajar desde cualquier lugar del mundo. ¿Qué lugar escogerías?",
    "Nature": "Un pueblo quiere convertir un estacionamiento en un bosque. ¿Cómo convencerías a los vecinos?",
}
MODES = ("Natural", "Lead", "Follow", "Roleplay", "Debate", "Story", "News", "Targeted")


def change(message):
    for name, pattern in (
        ("slower", r"slower|more slowly|más (despacio|lento)|too fast|muy rápido"),
        ("faster", r"faster|más rápido|too slow"),
        (
            "easier",
            r"too (hard|difficult|challenging)|simpler|easier|demasiado (difícil|complicado)|muy difícil|más fácil",
        ),
        (
            "harder",
            r"too easy|more challenging|harder|demasiado fácil|muy fácil|más difícil",
        ),
        ("same", r"just right|está perfecto"),
    ):
        if re.search(pattern, message.casefold()):
            return name
    return ""


def stories():
    now = timezone.now()
    return Story.objects.filter(
        published__range=(now - timedelta(days=7), now), url__startswith="https://"
    ).order_by("-published")


def new_chat(p, data):
    cfg = prefs(p)
    mode = data.get("mode", "Natural")
    if mode not in MODES:
        raise ValidationError("Unknown conversation mode.")
    context = {
        "level": difficulty(p, "speaking"),
        "speed": cfg["speed"],
        "temporary": data.get("temporary") is True,
    }
    topic = str(data.get("topic", "")).strip()[:240]
    if mode == "News" and not data.get("story"):
        raise ValidationError("Select a story.")
    if mode == "News":
        story = stories().filter(pk=data.get("story")).first()
        if not story:
            raise ValidationError("Pick a recent headline.")
        topic = story.title
        context["story"] = dict(
            url=story.url,
            title=story.title,
            date=story.published.isoformat(),
            summary=story.summary[:900],
        )
    if not topic:
        pool = list(TOPICS) + [
            s.strip()[:120] for s in cfg["interests"].split(",") if s.strip()
        ]
        recent = list(
            Conversation.objects.filter(**owned(p.user), temporary=False)
            .order_by("-created")
            .values_list("topic", flat=True)[:4]
        )
        avoid = [a.strip().casefold() for a in cfg["avoid"].split(",") if a.strip()]
        topic = random.choice(
            [
                s
                for s in pool
                if s not in recent and not any(a in s.casefold() for a in avoid)
            ]
            or ["Un día libre"]
        )
    if mode == "Targeted":
        context["focus"] = (
            Mastery.objects.filter(**owned(p.user))
            .order_by("strength")
            .values_list("topic", flat=True)
            .first()
            or "Past events"
        )
    chat = Conversation(
        **owned(p.user),
        temporary=context["temporary"],
        topic=topic,
        mode=mode,
        context=context,
    )
    return respond(p, chat, "")


def respond(p, chat, message, voice=False, streamed=None, *, analytics_version=0):
    cfg = prefs(p)
    if len(chat.turns) > 120:
        raise ValidationError("Start a fresh conversation to continue.")
    action = change(message)
    plans = watchdog.routes()
    if not account(p.user).settings.get("ai"):
        plans = {k: watchdog.Plan(k, None) for k in plans}
    original_len = len(chat.turns)
    result = {}
    if streamed:
        reply = streamed
    elif action:
        reply = {
            "easier": "Claro. Vamos a usar frases más cortas.",
            "harder": "De acuerdo. Subamos un poco el nivel.",
            "slower": "Claro, voy a hablar más despacio.",
            "faster": "Bien, voy a hablar más rápido.",
            "same": "¡Perfecto! Seguimos así.",
        }[action]
    elif not message and chat.mode == "Follow":
        reply = "¡Hola! Tú eliges el tema. ¿Qué tienes en mente?"
    elif plans[Task.CONVERSATION].primary:
        result = ai.conversation_reply(
            p.user,
            chat,
            message,
            cfg,
            BANDS[chat.context["level"]],
            plans,
        )
        reply = result["reply"]
        action = (
            result["adjust"]
            if result["adjust"] in ("easier", "harder", "same", "slower", "faster")
            else ""
        )
    elif not message:
        reply = TOPICS.get(chat.topic, "Hablemos de «" + chat.topic + "». ¿Qué opinas?")
    else:
        prompts = [
            "¿Por qué? Cuéntame un poco más.",
            "Imagina lo contrario. ¿Qué cambiaría?",
            "Intenta explicarlo en pasado. ¿Qué pasó ayer?",
            "Ahora resume tu idea en una frase.",
        ]
        reply = prompts[(len(chat.turns) // 2) % len(prompts)]
    if p.language == "he" and not result and not streamed:
        reply = (
            "בסדר, נמשיך."
            if action
            else (
                "שלום! על מה נדבר היום?"
                if not message
                else ["מה קרה אחר כך?", "למה?", "מה נעשה מחר?"][
                    len(chat.turns) // 2 % 3
                ]
            )
        )
    if message and not action and not streamed:
        ai.enrich(
            p.user,
            message,
            cfg,
            BANDS[chat.context["level"]],
            chat.context["temporary"],
            plans,
            result,
        )
    if action in ("easier", "harder"):
        chat.context["level"] = clamp(
            chat.context["level"] + (1 if action == "harder" else -1)
        )
    if action in ("slower", "faster"):
        chat.context["speed"] = round(
            clamp(
                chat.context["speed"] + (0.15 if action == "faster" else -0.15),
                0.5,
                1.4,
            ),
            2,
        )
    if message:
        chat.turns.append(dict(role="user", text=message, voice=voice))
    chat.turns.append(
        dict(
            role="tutor",
            text=reply,
            correction=result.get("correction", "")
            if cfg["corrections"] != "Off"
            else "",
            action=action,
            skipped=result.get("skipped", []),
        )
    )
    with transaction.atomic():
        p = Profile.objects.select_for_update().get(pk=p.pk)
        if chat.pk:
            existing = (
                Conversation.objects.select_for_update()
                .filter(pk=chat.pk, user=p.user)
                .first()
            )
            if not existing or len(existing.turns) != original_len:
                raise ValidationError("Conversation has changed. Open it again.")
        if not chat.context["temporary"]:
            if message and not action:
                skill = "speaking" if voice else "writing"
                pattern = (
                    result.get("pattern", "")[:100] if result.get("correction") else ""
                )
                if pattern and cfg["corrections"] != "Off":
                    observe(p.user, skill, pattern, 0.35)
                Attempt.objects.create(
                    analytics_version=analytics_version,
                    **owned(p.user),
                    skill=skill,
                    topic=pattern or "Conversation",
                    item="conversation",
                    level=chat.context["level"],
                    # Avoid a second copy of the conversation when a learner clears history.
                    prompt="Conversation practice",
                    answer="Spoken reply" if voice else "Written reply",
                    feedback={
                        "explanation": "Open the saved conversation to review your feedback."
                    },
                    xp=5,
                    snapshot=p.scores,
                )
                p.xp += 5
                p.save()
            if cfg["memory"] and message and result.get("memory"):
                if not any(
                    n.text == result["memory"]
                    for n in Note.objects.filter(**owned(p.user), kind="memory")
                ):
                    Note.objects.create(
                        **owned(p.user),
                        kind="memory",
                        text=result["memory"],
                        source="tutor",
                        confirmed=False,
                    )
        chat.save()
    return chat
