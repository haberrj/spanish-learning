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


def schema(request):
    """Expose the versioned session API with stable operation names and wire types."""
    paths = {}
    required = {
        "login": "username password",
        "language": "language",
        "submit": "answer position id",
        "account/register": "username email password",
        "account/forgot": "email",
        "account/verify": "token password",
        "account/reset": "token password",
        "do/import": "deck tsv",
        "do/sync": "events",
        "do/complete": "revision index answer",
        "do/accept": "id consent",
        "do/save": "approved band title objective units rights",
        "live": "id message",
        "transcribe": "file",
        "pronunciation": "file reference",
        "speech": "text",
        "local-speech": "text",
    }
    reads = [
        "state",
        "export",
        "metrics",
        "summary",
        *["area/" + k for k in ("classes", "training", "help", "moderation")],
    ]
    actions = set(
        "login logout preferences password note rate language start cancel submit chat clear-chats speech local-speech transcribe live pronunciation account/register account/verify account/forgot account/reset".split()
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
                                "type": "string" if endpoint == "live" else "object"
                            }
                        }
                    },
                },
                "400": {"description": "Validation failed"},
                "403": {"description": "Permission denied or invalid CSRF token"},
                "429": {"description": "Rate limited"},
            },
        }
        if endpoint in ("state", "login") or endpoint.startswith("account/"):
            operation["security"] = []
        if method == "post":
            fields = required.get(endpoint, "").split()
            props = {
                k: {
                    "type": "integer"
                    if k in ("position", "index", "band")
                    else "boolean"
                    if k in ("approved", "consent")
                    else "string"
                }
                for k in fields
            }
            for k in ("events", "units"):
                if k in fields:
                    props[k] = {"type": "array", "items": {"type": "object"}}
            if "file" in fields:
                props["file"] = {"type": "string", "format": "binary"}
            if endpoint == "live":
                props["id"] = {"type": "integer"}
            shape = {"type": "object", "properties": props}
            if fields:
                shape["required"] = fields
            content = "multipart/form-data" if "file" in fields else "application/json"
            operation["requestBody"] = {
                "required": True,
                "content": {content: {"schema": shape}},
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
