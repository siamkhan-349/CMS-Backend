"""Frontend-facing routines + meta endpoints (bare routes, envelope-wrapped)."""

from datetime import datetime

from django.db.models import Q
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.status import HTTP_400_BAD_REQUEST
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from core.api import EnvelopeMixin, as_datetime_iso, ok
from staff.models import Teacher

from .models import Batch, Unit, Routine, Subject

DAY_MAP = {
    "saturday": "Sat",
    "sunday": "Sun",
    "monday": "Mon",
    "tuesday": "Tue",
    "wednesday": "Wed",
    "thursday": "Thu",
    "friday": "Fri",
}
DAY_MAP_REV = {v: k for k, v in DAY_MAP.items()}


def parse_day(value):
    if not value:
        return None
    day = DAY_MAP.get(str(value).strip().lower())
    if day is None:
        short = str(value).strip()[:3].title()
        if short in DAY_MAP_REV:
            day = short
    return day


def parse_time(value):
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%I:%M %p", "%H:%M", "%I%p"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


# datetime.weekday() (Mon=0) to the short day the Routine model stores.
WEEKDAY_TO_DAY = {
    0: "Mon",
    1: "Tue",
    2: "Wed",
    3: "Thu",
    4: "Fri",
    5: "Sat",
    6: "Sun",
}


def format_time(value):
    if not value:
        return ""
    return datetime(2000, 1, 1, value.hour, value.minute).strftime("%I:%M %p")


def find_clash(unit, batch, day, start, end, room, teachers, routine_type, exclude=None):
    qs = Routine.objects.filter(
        unit=unit,
        day=day,
        status="active",
        routine_type=routine_type,
    )
    if exclude is not None:
        qs = qs.exclude(pk=exclude.pk)
    new_ids = {t.pk for t in teachers if t is not None}
    for existing in qs:
        estart, eend = existing.start_time, existing.end_time
        if not (end <= estart or eend <= start):
            same_room = room and existing.room == room
            busy_ids = {existing.teacher_id} | set(existing.extra_teachers or [])
            # extra_teachers stores public ids while teacher_id is numeric: compare
            # both ways so a clash is caught whichever side the id sits on.
            same_teacher = bool(new_ids) and (
                existing.teacher_id in new_ids
                or busy_ids & {t.public_id for t in teachers if t is not None}
            )
            if same_room or same_teacher:
                if same_room:
                    return (
                        f'Room "{room}" is already booked on {DAY_MAP_REV.get(day, day)} '
                        f"from {format_time(estart)}–{format_time(eend)} ({existing.subject.label})."
                    )
                return (
                    f"Teacher already has a class on {DAY_MAP_REV.get(day, day)} "
                    f"from {format_time(estart)}–{format_time(eend)} ({existing.subject.label})."
                )
    return ""


class RoutineFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    unitId = serializers.SerializerMethodField()
    batchId = serializers.SerializerMethodField()
    subject = serializers.SerializerMethodField()
    subjects = serializers.SerializerMethodField()
    teacherId = serializers.SerializerMethodField()
    teacherIds = serializers.SerializerMethodField()
    room = serializers.CharField()
    title = serializers.CharField(required=False, allow_blank=True, default="")
    day = serializers.SerializerMethodField()
    startTime = serializers.SerializerMethodField()
    endTime = serializers.SerializerMethodField()
    date = serializers.SerializerMethodField()
    status = serializers.ChoiceField(choices=Routine.Status.choices)
    routineType = serializers.CharField(source="routine_type")
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id or f"rtn_{obj.pk}"

    def get_unitId(self, obj):
        return obj.unit.public_id

    def get_batchId(self, obj):
        return obj.batch.public_id if obj.batch else ""

    def get_subject(self, obj):
        return obj.subject.label

    def get_subjects(self, obj):
        return obj.subject_labels

    def get_teacherId(self, obj):
        return obj.teacher.public_id if obj.teacher else ""

    def get_teacherIds(self, obj):
        return obj.teacher_ids

    def get_day(self, obj):
        return DAY_MAP_REV.get(obj.day, obj.day)

    def get_startTime(self, obj):
        return format_time(obj.start_time)

    def get_endTime(self, obj):
        return format_time(obj.end_time)

    def get_date(self, obj):
        return obj.date.isoformat() if obj.date else ""

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)


class RoutineViewSet(EnvelopeMixin, ModelViewSet):
    queryset = Routine.objects.select_related("unit", "batch", "subject", "teacher")
    serializer_class = RoutineFrontSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = self.queryset.all()
        params = self.request.query_params
        if params.get("unitId"):
            qs = qs.filter(unit__public_id=params["unitId"])
        if params.get("batchId"):
            qs = qs.filter(batch__public_id=params["batchId"])
        if params.get("teacherId"):
            qs = qs.filter(
                Q(teacher__public_id=params["teacherId"])
                | Q(extra_teachers__contains=params["teacherId"])
            )
        if params.get("day"):
            day = parse_day(params["day"])
            if day:
                qs = qs.filter(day=day)
        if params.get("routineType"):
            qs = qs.filter(routine_type=params["routineType"])
        return qs.order_by("day", "start_time")

    def list(self, request, *args, **kwargs):
        return ok(
            RoutineFrontSerializer(self.get_queryset(), many=True).data,
            message="Routines retrieved",
        )

    def _build(self, request, instance=None, day_override=None):
        payload = request.data
        return self._build_from_payload(payload, instance=instance, day_override=day_override)

    def _build_from_payload(self, payload, instance=None, day_override=None):
        unit = Unit.objects.filter(
            public_id=payload.get("unitId", "")
        ).first()
        if not unit:
            return None, "Class not found"
        batch = None
        if payload.get("batchId"):
            batch = Batch.objects.filter(public_id=payload["batchId"]).first()
            if not batch:
                return None, "Batch not found"
            if batch.unit_id != unit.id:
                return None, "Batch does not belong to this class"
        # Teachers are often assigned later (or several invigilate one exam),
        # so an empty list is a slot waiting for teachers, not an error.
        pids = payload.get("teacherIds")
        if not isinstance(pids, list) or not pids:
            single = str(payload.get("teacherId", "")).strip()
            pids = [single] if single else []
        seen_pids = []
        for pid in pids:
            pid = str(pid or "").strip()
            if pid and pid not in seen_pids:
                seen_pids.append(pid)
        teachers = []
        for pid in seen_pids:
            row = Teacher.objects.filter(public_id=pid).first()
            if not row:
                return None, "Teacher not found"
            teachers.append(row)
        teacher = teachers[0] if teachers else None
        extra_teacher_ids = [t.public_id for t in teachers[1:]]
        labels = payload.get("subjects")
        if not isinstance(labels, list) or not labels:
            single = str(payload.get("subject", "")).strip()
            labels = [single] if single else []
        labels = [str(label).strip() for label in labels if str(label).strip()]
        if not labels:
            return None, "At least one subject is required."
        seen = []
        for label in labels:
            if label not in seen:
                seen.append(label)
        subject = None
        for label in seen:
            row = Subject.objects.filter(label=label).first()
            if not row:
                row = Subject.objects.create(
                    label=label,
                    category="subject",
                    unit=unit,
                    unit_name=unit.label,
                )
            if subject is None:
                subject = row
        extras = [label for label in seen if label != subject.label]
        day = parse_day(day_override) if day_override else parse_day(payload.get("day"))
        exam_date = parse_date(payload.get("date"))
        start = parse_time(payload.get("startTime"))
        end = parse_time(payload.get("endTime"))
        routine_type = str(payload.get("routineType", "class"))
        if routine_type == "exam" and not exam_date:
            return None, "Exam date is required."
        if not day and exam_date:
            # An exam's weekday follows its date; no need to pick both.
            day = WEEKDAY_TO_DAY.get(exam_date.weekday())
        if not day or not start:
            return None, "Day and start time are required."
        room = str(payload.get("room", ""))
        status_value = str(payload.get("status", "active"))
        title = str(payload.get("title", "") or "").strip()
        if routine_type == "exam" and not title:
            return None, "Exam name is required."
        clash = find_clash(
            unit, batch, day, start, end, room, teachers, routine_type, exclude=instance
        )
        if clash:
            return None, clash
        fields = {
            "unit": unit,
            "batch": batch,
            "subject": subject,
            "extra_subjects": extras,
            "teacher": teacher,
            "extra_teachers": extra_teacher_ids,
            "room": room,
            "title": title,
            "day": day,
            "date": exam_date,
            "start_time": start,
            "end_time": end,
            "status": status_value,
            "routine_type": routine_type,
        }
        return fields, None

    def create(self, request, *args, **kwargs):
        payload = request.data if isinstance(request.data, dict) else {}
        raw_days = payload.get("days")
        if isinstance(raw_days, list) and raw_days:
            # One class held on several weekdays, same time/teacher/room: save
            # once, fan out to one row per day. Validate everything first so a
            # clash on one day does not leave a half-saved set behind.
            seen_days: list[str] = []
            for raw in raw_days:
                parsed = parse_day(raw)
                if parsed and parsed not in seen_days:
                    seen_days.append(parsed)
            if not seen_days:
                return Response(
                    {"success": False, "message": "Pick at least one day.", "errors": {}},
                    status=HTTP_400_BAD_REQUEST,
                )
            built: list[dict] = []
            for day in seen_days:
                fields, clash = self._build_from_payload(payload, day_override=day)
                if clash:
                    day_label = DAY_MAP_REV.get(day, day)
                    return Response(
                        {
                            "success": False,
                            "message": f"{day_label}: {clash}",
                            "errors": {},
                        },
                        status=HTTP_400_BAD_REQUEST,
                    )
                built.append(fields)
            objs = [Routine.objects.create(**fields) for fields in built]
            return ok(
                RoutineFrontSerializer(objs, many=True).data,
                message=f"{len(objs)} routine entries created",
                status=201,
            )
        fields, clash = self._build(request)
        if clash:
            return Response(
                {"success": False, "message": clash, "errors": {}},
                status=HTTP_400_BAD_REQUEST,
            )
        obj = Routine.objects.create(**fields)
        return ok(RoutineFrontSerializer(obj).data, message="Routine created", status=201)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        fields, clash = self._build(request, instance=instance)
        if clash:
            return Response(
                {"success": False, "message": clash, "errors": {}},
                status=HTTP_400_BAD_REQUEST,
            )
        for key, value in fields.items():
            setattr(instance, key, value)
        instance.save()
        return ok(RoutineFrontSerializer(instance).data, message="Routine updated")

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        return ok(None, message="Routine deleted")


class MetaClassesView(EnvelopeMixin, APIView):
    def get(self, request):
        data = [{"id": c.public_id, "name": c.label} for c in Unit.objects.all()]
        return ok(data, message="Units retrieved")


class MetaBatchesView(EnvelopeMixin, APIView):
    def get(self, request):
        include_inactive = request.query_params.get("includeInactive") == "true"
        qs = Batch.objects.select_related("unit").filter(is_active=True)
        if include_inactive:
            qs = Batch.objects.select_related("unit").all()
        data = [
            {
                "id": b.public_id,
                "name": b.label,
                "unitId": b.unit.public_id if b.unit else "",
                "isActive": b.is_active,
            }
            for b in qs
        ]
        return ok(data, message="Batches retrieved")


class MetaSubjectsView(EnvelopeMixin, APIView):
    def get(self, request):
        """Every subject, carrying the class it belongs to.

        Subject labels repeat across classes -- "English" is taught in more than
        one -- so a bare list of names gave an editor three identical rows and no
        way to tell which one they were picking. The unit travels with the name so
        the caller can say so.
        """
        subjects = (
            Subject.objects.filter(
                is_active=True, category="subject", status=Subject.FeeType.SUBJECT
            )
            .select_related("unit")
            .order_by("label", "unit__label")
        )
        data = [
            {
                "id": s.public_id,
                "label": s.label,
                "unitId": s.unit.public_id if s.unit else "",
                "unitName": (s.unit.label if s.unit else s.unit_name) or "",
            }
            for s in subjects
        ]
        return ok(data, message="Subjects retrieved")