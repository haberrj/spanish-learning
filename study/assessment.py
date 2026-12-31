"""Held-out forms. Do not send answers or the source bank to a browser."""

import random
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from django.utils import timezone

from .models import Attempt
from .packs import language, owned

# parallel forms vary both the fact being tested and the referents
FORMS = {
    "es": [
        (
            "Hola, soy {a}.",
            "¿Quién habla?",
            "{a}",
            "Hola, ___ {a}.",
            "soy",
            "Introduce yourself as {a}.",
        ),
        (
            "{a} vive en {x}. {b} vive en {y}.",
            "¿Dónde vive {a}?",
            "{x}",
            "{a} ___ en {x}. (vivir)",
            "vive",
            "Describe where {a} lives and name a nearby place in {x}.",
        ),
        (
            "Ayer {a} llegó a {x}. Mañana va a visitar {y}.",
            "¿Dónde estuvo {a} ayer?",
            "{x}",
            "Ayer {a} ___ a {x}. (llegar)",
            "llegó",
            "Tell {b} about a trip to {x} yesterday.",
        ),
        (
            "Mientras {b} esperaba en {y}, {a} perdió el tren a {x}.",
            "¿Adónde iba {a}?",
            "{x}",
            "Cuando llegó {a}, {b} ya ___ allí. (estar, imperfect)",
            "estaba",
            "Explain to {b} why you missed the train to {x}.",
        ),
        (
            "Aunque {a} prefiere {y}, insiste en que la sede sea {x} por sus conexiones.",
            "¿Qué sede recomienda {a}?",
            "{x}",
            "{a} insiste en que la sede ___ {x}. (ser)",
            "sea",
            "Defend choosing {x} to {b}, conceding an advantage of {y}.",
        ),
        (
            "De no haber mediado {b}, la cumbre se habría celebrado en {y} y no en {x}.",
            "¿Dónde se celebró la cumbre?",
            "{x}",
            "Si {b} no ___ mediado, la sede habría sido {y}. (haber)",
            "hubiera/hubiese",
            "Evaluate how mediation by {b} could have changed the outcome in {x}.",
        ),
        (
            "De {y}, tan elogiada en el folleto, {a} solo recuerda el atasco. «Afortunadamente nos quedaba {x}», concluye con alivio.",
            "¿Qué ciudad salvó el viaje según {a}?",
            "{x}",
            "De no ___ por {x}, habría sido un fiasco. (ser)",
            "ser",
            "Write or say an ironic appraisal of the contrast between the promotion of {y} and the relief of arriving in {x}.",
        ),
    ],
    "he": [
        (
            "שלום, אני {a}.",
            "מי מדבר?",
            "{a}",
            "___, אני {a}. (hello)",
            "שלום",
            "Introduce yourself as {a}.",
        ),
        (
            "הבית של {a} בעיר {x}. הבית של {b} בעיר {y}.",
            "איפה הבית של {a}?",
            "{x}",
            "הבית ___ {a}. (of)",
            "של",
            "Describe the house of {a} in {x}.",
        ),
        (
            "אתמול ביקרנו בעיר {x}. מחר נבקר בעיר {y}.",
            "איפה היינו אתמול?",
            "{x}",
            "אתמול ___ בעיר {x}. (we visited)",
            "ביקרנו",
            "Tell {b} about yesterday in {x}.",
        ),
        (
            "רצינו לנסוע לעיר {y}, אבל בסוף הגענו לעיר {x}.",
            "לאן הגענו?",
            "{x}",
            "בסוף ___ לעיר {x}. (we arrived)",
            "הגענו",
            "Explain to {b} how you ended up in {x}.",
        ),
        (
            "למרות ההעדפה לעיר {y}, הוחלט לקיים את הכנס בעיר {x}.",
            "איפה יתקיים הכנס?",
            "{x}",
            "___ ההעדפה, הוחלט אחרת. (despite)",
            "למרות/חרף",
            "Justify holding a conference in {x} instead of {y}.",
        ),
        (
            "לולא התערבות הוועדה היינו עוברים לעיר {y}, אך נותרנו בעיר {x}.",
            "איפה נשארנו?",
            "{x}",
            "לולא הוועדה ___ עוברים. (we would)",
            "היינו",
            "Discuss what could have changed the decision to stay in {x}.",
        ),
        (
            "טוב שהספקנו לבקר בעיר {x}, כי בעיר {y} זכינו, למרבה האירוניה, לראות רק את שדה התעופה.",
            "איזו עיר ראינו מעבר לשדה התעופה?",
            "{x}",
            "למרבה ___, לא ראינו דבר. (irony)",
            "האירוניה",
            "Contrast the visits to {x} and {y} using understated irony.",
        ),
    ],
}
POOLS = {
    "es": (
        "Luz Leo Sol Mar Luis Ana Juan Eva Nora Omar Dani Sara",
        "Lima Bogotá Quito Puebla Ponce Madrid Rosario Caracas Cali Sevilla Córdoba Mérida",
    ),
    "he": (
        "דן רון טל גיל אורי נועה רות עדי חן רוני אלי שיר",
        "חיפה עכו יפו אילת צפת נתניה רמלה לוד טבריה ירושלים אשדוד חולון",
    ),
}

BANK = {lang: [[row] for row in rows] for lang, rows in FORMS.items()}
for line in (Path(__file__).parent / "data" / "exam_es.txt").read_text().splitlines():
    if line and not line.startswith("#"):
        level, *row = line.split("|")
        BANK["es"][int(level)].append(row)


def draw(user, skill, band, production):
    lang = language(user)
    names, cities = [s.split() for s in POOLS[lang]]
    used = list(
        Attempt.objects.filter(
            **owned(user),
            skill=skill,
            created__gte=timezone.now() - timedelta(days=30),
            run__isnull=False,
        )
        .exclude(run__mode="practice")
        .order_by("-created")
        .values_list("item", flat=True)
    )
    forms = list(enumerate(BANK[lang][band]))
    random.shuffle(forms)
    prefix = f"exam-{lang}-{band}-"
    # Prefer a new task family over superficial changes to a name or city.
    forms.sort(
        key=lambda pair: sum(k.startswith(prefix + str(pair[0]) + "-") for k in used)
    )
    for variant, form in forms:
        for _ in range(12):
            a, b, c = random.sample(names, 3)
            x, y, z = random.sample(cities, 3)
            text, prompt, answer, gap, solutions, task = [
                v.format(a=a, b=b, x=x, y=y) for v in form
            ]
            material = (
                text + prompt
                if skill in ("reading", "listening")
                else task
                if production
                else gap
            )
            key = f"{prefix}{variant}-" + sha256(material.encode()).hexdigest()[:20]
            if key not in used:
                break
        if key not in used:
            break
    result = dict(item=key, skill=skill, topic="Assessment", level=band)
    if skill in ("reading", "listening"):
        result.update(
            passage=text,
            prompt=prompt,
            answers=[answer],
            tip=text,
            choices=random.sample([answer, b, c] if band == 0 else [answer, y, z], 3),
        )
    elif production:
        result.update(prompt=task, open=True)
    else:
        result.update(
            prompt=gap,
            answers=solutions.split("/"),
            tip=" · ".join(solutions.split("/")),
        )
    return result
