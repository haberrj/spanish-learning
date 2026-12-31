import uuid

from django.contrib.auth.models import User
from django.db import models

from .fields import PrivateText


class Profile(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tracks")
    language = models.CharField(max_length=8, default="es")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "language"], name="track_per_language"
            )
        ]

    preferences = PrivateText(default=dict, blank=True)
    daily_limit = models.PositiveIntegerField(default=80)
    scores = models.JSONField(default=dict, blank=True)
    xp = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.user.username


class Owned(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    language = models.CharField(max_length=8, default="es")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Note(Owned):
    # The tutor only receives confirmed memories with the profile switch enabled.
    kind = models.CharField(max_length=20)
    text = PrivateText(max_length=600)
    confirmed = models.BooleanField(default=True)
    source = models.CharField(max_length=30, default="manual")
    updated = models.DateTimeField(auto_now=True)


class Run(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mode = models.CharField(max_length=20)
    sequence = models.JSONField()
    cursor = models.PositiveSmallIntegerField(default=0)
    estimates = models.JSONField(default=dict)
    current = PrivateText(default=dict)
    finished = models.BooleanField(default=False)
    cancelled = models.BooleanField(default=False)
    result = models.JSONField(default=dict)


class Attempt(Owned):
    analytics_version = models.PositiveIntegerField(default=0)
    run = models.ForeignKey(Run, on_delete=models.CASCADE, null=True)
    position = models.PositiveSmallIntegerField(default=0)
    skill = models.CharField(max_length=20)
    topic = models.CharField(max_length=100)
    item = models.CharField(max_length=80)
    level = models.PositiveSmallIntegerField()
    prompt = PrivateText()
    answer = PrivateText()
    feedback = PrivateText(default=dict)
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
    language = models.CharField(max_length=8, default="es")
    skill = models.CharField(max_length=20)
    topic = models.CharField(max_length=100)
    count = models.PositiveIntegerField(default=0)
    strength = models.FloatField(default=0.5)
    streak = models.PositiveIntegerField(default=0)
    due = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "language", "skill", "topic"],
                name="mastery_per_language",
            )
        ]


class Conversation(Owned):
    temporary = models.BooleanField(default=False)
    mode = models.CharField(max_length=40)
    topic = models.CharField(max_length=250)
    turns = PrivateText(default=list)
    context = PrivateText(default=dict)
    updated = models.DateTimeField(auto_now=True)


class Usage(Owned):
    reserved_usd = models.DecimalField(max_digits=18, decimal_places=9, default=0)
    audio_seconds = models.FloatField(null=True)
    characters = models.PositiveIntegerField(default=0)
    quality = models.PositiveSmallIntegerField(null=True)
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
    audio_rate = models.DecimalField(
        "USD per minute of input or 1,000 output characters",
        max_digits=12,
        decimal_places=6,
        null=True,
        blank=True,
    )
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

        if self.audio_rate is not None and self.audio_rate < 0:
            raise ValidationError("Rates must be nonnegative.")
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


class Account(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    language = models.CharField(max_length=8, default="es")
    settings = models.JSONField(default=dict, blank=True)
    mfa = PrivateText(blank=True, default="")
    last_step = models.BigIntegerField(default=-1)
    verified = models.BooleanField(default=False)
    daily_usd = models.DecimalField(
        max_digits=9, decimal_places=4, null=True, blank=True
    )
    customer = models.CharField(max_length=128, blank=True)
    seller = models.CharField(max_length=128, blank=True)
    payouts = models.BooleanField(default=False)
    teacher_verified = models.BooleanField(default=False)
    biography = models.TextField(blank=True, max_length=600)

    def __str__(self):
        return self.user.username

    class Meta:
        permissions = [
            ("teach", "Manage own classes and courses"),
            ("analytics", "View aggregate operations reports"),
            ("moderate", "Moderate listings and reviews"),
            ("support", "Handle private support requests"),
        ]


class Entity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Audit(Entity):
    actor = models.UUIDField(null=True)
    action = models.CharField(max_length=64)
    target = models.CharField(max_length=128, blank=True)


class Card(Entity):
    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    language = models.CharField(max_length=8)
    deck = models.CharField(max_length=80)
    front = PrivateText()
    back = PrivateText()
    fingerprint = models.CharField(max_length=64)
    due = models.DateTimeField()
    interval = models.PositiveIntegerField(default=0)
    version = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account", "language", "fingerprint"], name="deck_unique"
            )
        ]


class SyncEvent(Entity):
    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    token = models.UUIDField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account", "token"], name="sync_once")
        ]


class Generated(Entity):
    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    language = models.CharField(max_length=8)
    fingerprint = models.CharField(max_length=64)
    question = PrivateText()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account", "language", "fingerprint"], name="personal_cache"
            )
        ]


class School(Entity):
    owner = models.ForeignKey(Account, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    seats = models.PositiveIntegerField()


class Classroom(Entity):
    school = models.ForeignKey(School, on_delete=models.CASCADE)
    teacher = models.ForeignKey(Account, on_delete=models.CASCADE)
    language = models.CharField(max_length=8)
    title = models.CharField(max_length=100)


class Membership(Entity):
    room = models.ForeignKey(Classroom, on_delete=models.CASCADE)
    student = models.ForeignKey(Account, on_delete=models.CASCADE)
    status = models.CharField(max_length=12, default="invited")
    changed = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "room"], name="one_seat")
        ]


class Course(Entity):
    teacher = models.ForeignKey(Account, on_delete=models.CASCADE)
    language = models.CharField(max_length=8)
    price = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=3, blank=True)
    status = models.CharField(max_length=16, default="private")
    published = models.ForeignKey(
        "Revision", null=True, on_delete=models.SET_NULL, related_name="+"
    )


class Revision(Entity):
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name="versions"
    )
    version = models.PositiveIntegerField()
    title = models.CharField(max_length=120)
    band = models.PositiveSmallIntegerField()
    objective = models.CharField(max_length=240)
    units = PrivateText()
    rights = models.CharField(max_length=240)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["course", "version"], name="version_once")
        ]


class Assignment(Entity):
    completed = models.JSONField(default=list)
    awarded = models.DateTimeField(null=True)
    member = models.ForeignKey(Membership, on_delete=models.CASCADE)
    revision = models.ForeignKey(Revision, on_delete=models.CASCADE)
    feedback = PrivateText(default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["member", "revision"], name="assigned_once")
        ]


class Enrollment(Entity):
    analytics_version = models.PositiveIntegerField(default=0)
    student = models.ForeignKey(Account, on_delete=models.CASCADE)
    revision = models.ForeignKey(Revision, on_delete=models.CASCADE)
    completed = models.JSONField(default=list)
    awarded = models.DateTimeField(null=True)
    revoked = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "revision"], name="one_enrollment"
            )
        ]


class Review(Entity):
    enrollment = models.OneToOneField(Enrollment, on_delete=models.CASCADE)
    stars = models.PositiveSmallIntegerField()
    text = PrivateText()
    status = models.CharField(max_length=16, default="pending")


class Case(Entity):
    author = models.ForeignKey(Account, on_delete=models.CASCADE)
    kind = models.CharField(max_length=24)
    target = models.UUIDField(null=True)
    text = PrivateText()
    reply = PrivateText(default="")
    closed = models.BooleanField(default=False)
    voters = models.ManyToManyField(Account, related_name="votes")


class Announcement(Entity):
    title = models.CharField(max_length=120)
    message = models.TextField()
    published = models.BooleanField(default=False)


class Slot(Entity):
    room = models.ForeignKey(Classroom, on_delete=models.CASCADE)
    start = models.DateTimeField()
    end = models.DateTimeField()
    member = models.ForeignKey(Membership, on_delete=models.SET_NULL, null=True)
    premium = models.BooleanField(default=False)
    cancelled = models.BooleanField(default=False)
    room_key = models.UUIDField(default=uuid.uuid4)


class Order(Entity):
    buyer = models.ForeignKey(Account, on_delete=models.SET_NULL, null=True)
    revision = models.ForeignKey(Revision, on_delete=models.PROTECT, null=True)
    currency = models.CharField(max_length=3, blank=True)
    amount = models.PositiveIntegerField(null=True)
    commission = models.PositiveIntegerField(null=True)
    status = models.CharField(max_length=20, default="pending")
    external = models.CharField(max_length=128, blank=True)
    intent = models.CharField(max_length=128, blank=True)
    subscription = models.CharField(max_length=128, blank=True)
    event_time = models.BigIntegerField(default=0)
    ends = models.DateTimeField(null=True)
    referral = models.UUIDField(null=True)


class SubscriptionInvoice(models.Model):
    """Paid invoices are separate from access periods and one-time course orders."""

    id = models.CharField(primary_key=True, max_length=128)
    order = models.ForeignKey(Order, on_delete=models.PROTECT)
    currency = models.CharField(max_length=3)
    amount = models.PositiveBigIntegerField()
    paid = models.DateTimeField(db_index=True)


class Receipt(models.Model):
    id = models.CharField(primary_key=True, max_length=128)
    created = models.DateTimeField(auto_now_add=True)


class Job(Entity):
    key = models.CharField(max_length=200, unique=True)
    kind = models.CharField(max_length=24)
    payload = PrivateText(default=dict)
    due = models.DateTimeField(db_index=True)
    tries = models.PositiveIntegerField(default=0)
    state = models.CharField(max_length=16, default="waiting")
    error = models.CharField(max_length=80, blank=True)


class Metric(models.Model):
    day = models.DateField()
    route = models.CharField(max_length=100)
    calls = models.PositiveBigIntegerField(default=0)
    failed = models.PositiveBigIntegerField(default=0)
    elapsed_ms = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["day", "route"], name="one_metric")
        ]


class Rate(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    created = models.DateTimeField(auto_now_add=True)
    count = models.PositiveIntegerField(default=0)
