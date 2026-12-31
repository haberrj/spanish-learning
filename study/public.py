from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render

from . import api, classroom, payments


def about(request):
    return render(
        request,
        "about.html",
        dict(
            operator=settings.OPERATOR,
            contact=settings.CONTACT,
            providers=settings.PROVIDER_NOTICE,
            terms=settings.TERMS,
            merchant=settings.MERCHANT,
        ),
    )


# Required fields come first. Prefix optional fields with a question mark.
# An omitted type means plain text. Resource IDs are UUIDs except legacy IDs.
REQUESTS = {
    "login": "username password ?otp",
    "password": "current password",
    "cookies": "version:int analytics:bool ads:bool",
    "language": "language",
    "preferences": "?dialect ?goal ?fixed:int ?daily:int ?target:int ?starting:int ?speed:number ?offsets:object ?mode ?style ?interests ?avoid ?corrections ?explanation ?memory:bool",
    "note": "?id:int ?text ?kind ?delete:bool",
    "rate": "id:int rating",
    "start": "?mode ?skill ?topic ?prompt ?generate:bool ?open:bool ?direction ?rank:int",
    "submit": "answer position:int id:uuid ?voice:bool ?assisted:bool",
    "cancel": "id:uuid",
    "chat": "?id:int ?topic ?message ?voice:bool ?mode ?temporary:bool ?story:int ?delete:bool",
    "account/register": "username email password",
    "account/forgot": "email",
    "account/verify": "token password",
    "account/reset": "token password ?otp",
    "do/import": "deck tsv",
    "do/sync": "events:reviews",
    "do/remove-card": "id:uuid",
    "do/budget": "?value",
    "do/confirm-mfa": "otp",
    "do/setup-mfa": "current",
    "do/disable-mfa": "current otp",
    "do/revoke-sessions": "current ?otp",
    "do/erase": "current confirm ?otp",
    "do/privacy": "?ai:bool ?audio:bool ?streaks:bool ?reminders:bool ?weekly:bool",
    "do/quality": "id:int value:int",
    "do/idea": "text",
    "do/support": "text",
    "do/resolve": "id:uuid reply",
    "do/vote": "id:uuid ?remove:bool",
    "do/school": "name seats:int",
    "do/room": "school:uuid title ?teacher",
    "do/invite": "room:uuid student",
    "do/accept": "id:uuid consent:bool",
    "do/revoke": "id:uuid",
    "do/bio": "bio",
    "do/draft": "topic band:int rights:bool",
    "do/save": "approved:bool band:int title objective units:exercises rights ?id:uuid",
    "do/assign": "revision:uuid ?id:uuid ?room:uuid",
    "do/feedback": "id:uuid text",
    "do/publish": "id:uuid price:int ?currency ?private:bool",
    "do/moderate": "id:uuid kind approve:bool",
    "do/enroll": "id:uuid",
    "do/complete": "revision:uuid index:int answer ?assignment:uuid",
    "do/review": "id:uuid stars:int text",
    "do/report": "id:uuid text",
    "do/appeal": "id:uuid text",
    "do/slot": "room:uuid start:datetime minutes:int ?premium:bool",
    "do/book": "id:uuid",
    "do/cancel": "id:uuid",
    "do/join": "id:uuid",
    "do/checkout": "?id:uuid ?version:int ?price:int ?currency ?referral:uuid",
    "do/refund": "id:uuid",
    "live": "id:int message",
    "transcribe": "file:binary",
    "pronunciation": "file:binary reference",
    "speech": "text",
    "local-speech": "text",
}

SUMMARY = "active:count previous:count returning:count retention:estimate sales:list subscriptions:list worker:bool jobs_failed:int ai:object"
RESPONSES = {
    "state": "name:name cookies:object ?language ?languages:object ?account:object ?capabilities:object ?xp:int ?scores:object ?level:estimate ?prefs:object ?history:list ?chats:list ?topics:list ?transcribe:bool ?speech:bool",
    "cookies": "version:int advertising:bool choice:object saved:bool",
    "summary": SUMMARY,
    "metrics": SUMMARY
    + " cohorts:list progression:list skills:list completion:list providers:list routes:list mail:list pending:int conversion:estimate churned:count reliability:estimate",
    "area/training": "cards:list verbs:object phrases:object",
    "area/classes": "schools:list rooms:list students:list memberships:list assignments:list courses:list catalog:list enrolled:list slots:list orders:list",
    "area/help": "announcements:list cases:list ideas:list",
    "area/moderation": "listings:list reviews:list orders:list",
    "export": "account:object tracks:list conversations:list progress:list cards:list classes:list invoices:list orders:list",
    "login": "ok:bool",
    "start": "id:uuid mode position:int total:int current:object finished:bool result:object",
    "submit": "run:object feedback:object",
    "speech": "audio:base64",
    "local-speech": "audio:base64",
    "pronunciation": "fluency:int prosody:count observations:object practice:list dialect",
    "transcribe": "text",
    "do/sync": "conflicts:ids",
    "do/import": "added:int",
    "do/setup-mfa": "secret",
    "do/draft": "title objective band:int units:exercises",
    **{"do/" + op: "url" for op in payments.ACTIONS | {"join"}},
    **{
        "do/" + op: "id:uuid"
        for op in classroom.ACTIONS - {"draft", "join"} | {"idea", "support"}
    },
}


def shape(fields):
    types = {
        "bool": {"type": "boolean"},
        "int": {"type": "integer"},
        "uuid": {"type": "string", "format": "uuid"},
        "binary": {"type": "string", "format": "binary"},
        "base64": {"type": "string", "contentEncoding": "base64"},
        "datetime": {"type": "string", "format": "date-time"},
        "estimate": {"type": ["number", "null"]},
        "count": {"type": ["integer", "null"]},
        "name": {"type": ["string", "null"]},
        "list": {"type": "array", "items": {"type": "object"}},
        "ids": {"type": "array", "items": {"type": "string", "format": "uuid"}},
    }
    fields_map = {}
    required = []
    for token in fields.split():
        name, _, kind = token.lstrip("?").partition(":")
        if not token.startswith("?"):
            required.append(name)
        if kind == "reviews":
            prop = {
                "type": "array",
                "maxItems": 500,
                "items": shape("token:uuid id:uuid version:int grade:int"),
            }
        elif kind == "exercises":
            prop = {
                "type": "array",
                "minItems": 1,
                "maxItems": 40,
                "items": shape("week:int text question answer ?audio"),
            }
        else:
            prop = types.get(kind, {"type": kind or "string"})
        fields_map[name] = prop
    result = {"type": "object", "properties": fields_map}
    if required:
        result["required"] = required
    return result


def schema(request):
    """Expose the versioned session API with stable operation names and wire types."""
    paths = {}
    reads = [
        "state",
        "export",
        "metrics",
        "summary",
        *["area/" + k for k in ("classes", "training", "help", "moderation")],
    ]
    actions = set(
        "cookies login logout preferences password note rate language start cancel submit chat clear-chats speech local-speech transcribe live pronunciation account/register account/verify account/forgot account/reset".split()
    )
    actions.update(
        "do/" + x
        for x in api.TRAINING
        | api.SECURITY
        | api.SUPPORT
        | classroom.ACTIONS
        | payments.ACTIONS
    )
    for endpoint in sorted(actions | set(reads)):
        method = "get" if endpoint in reads else "post"
        mime = "application/x-ndjson" if endpoint == "live" else "application/json"
        operation = {
            "operationId": endpoint.replace("/", "_").replace("-", "_"),
            "responses": {
                "200": {
                    "description": "Successful operation",
                    "content": {
                        mime: {
                            "schema": {
                                "type": "string",
                                "description": "One JSON event per line with delta, chat or error.",
                            }
                            if endpoint == "live"
                            else shape(RESPONSES.get(endpoint, ""))
                        }
                    },
                },
                "400": {"description": "Validation failed"},
                "403": {"description": "Permission denied or invalid CSRF token"},
                "429": {"description": "Rate limited"},
            },
        }
        if endpoint in ("state", "login", "cookies") or endpoint.startswith("account/"):
            operation["security"] = []
        if endpoint in ("metrics", "summary"):
            operation["parameters"] = [
                dict(
                    name=name,
                    required=False,
                    schema={"type": "string", "format": "date"}
                    if name != "language"
                    else {"type": "string"},
                    **{"in": "query"},
                )
                for name in ("from", "to", "language")
            ]
        if method == "post":
            request_schema = shape(REQUESTS.get(endpoint, ""))
            if endpoint == "do/assign":
                request_schema["oneOf"] = [{"required": ["id"]}, {"required": ["room"]}]
            content = (
                "multipart/form-data"
                if "file" in request_schema["properties"]
                else "application/json"
            )
            operation["requestBody"] = {
                "required": True,
                "content": {content: {"schema": request_schema}},
            }
            operation["parameters"] = [
                {
                    "in": "header",
                    "name": "X-CSRFToken",
                    "required": True,
                    "schema": {"type": "string"},
                }
            ]
        paths["/api/v1/" + endpoint] = {method: operation}
    return JsonResponse(
        {
            "openapi": "3.1.0",
            "info": {"title": "Rumbo web API", "version": "1.0.0"},
            "paths": paths,
            "security": [{"session": []}],
            "components": {
                "securitySchemes": {
                    "session": {"type": "apiKey", "in": "cookie", "name": "sessionid"}
                }
            },
        }
    )
