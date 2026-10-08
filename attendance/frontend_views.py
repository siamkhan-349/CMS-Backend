"""Frontend-facing attendance API (bare routes, envelope-wrapped)."""

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from academics.models import Batch, Unit
from core.api import EnvelopeMixin, EnvelopePagination, as_date_iso, as_datetime_iso, ok
from students.models import Student, student_pks

from .models import StaffAttendance, StudentAttendance


class StudentAttendanceFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    studentId = serializers.SerializerMethodField()
    studentName = serializers.SerializerMethodField()
    unitId = serializers.SerializerMethodField()
    classLabel = serializers.SerializerMethodField()
    batchId = serializers.SerializerMethodField()
    batchLabel = serializers.SerializerMethodField()
    date = serializers.DateField(format="%Y-%m-%d")
    status = serializers.ChoiceField(choices=StudentAttendance.Status.choices)
    note = serializers.SerializerMethodField()
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id or f"att_{obj.pk}"

    def get_studentId(self, obj):
        return str(obj.student_id)

    def get_studentName(self, obj):
        return obj.student.name

    def get_unitId(self, obj):
        return obj.unit.public_id

    def get_classLabel(self, obj):
        return obj.unit.label

    def get_batchId(self, obj):
        return obj.batch.public_id if obj.batch else ""

    def get_batchLabel(self, obj):
        return obj.batch.label if obj.batch else ""

    def get_note(self, obj):
        return ""

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)


def serialize_list(queryset):
    return StudentAttendanceFrontSerializer(queryset, many=True).data


class StudentAttendanceViewSet(EnvelopeMixin, ModelViewSet):
    queryset = StudentAttendance.objects.select_related(
        "student", "unit", "batch"
    ).order_by("date")
    serializer_class = StudentAttendanceFrontSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = self.queryset.all()
        params = self.request.query_params
        if params.get("date"):
            qs = qs.filter(date=params["date"])
        if params.get("unitId"):
            qs = qs.filter(unit__public_id=params["unitId"])
        if params.get("batchId"):
            qs = qs.filter(batch__public_id=params["batchId"])
        if params.get("studentId"):
            qs = qs.filter(student_id__in=student_pks([params["studentId"]]))
        if params.get("teacherId"):
            teacher_units = (
                qs.exclude(routines__isnull=True)
                .filter(routines__teacher__public_id=params["teacherId"])
                .distinct()
            )
            del teacher_units
            from staff.models import Teacher

            teacher = Teacher.objects.filter(public_id=params["teacherId"]).first()
            if teacher:
                unit_ids = set(
                    teacher.routines.filter(status="active").values_list(
                        "unit_id", flat=True
                    )
                )
                qs = qs.filter(unit_id__in=unit_ids)
        return qs

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        return ok(serialize_list(qs), message="Attendance retrieved")

    def create(self, request, *args, **kwargs):
        return self.bulk(request)

    @action(detail=False, methods=["post"])
    def bulk(self, request):
        payload = request.data
        date = payload.get("date")
        unit_id = payload.get("unitId")
        batch_id = payload.get("batchId")
        unit = Unit.objects.filter(public_id=unit_id).first()
        batch = Batch.objects.filter(public_id=batch_id).first() if batch_id else None
        if not unit:
            return ok([], message="Class not found", status=400)
        created = []
        for entry in payload.get("records", []) or []:
            student = Student.find(entry.get("studentId", ""))
            if not student:
                continue
            record, _ = StudentAttendance.objects.update_or_create(
                student=student,
                unit=unit,
                batch=batch,
                date=date,
                defaults={"status": entry.get("status", "present")},
            )
            created.append(record)
        return ok(
            serialize_list(created), message="Attendance saved", status=201 if created else 200
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if request.data.get("status"):
            instance.status = request.data["status"]
            instance.save()
        return ok(
            StudentAttendanceFrontSerializer(instance).data, message="Attendance updated"
        )

    @action(detail=False, methods=["get"])
    def summary(self, request):
        records = self.queryset.all()
        params = request.query_params
        if params.get("unitId"):
            records = records.filter(unit__public_id=params["unitId"])
        if params.get("batchId"):
            records = records.filter(batch__public_id=params["batchId"])
        if params.get("from"):
            records = records.filter(date__gte=params["from"])
        if params.get("to"):
            records = records.filter(date__lte=params["to"])

        rows = []
        for student_id, chunks in _group_by_student(records):
            present = sum(
                1 for r in chunks if r.status != StudentAttendance.Status.ABSENT
            )
            absent = len(chunks) - present
            total = present + absent
            rows.append(
                {
                    "studentId": student_id,
                    "studentName": chunks[0].student.name if chunks else student_id,
                    "present": present,
                    "absent": absent,
                    "total": total,
                    "percentage": round((present / total) * 100) if total else 0,
                }
            )
        rows.sort(key=lambda r: r["percentage"], reverse=True)
        return ok(rows, message="Attendance summary retrieved")


def _group_by_student(records):
    grouped: dict = {}
    order = []
    for record in records:
        sid = str(record.student_id)
        if sid not in grouped:
            grouped[sid] = []
            order.append(sid)
        grouped[sid].append(record)
    return [(sid, grouped[sid]) for sid in order if grouped[sid]]


class StaffAttendanceFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    staffId = serializers.CharField(source="staff_id")
    staffType = serializers.CharField(source="staff_type")
    staffName = serializers.SerializerMethodField()
    date = serializers.DateField(format="%Y-%m-%d")
    status = serializers.ChoiceField(choices=StaffAttendance.Status.choices)
    entryTime = serializers.TimeField(source="entry_time", format="%H:%M", required=False, allow_null=True)
    exitTime = serializers.TimeField(source="exit_time", format="%H:%M", required=False, allow_null=True)
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.pk

    def get_staffName(self, obj):
        if obj.teacher:
            return obj.teacher.name
        if obj.employee:
            return obj.employee.name
        return obj.staff_id

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)


def _serialize_staff(rows):
    return StaffAttendanceFrontSerializer(rows, many=True).data


class StaffAttendanceViewSet(EnvelopeMixin, GenericViewSet):
    queryset = StaffAttendance.objects.select_related("teacher", "employee").order_by(
        "date"
    )
    serializer_class = StaffAttendanceFrontSerializer

    def list(self, request, *args, **kwargs):
        qs = self.queryset.all()
        if request.query_params.get("date"):
            qs = qs.filter(date=request.query_params["date"])
        if request.query_params.get("staffId"):
            qs = qs.filter(staff_id=request.query_params["staffId"])
        return ok(_serialize_staff(qs), message="Staff attendance retrieved")

    @action(detail=False, methods=["get"])
    def monthly(self, request):
        month = request.query_params.get("month", "")
        qs = self.queryset.filter(date__startswith=month[:7]) if len(month) >= 7 else self.queryset.all()
        return ok(_serialize_staff(qs), message="Monthly staff attendance retrieved")

    @action(detail=False, methods=["get"])
    def months(self, request):
        """Every YYYY-MM with at least one staff attendance row, newest first.

        Drives the monthly-report month picker so it only offers months that
        actually have data instead of a free-typed input.
        """
        rows = (
            StaffAttendance.objects.annotate(month=TruncMonth("date"))
            .values_list("month", flat=True)
            .distinct()
            .order_by("-month")
        )
        return ok(
            [m.strftime("%Y-%m") for m in rows if m],
            message="Staff attendance months retrieved",
        )

    @action(detail=False, methods=["post"])
    def bulk(self, request):
        payload = request.data
        date = payload.get("date")
        created = []
        for entry in payload.get("records", []) or []:
            staff_id = entry.get("staffId", "")
            staff_type = entry.get("staffType", "teacher")
            teacher = None
            employee = None
            if staff_type == "teacher":
                teacher = Teacher_pick(staff_id)
            else:
                employee = Employee_pick(staff_id)
            status = entry.get("status", "present")
            defaults = {"status": status}
            if status in (StaffAttendance.Status.ABSENT, StaffAttendance.Status.OFF):
                # Nobody off the roster has times to keep.
                defaults["entry_time"] = None
                defaults["exit_time"] = None
            else:
                # Times are sticky: an evening exit-only save must not wipe the
                # morning's entry, and vice versa. Only a provided time writes.
                entry_time = _parse_time(entry.get("entryTime"))
                if entry_time is not None:
                    defaults["entry_time"] = entry_time
                exit_time = _parse_time(entry.get("exitTime"))
                if exit_time is not None:
                    defaults["exit_time"] = exit_time
            defaults["teacher"] = teacher
            defaults["employee"] = employee
            record, _ = StaffAttendance.objects.update_or_create(
                staff_id=staff_id,
                staff_type=staff_type,
                date=date,
                defaults=defaults,
            )
            created.append(record)
        return ok(
            _serialize_staff(created),
            message="Staff attendance saved",
            status=201 if created else 200,
        )


def _parse_time(value):
    if not value:
        return None
    import datetime

    try:
        return datetime.time.fromisoformat(str(value))
    except ValueError:
        return None


def Teacher_pick(public_id):
    from staff.models import Teacher

    teacher = Teacher.objects.filter(public_id=public_id).first()
    return teacher or Teacher.objects.filter(name=public_id).first()


def Employee_pick(public_id):
    from staff.models import Employee

    employee = Employee.objects.filter(public_id=public_id).first()
    return employee or Employee.objects.filter(name=public_id).first()