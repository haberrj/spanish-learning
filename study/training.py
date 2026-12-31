import hashlib
from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404 as get
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Card, SyncEvent
from .platform import number, string, uid

VERBS = {
    "hablar": [
        "hablo hablas habla hablamos habláis hablan",
        "hablé hablaste habló hablamos hablasteis hablaron",
        "hablaba hablabas hablaba hablábamos hablabais hablaban",
    ],
    "comer": [
        "como comes come comemos coméis comen",
        "comí comiste comió comimos comisteis comieron",
        "comía comías comía comíamos comíais comían",
    ],
    "vivir": [
        "vivo vives vive vivimos vivís viven",
        "viví viviste vivió vivimos vivisteis vivieron",
        "vivía vivías vivía vivíamos vivíais vivían",
    ],
    "ser": [
        "soy eres es somos sois son",
        "fui fuiste fue fuimos fuisteis fueron",
        "era eras era éramos erais eran",
    ],
    "ir": [
        "voy vas va vamos vais van",
        "fui fuiste fue fuimos fuisteis fueron",
        "iba ibas iba íbamos ibais iban",
    ],
    "tener": [
        "tengo tienes tiene tenemos tenéis tienen",
        "tuve tuviste tuvo tuvimos tuvisteis tuvieron",
        "tenía tenías tenía teníamos teníais tenían",
    ],
    "estar": [
        "estoy estás está estamos estáis están",
        "estuve estuviste estuvo estuvimos estuvisteis estuvieron",
        "estaba estabas estaba estábamos estabais estaban",
    ],
    "hacer": [
        "hago haces hace hacemos hacéis hacen",
        "hice hiciste hizo hicimos hicisteis hicieron",
        "hacía hacías hacía hacíamos hacíais hacían",
    ],
    "poder": [
        "puedo puedes puede podemos podéis pueden",
        "pude pudiste pudo pudimos pudisteis pudieron",
        "podía podías podía podíamos podíais podían",
    ],
    "decir": [
        "digo dices dice decimos decís dicen",
        "dije dijiste dijo dijimos dijisteis dijeron",
        "decía decías decía decíamos decíais decían",
    ],
    "seguir": [
        "sigo sigues sigue seguimos seguís siguen",
        "seguí seguiste siguió seguimos seguisteis siguieron",
        "seguía seguías seguía seguíamos seguíais seguían",
    ],
    "andar": [
        "ando andas anda andamos andáis andan",
        "anduve anduviste anduvo anduvimos anduvisteis anduvieron",
        "andaba andabas andaba andábamos andabais andaban",
    ],
    "querer": [
        "quiero quieres quiere queremos queréis quieren",
        "quise quisiste quiso quisimos quisisteis quisieron",
        "quería querías quería queríamos queríais querían",
    ],
    "venir": [
        "vengo vienes viene venimos venís vienen",
        "vine viniste vino vinimos vinisteis vinieron",
        "venía venías venía veníamos veníais venían",
    ],
    "poner": [
        "pongo pones pone ponemos ponéis ponen",
        "puse pusiste puso pusimos pusisteis pusieron",
        "ponía ponías ponía poníamos poníais ponían",
    ],
    "saber": [
        "sé sabes sabe sabemos sabéis saben",
        "supe supiste supo supimos supisteis supieron",
        "sabía sabías sabía sabíamos sabíais sabían",
    ],
}

# Keep the original three paradigms in order for existing clients.
_FUTURE_STEMS = {
    "tener": "tendr",
    "hacer": "har",
    "poder": "podr",
    "decir": "dir",
    "querer": "querr",
    "venir": "vendr",
    "poner": "pondr",
    "saber": "sabr",
}
for verb, forms in VERBS.items():
    stem = _FUTURE_STEMS.get(verb, verb)
    for endings in ("é ás á emos éis án", "ía ías ía íamos íais ían"):
        forms.append(" ".join(stem + ending for ending in endings.split()))


def cards(a):
    return Card.objects.filter(account=a, language=a.language).order_by("due", "id")


@transaction.atomic
def act(a, op, d):
    if op == "import":
        deck = string(d, "deck", 80)
        rows = string(d, "tsv", 200000).splitlines()
        if len(rows) > 500 or cards(a).count() + len(rows) > 5000:
            raise ValidationError(
                "Import up to 500 cards at once and 5,000 per language."
            )
        added = 0
        for line in rows:
            if not line.strip() or line.startswith("#"):
                continue
            fields = [v.strip() for v in line.split("\t")]
            if len(fields) != 2 or not all(
                1 <= len(v) <= 800 and "\0" not in v for v in fields
            ):
                raise ValidationError(
                    "Use two tab-separated plain text fields per line."
                )
            fingerprint = hashlib.sha256(str((deck, fields)).encode()).hexdigest()
            added += Card.objects.get_or_create(
                account=a,
                language=a.language,
                fingerprint=fingerprint,
                defaults=dict(
                    deck=deck, front=fields[0], back=fields[1], due=timezone.now()
                ),
            )[1]
        return dict(added=added)
    if op == "remove-card":
        get(cards(a), pk=uid(d)).delete()
        return {}
    if op == "sync":
        rows = d.get("events")
        if (
            not isinstance(rows, list)
            or len(rows) > 500
            or not all(isinstance(e, dict) for e in rows)
        ):
            raise ValidationError("Invalid review batch.")
        conflicts = []
        for event in rows:
            token = uid(event, "token")
            if SyncEvent.objects.filter(account=a, token=token).exists():
                continue
            c = cards(a).select_for_update().filter(pk=uid(event)).first()
            if not c or c.version != number(event, "version", 0, 10**9):
                conflicts.append(event["token"])
                continue
            if not SyncEvent.objects.get_or_create(account=a, token=token)[1]:
                continue
            grade = number(event, "grade", 0, 3)
            c.interval = (
                0
                if grade == 0
                else max(1, round(max(c.interval, 1) * [0, 1.2, 2, 3][grade]))
            )
            c.interval = min(365, c.interval)
            c.due = timezone.now() + timedelta(
                days=c.interval, minutes=0 if grade else 10
            )
            c.version += 1
            c.save()
        return dict(conflicts=conflicts)
    raise ValidationError("Unknown operation.")
