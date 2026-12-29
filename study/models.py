import uuid

from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    preferences = models.JSONField(default=dict, blank=True)
    daily_limit = models.PositiveIntegerField(default=80)
    scores = models.JSONField(default=dict, blank=True)
    xp = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.user.username


class Owned(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Note(Owned):
    # The tutor only receives confirmed memories with the profile switch enabled.
    kind = models.CharField(max_length=20)
    text = models.CharField(max_length=600)
    confirmed = models.BooleanField(default=True)
    source = models.CharField(max_length=30, default="manual")
    updated = models.DateTimeField(auto_now=True)


class Run(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mode = models.CharField(max_length=20)
    sequence = models.JSONField()
    cursor = models.PositiveSmallIntegerField(default=0)
    estimates = models.JSONField(default=dict)
    current = models.JSONField(default=dict)
    finished = models.BooleanField(default=False)
    cancelled = models.BooleanField(default=False)
    result = models.JSONField(default=dict)


class Attempt(Owned):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, null=True)
    position = models.PositiveSmallIntegerField(default=0)
    skill = models.CharField(max_length=20)
    topic = models.CharField(max_length=100)
    item = models.CharField(max_length=80)
    level = models.PositiveSmallIntegerField()
    prompt = models.TextField()
    answer = models.TextField()
    feedback = models.JSONField(default=dict)
    score = models.FloatField(null=True)
    assisted = models.BooleanField(default=False)
    xp = models.PositiveSmallIntegerField()
    rating = models.CharField(max_length=12, blank=True)
    snapshot = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["run", "position"], name="one_submission")
        ]
        indexes = [models.Index(fields=["user", "created"])]


class Mastery(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    skill = models.CharField(max_length=20)
    topic = models.CharField(max_length=100)
    count = models.PositiveIntegerField(default=0)
    strength = models.FloatField(default=0.5)
    streak = models.PositiveIntegerField(default=0)
    due = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "skill", "topic"], name="one_mastery"
            )
        ]


class Conversation(Owned):
    mode = models.CharField(max_length=40)
    topic = models.CharField(max_length=250)
    turns = models.JSONField(default=list)
    context = models.JSONField(default=dict)
    updated = models.DateTimeField(auto_now=True)


class Usage(Owned):
    model = models.CharField(max_length=120)
    purpose = models.CharField(max_length=32)
    tokens = models.PositiveIntegerField(default=0)
    provider = models.CharField(max_length=40, default="default")
    role = models.CharField(max_length=12, default="primary")
    failure = models.CharField(max_length=40, blank=True)
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True)
    estimated_usd = models.DecimalField(max_digits=18, decimal_places=9, null=True)
    request_id = models.UUIDField(null=True, db_index=True)
    success = models.BooleanField(default=False)
    latency_ms = models.PositiveIntegerField(default=0)


class Story(models.Model):
    title = models.CharField(max_length=250)
    url = models.URLField(unique=True, max_length=500)
    published = models.DateTimeField()
    summary = models.TextField(max_length=1200)

    def __str__(self):
        return self.title


class Task(models.TextChoices):
    CONVERSATION = "conversation", "Conversation"
    EXERCISE = "exercise", "Exercise generation"
    CORRECTION = "correction", "Grammar and practice feedback"
    ASSESSMENT = "assessment", "CEFR assessment"
    TRANSCRIPTION = "transcription", "Speech recognition"
    SPEECH = "speech", "Voice generation"
    MEMORY = "memory", "Memory extraction"


class Protocol(models.TextChoices):
    CHAT = "chat", "Chat Completions · JSON"
    RESPONSES = "responses", "Responses · JSON"
    TRANSCRIPTION = "transcription", "Audio transcriptions"
    SPEECH = "speech", "Audio speech · MP3"


class AIModel(models.Model):
    provider = models.SlugField(max_length=40)
    model = models.CharField(
        max_length=120, help_text="Exact model identifier accepted by this provider."
    )
    protocol = models.CharField(
        max_length=16, choices=Protocol.choices, default=Protocol.CHAT
    )
    voice = models.CharField(
        max_length=80,
        blank=True,
        help_text="Voice ID for speech synthesis. Leave blank for SPEECH_VOICE.",
    )
    input_rate = models.DecimalField(
        "Input USD per million tokens",
        null=True,
        blank=True,
        max_digits=12,
        decimal_places=6,
    )
    output_rate = models.DecimalField(
        "Output USD per million tokens",
        null=True,
        blank=True,
        max_digits=12,
        decimal_places=6,
    )

    class Meta:
        verbose_name = "AI model"
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "model", "protocol", "voice"],
                name="unique_ai_model",
            )
        ]

    def __str__(self):
        return f"{self.provider} / {self.model} ({self.protocol})" + (
            f" · {self.voice}" if self.voice else ""
        )

    def clean(self):
        from django.core.exceptions import ValidationError

        from .providers import providers

        if self.provider not in providers():
            raise ValidationError(
                {"provider": "Enable this provider on the server first."}
            )
        if self.voice and self.protocol != Protocol.SPEECH:
            raise ValidationError({"voice": "Only audio speech models use a voice."})
        if (self.input_rate is None) != (self.output_rate is None) or any(
            x is not None and x < 0 for x in (self.input_rate, self.output_rate)
        ):
            raise ValidationError("Enter both nonnegative rates or leave both blank.")


class TaskRoute(models.Model):
    class Mode(models.TextChoices):
        DEFAULT = "default", "Use environment defaults"
        CUSTOM = "custom", "Use selected model"
        OFF = "off", "Disable this task"

    task = models.CharField(primary_key=True, max_length=20, choices=Task.choices)
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.DEFAULT)
    primary = models.ForeignKey(
        AIModel, blank=True, null=True, on_delete=models.PROTECT, related_name="+"
    )
    fallback = models.ForeignKey(
        AIModel,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Optional. Allow one retry with this model after a transient failure or invalid output. This can share the same data with another provider.",
    )
    reviewer = models.ForeignKey(
        AIModel,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Optional second opinion for open-ended assessment answers. Rejected grades are held for retry.",
    )

    class Meta:
        verbose_name = "AI task route"
        ordering = ["task"]

    def __str__(self):
        return self.get_task_display()

    def compatible(self):
        if self.task in (Task.SPEECH, Task.TRANSCRIPTION):
            return [self.task]
        return [Protocol.CHAT, Protocol.RESPONSES]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.mode != self.Mode.CUSTOM:
            if self.primary_id or self.fallback_id or self.reviewer_id:
                raise ValidationError(
                    "Clear model selections or choose ‘Use selected model’."
                )
            return
        if not self.primary_id:
            raise ValidationError({"primary": "Select a model."})
        if self.reviewer_id and self.task != Task.ASSESSMENT:
            raise ValidationError(
                {"reviewer": "Second opinions are for CEFR assessments only."}
            )
        chosen = [m for m in (self.primary, self.fallback, self.reviewer) if m]
        if any(m.protocol not in self.compatible() for m in chosen):
            raise ValidationError("Choose a protocol that matches this task.")
        if len({(m.provider, m.model) for m in chosen}) != len(chosen):
            raise ValidationError("Choose a different model for each role.")
