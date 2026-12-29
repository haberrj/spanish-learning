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
    success = models.BooleanField(default=False)
    latency_ms = models.PositiveIntegerField(default=0)


class Story(models.Model):
    title = models.CharField(max_length=250)
    url = models.URLField(unique=True, max_length=500)
    published = models.DateTimeField()
    summary = models.TextField(max_length=1200)

    def __str__(self):
        return self.title
