"""Scoped teacher access. Assignments pin a revision. Revocation cuts off both directions."""

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404 as get
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError

from . import ai, watchdog
from .budget import premium
from .content import BANDS, lessons
from .learning import normalize
from .models import (
    Account,
    Assignment,
    Case,
    Classroom,
    Course,
    Enrollment,
    Membership,
    Order,
    Profile,
    Review,
    Revision,
    School,
    Slot,
    Task,
)
from .platform import audit, enqueue, mail, number, require, string, uid

TEACHER = {
    "school",
    "room",
    "invite",
    "save",
    "assign",
    "feedback",
    "publish",
    "slot",
    "bio",
    "draft",
}
ACTIONS = TEACHER | {
    "accept",
    "revoke",
    "book",
    "cancel",
    "join",
    "enroll",
    "complete",
    "review",
    "moderate",
    "report",
    "appeal",
}


def assignment_access(a):
    return Assignment.objects.filter(
        member__student=a, member__status="active", member__room__language=a.language
    )


def entitled(a):
    return Enrollment.objects.filter(
        student=a, revision__course__language=a.language, revoked=False
    ).exclude(revision__course__status="blocked")


def public_revision(r, teacher=False):
    return dict(
        id=r.pk,
        title=r.title,
        version=r.version,
        objective=r.objective,
        band=r.band,
        rights=r.rights,
        course=r.course_id,
        units=[
            unit if teacher else {k: v for k, v in unit.items() if k != "answer"}
            for unit in r.units
        ],
    )


def classroom_data(a):
    lang = a.language
    rooms = (
        Classroom.objects.filter(Q(school__owner=a) | Q(teacher=a), language=lang)
        if a.user.has_perm("study.teach")
        else Classroom.objects.none()
    )
    memberships = Membership.objects.filter(student=a, room__language=lang).exclude(
        status="revoked"
    )
    roster = Membership.objects.filter(room__in=rooms, status="active").select_related(
        "student__user", "room"
    )
    assignments = Assignment.objects.filter(
        Q(member__in=roster) | Q(member__in=memberships.filter(status="active"))
    ).select_related("revision", "member__room")
    enrolled = entitled(a).select_related("revision")
    my_reviews = {
        row.pop("enrollment__revision__course_id"): row
        for row in Review.objects.filter(
            enrollment__student=a, enrollment__revision__course__language=lang
        ).values("id", "status", "enrollment__revision__course_id")
    }
    courses = Course.objects.filter(
        language=lang, status="published", published__isnull=False
    ).select_related("published", "teacher__user")
    my_courses = (
        Course.objects.filter(language=lang, teacher=a)
        if a.user.has_perm("study.teach")
        else Course.objects.none()
    )
    slots = Slot.objects.filter(
        Q(room__in=rooms)
        | Q(room__in=memberships.filter(status="active").values("room")),
        cancelled=False,
        end__gt=timezone.now(),
    ).select_related("member", "room")
    if roster.exists():
        audit(a, "class.report")
    students = []
    for m in roster:
        track = Profile.objects.filter(user=m.student.user, language=lang).first()
        students.append(
            dict(
                id=m.pk,
                room=m.room_id,
                name=m.student.user.username,
                xp=track.xp if track else 0,
                scores=track.scores if track else {},
            )
        )
    return dict(
        schools=list(School.objects.filter(owner=a).values("id", "name", "seats")),
        rooms=[
            dict(
                id=r.pk,
                title=r.title,
                school=r.school.name,
                manage=r.teacher_id == a.pk,
                seats=sum(1 for m in students if m["room"] == r.pk),
                xp=sum(m["xp"] for m in students if m["room"] == r.pk),
            )
            for r in rooms
        ],
        students=students,
        memberships=[
            dict(
                id=m.pk,
                room=m.room_id,
                title=m.room.title,
                teacher=m.room.teacher.user.username,
                status=m.status,
            )
            for m in memberships
        ],
        assignments=[
            dict(
                id=x.pk,
                member=x.member_id,
                title=x.revision.title,
                version=x.revision.version,
                feedback=x.feedback,
                mine=x.member.student_id == a.pk,
                completed=x.completed,
                awarded=x.awarded,
                done=bool(x.awarded)
                or Enrollment.objects.filter(
                    student=x.member.student,
                    revision=x.revision,
                    awarded__isnull=False,
                    revoked=False,
                ).exists(),
                **(
                    {"lesson": public_revision(x.revision)}
                    if x.member.student_id == a.pk
                    and x.revision.course.status != "blocked"
                    else {}
                ),
            )
            for x in assignments
        ],
        courses=[
            dict(
                id=c.pk,
                status=c.status,
                price=c.price,
                currency=c.currency,
                versions=[
                    public_revision(v, True) for v in c.versions.order_by("-version")
                ],
                sales=list(
                    Order.objects.filter(revision__course=c, status="paid")
                    .values("currency")
                    .annotate(
                        count=Count("pk"), gross=Sum("amount"), fees=Sum("commission")
                    )
                ),
            )
            for c in my_courses
        ],
        catalog=[
            dict(
                id=c.pk,
                title=c.published.title,
                objective=c.published.objective,
                band=c.published.band,
                version=c.published.version,
                teacher=c.teacher.user.username,
                bio=c.teacher.biography,
                verified=c.teacher.teacher_verified,
                price=c.price,
                currency=c.currency,
                reviews=list(
                    Review.objects.filter(
                        enrollment__revision__course=c,
                        status="published",
                        enrollment__revoked=False,
                    ).values("id", "stars", "text")[:50]
                ),
            )
            for c in courses
        ],
        enrolled=[
            dict(
                id=e.pk,
                lesson=public_revision(e.revision),
                completed=e.completed,
                awarded=e.awarded,
                review=my_reviews.get(e.revision.course_id),
                reviewed=e.revision.course_id in my_reviews,
            )
            for e in enrolled
        ],
        slots=[
            dict(
                id=s.pk,
                title=s.room.title,
                start=s.start,
                end=s.end,
                premium=s.premium,
                booked=bool(s.member_id),
                mine=s.member_id and s.member.student_id == a.pk,
                manage=s.room.teacher_id == a.pk,
            )
            for s in slots
        ],
        bio=a.biography,
        verified=a.teacher_verified,
        payouts=a.payouts,
    )


def validate_units(d):
    units = d.get("units")
    if not isinstance(units, list) or not 1 <= len(units) <= 40:
        raise ValidationError("Add 1–40 exercises.")
    result = []
    for u in units:
        if not isinstance(u, dict):
            raise ValidationError("Check the exercise.")
        result.append(
            dict(
                week=number(u, "week", 1, 52),
                text=string(u, "text", 2000),
                question=string(u, "question", 400),
                answer=string(u, "answer", 300),
                audio=string(u, "audio", 1600, True),
            )
        )
    return sorted(result, key=lambda u: u["week"])


def draft(a, d):
    require(a.user.has_perm("study.teach") and d.get("rights") is True)
    band = number(d, "band", 0, 6)
    topic = string(d, "topic", 160)

    def check(data):
        try:
            units = validate_units(data)
            if len(units) > 4 or len({normalize(u["question"]) for u in units}) != len(
                units
            ):
                raise ai.InvalidOutput()
            return dict(
                title=string(data, "title", 120),
                objective=string(data, "objective", 240),
                band=band,
                units=units,
            )
        except ValidationError:
            raise ai.InvalidOutput() from None

    return ai.structured(
        a.user,
        watchdog.route(Task.EXERCISE),
        "Create original, age-appropriate practice content only. No quotations or third party characters. Align with the CEFR objective. Return title, objective and units (1-4 objects with week integer, text, question, answer and audio transcript). Each question must have one short answer.",
        dict(
            topic=topic,
            level=BANDS[band],
            grammar=[r["tip"] for r in lessons(a.language) if r["level"] == band],
        ),
        check,
    )


@transaction.atomic
def act(a, op, d, *, analytics_version=0):
    lang = a.language
    if op in TEACHER:
        require(a.user.has_perm("study.teach"))
    pk = None
    if op == "school":
        pk = School.objects.create(
            owner=a, name=string(d, "name", 100), seats=number(d, "seats", 1, 5000)
        ).pk
    elif op == "room":
        school = get(School, pk=uid(d, "school"), owner=a)
        teacher = a
        if d.get("teacher"):
            teacher = get(
                Account, user__username=string(d, "teacher"), user__is_active=True
            )
            require(teacher.user.has_perm("study.teach"))
        pk = Classroom.objects.create(
            teacher=teacher, school=school, language=lang, title=string(d, "title", 100)
        ).pk
    elif op == "invite":
        room = get(Classroom, pk=uid(d, "room"), teacher=a, language=lang)
        student = get(
            Account, user__username=string(d, "student"), user__is_active=True
        )
        require(student != a)
        m, new = Membership.objects.get_or_create(room=room, student=student)
        if not new:
            require(m.status == "revoked", "A membership already exists.")
            # A new grant must never resurrect old feedback or meeting links.
            Assignment.objects.filter(member=m).delete()
            m.status = "invited"
            m.save()
        pk = m.pk
        if student.verified:
            mail(
                student,
                "Class invitation",
                "Sign in to Rumbo to review your invitation. Access starts only if you accept.",
            )
    elif op in ("accept", "revoke"):
        m = get(Membership.objects.select_for_update(), pk=uid(d), student=a)
        pk = m.pk
        if op == "accept":
            require(m.status == "invited" and d.get("consent") is True)
            school = School.objects.select_for_update().get(pk=m.room.school_id)
            active = Membership.objects.filter(room__school=school, status="active")
            require(
                active.filter(student=a).exists()
                or active.values("student").distinct().count() < school.seats,
                "This school has no seats available.",
            )
            m.status = "active"
        else:
            m.status = "revoked"
            for slot in Slot.objects.filter(member=m):
                slot.member = None
                slot.room_key = uuid.uuid4()
                slot.save()
        m.save()
    elif op == "bio":
        a.biography = string(d, "bio", 600)
        a.teacher_verified = False
        a.save(update_fields=["biography", "teacher_verified"])
        pk = a.pk
    elif op == "save":
        require(
            d.get("approved") is True, "Review and approve the material before saving."
        )
        course = (
            get(Course.objects.select_for_update(), pk=uid(d), teacher=a, language=lang)
            if d.get("id")
            else Course.objects.create(teacher=a, language=lang)
        )
        require(course.status != "blocked")
        pk = Revision.objects.create(
            course=course,
            version=course.versions.count() + 1,
            title=string(d, "title", 120),
            band=number(d, "band", 0, 6),
            objective=string(d, "objective", 240),
            units=validate_units(d),
            rights=string(d, "rights", 240),
        ).pk
    elif op == "assign":
        rev = get(
            Revision, pk=uid(d, "revision"), course__teacher=a, course__language=lang
        )
        require(rev.course.status != "blocked")
        members = Membership.objects.filter(
            room__teacher=a, room__language=lang, status="active"
        )
        if d.get("room"):
            members = members.filter(room_id=uid(d, "room"))
        else:
            members = members.filter(pk=uid(d))
        require(members.exists())
        for member in members:
            Assignment.objects.get_or_create(revision=rev, member=member)
        pk = rev.pk
    elif op == "feedback":
        assignment = get(
            Assignment, pk=uid(d), member__room__teacher=a, member__status="active"
        )
        assignment.feedback = string(d, "text", 1200)
        assignment.save()
        pk = assignment.pk
    elif op == "publish":
        rev = get(Revision, pk=uid(d), course__teacher=a, course__language=lang)
        c = Course.objects.select_for_update().get(pk=rev.course_id)
        require(c.status != "blocked")
        c.price = number(d, "price", 0, 10000000)
        if c.price:
            c.currency = string(d, "currency", 3).lower()
            require(c.currency in settings.CURRENCIES, "Select a configured currency.")
        else:
            c.currency = ""
        c.published = rev
        c.status = "private" if d.get("private") else "pending"
        c.save()
        pk = c.pk
    elif op == "moderate":
        require(a.user.has_perm("study.moderate"))
        model = {"course": Course, "review": Review}.get(string(d, "kind"))
        require(model)
        obj = get(model.objects.select_for_update(), pk=uid(d))
        require(
            (obj.teacher if model == Course else obj.enrollment.student) != a,
            "Another moderator must review your submission.",
        )
        if model == Review:
            require(obj.enrollment.revision.course.teacher_id != a.pk)
        if model == Course:
            require(
                obj.published_id and obj.status in ("pending", "published", "blocked")
            )
        obj.status = "published" if d.get("approve") is True else "blocked"
        obj.save()
        pk = obj.pk
    elif op == "enroll":
        course = get(
            Course.objects.select_for_update(),
            pk=uid(d),
            language=lang,
            status="published",
            price=0,
        )
        require(course.teacher != a)
        pk = Enrollment.objects.get_or_create(
            student=a,
            revision=course.published,
            defaults={"analytics_version": analytics_version},
        )[0].pk
    elif op == "complete":
        revision = uid(d, "revision")
        assigned = (
            assignment_access(a)
            .filter(revision_id=revision)
            .exclude(revision__course__status="blocked")
            .exists()
        )
        enrollment = (
            entitled(a).select_for_update().filter(revision_id=revision).first()
        )
        require(assigned or enrollment)
        rev = Revision.objects.get(pk=revision)
        idx = number(d, "index", 0, len(rev.units) - 1)
        if normalize(string(d, "answer", 300)) != normalize(rev.units[idx]["answer"]):
            raise ValidationError("Check the lesson and try again.")
        if enrollment and not d.get("assignment"):
            if idx not in enrollment.completed:
                enrollment.completed = [*enrollment.completed, idx]
            if len(enrollment.completed) == len(rev.units) and not enrollment.awarded:
                enrollment.awarded = timezone.now()
            enrollment.save()
        elif assigned:
            assignment = get(
                assignment_access(a).select_for_update(),
                pk=uid(d, "assignment"),
                revision_id=revision,
            )
            assignment.completed = sorted(set(assignment.completed + [idx]))
            if len(assignment.completed) == len(rev.units) and not assignment.awarded:
                assignment.awarded = timezone.now()
            assignment.save()
        pk = rev.pk
    elif op == "review":
        Account.objects.select_for_update().get(pk=a.pk)
        e = get(entitled(a), pk=uid(d), awarded__isnull=False)
        require(
            e.revision.course.teacher != a
            and not Review.objects.filter(
                enrollment__student=a, enrollment__revision__course=e.revision.course
            ).exists()
        )
        if Order.objects.filter(buyer=a, revision=e.revision).exists():
            require(
                Order.objects.filter(
                    buyer=a, revision=e.revision, status="paid"
                ).exists()
            )
        pk = Review.objects.create(
            enrollment=e, stars=number(d, "stars", 1, 5), text=string(d, "text", 800)
        ).pk
    elif op in ("report", "appeal"):
        target = uid(d)
        if op == "appeal":
            require(
                Course.objects.filter(pk=target, teacher=a).exists()
                or Review.objects.filter(pk=target, enrollment__student=a).exists()
            )
        else:
            require(
                Course.objects.filter(pk=target, status="published").exists()
                or Review.objects.filter(pk=target, status="published").exists()
            )
        pk = Case.objects.create(
            kind=op, author=a, target=target, text=string(d, "text", 1200)
        ).pk
    elif op == "slot":
        room = get(Classroom, teacher=a, pk=uid(d, "room"), language=lang)
        try:
            start = parse_datetime(string(d, "start", 50))
        except ValueError:
            start = None
        if not start or timezone.is_naive(start) or start <= timezone.now():
            raise ValidationError("Choose a future time with a UTC offset.")
        end = start + timedelta(minutes=number(d, "minutes", 10, 180))
        Account.objects.select_for_update().get(pk=a.pk)
        require(
            not Slot.objects.filter(
                room__teacher=a, cancelled=False, start__lt=end, end__gt=start
            ).exists(),
            "This overlaps another class.",
        )
        pk = Slot.objects.create(
            room=room, start=start, end=end, premium=d.get("premium") is True
        ).pk
    elif op in ("book", "cancel", "join"):
        slot = get(
            Slot.objects.select_for_update(),
            pk=uid(d),
            cancelled=False,
            end__gt=timezone.now(),
        )
        pk = slot.pk
        teacher = slot.room.teacher_id == a.pk and a.user.has_perm("study.teach")
        if op == "book":
            Account.objects.select_for_update().get(pk=a.pk)
            m = get(Membership, room=slot.room, student=a, status="active")
            require(
                not slot.member_id
                and slot.start > timezone.now()
                and (not slot.premium or premium(a))
            )
            require(
                not Slot.objects.filter(
                    member__student=a,
                    cancelled=False,
                    start__lt=slot.end,
                    end__gt=slot.start,
                ).exists()
            )
            slot.member = m
            slot.save()
            enqueue(
                f"session-{slot.room_key}",
                "meeting",
                dict(slot=str(pk), key=str(slot.room_key)),
                slot.start - timedelta(minutes=15),
            )
        else:
            require(
                teacher
                or (
                    slot.member_id
                    and slot.member.student == a
                    and slot.member.status == "active"
                )
            )
            if op == "cancel":
                slot.member = None
                slot.cancelled = teacher
                slot.room_key = uuid.uuid4()
                slot.save()
            else:
                require(
                    slot.member_id
                    and slot.member.status == "active"
                    and slot.start <= timezone.now() + timedelta(minutes=10)
                    and settings.VIDEO_ORIGIN.startswith("https://"),
                    "The meeting is unavailable or too early.",
                )
                audit(a, "join", pk)
                return dict(
                    url=settings.VIDEO_ORIGIN.rstrip("/") + "/" + slot.room_key.hex
                )
    else:
        raise ValidationError("Unknown class action.")
    audit(a, op, pk)
    return dict(id=pk)
