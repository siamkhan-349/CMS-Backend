"""Frontend-facing student API (bare routes, camelCase, envelope-wrapped)."""

import datetime
from decimal import Decimal

from django.db.models import Q
from rest_framework import serializers, status as http_status
from rest_framework.decorators import action, permission_classes
from rest_framework.filters import OrderingFilter
from rest_framework.permissions import AllowAny
from rest_framework.viewsets import ModelViewSet

from academics.models import Batch, Unit, Subject
from core.api import (EnvelopeMixin, EnvelopePagination, as_datetime_iso, ok)

from .models import Guardian, Student, StudentSubject, student_pks


def resolve_subject(label, unit=None):
    subject = Subject.objects.filter(label=label).first()
    if subject is None:
        subject = Subject.objects.create(
            label=label,
            category="subject",
            unit=unit,
            unit_name=unit.label if unit else "",
        )
    return subject


def _clean_roll(value):
    """A roll as the integer the column holds, or None for none/blank/unreadable."""
    if value in (None, "", "0"):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# Spreadsheets speak 1/0, single entry speaks words: map them first so a row
# marked 0 actually arrives inactive instead of silently falling back to active.
BULK_STATUS_ALIASES = {
    "1": "active",
    "true": "active",
    "yes": "active",
    "0": "inactive",
    "false": "inactive",
    "no": "inactive",
    "dropout": "left",
    "dropped": "left",
}


def _clean_date(value):
    """An ISO date (YYYY-MM-DD) or None for blank/unreadable.

    Returns a date, or raises ValueError with a human message for a non-blank
    value that cannot be read, so the row is reported instead of silently
    dropping the date.
    """
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.date.fromisoformat(text[:10])
    except ValueError:
        raise ValueError(f"Invalid date '{text}'. Use YYYY-MM-DD.")


def sync_student_subjects(student, subjects, unit=None):
    StudentSubject.objects.filter(student=student).delete()
    if isinstance(subjects, dict):
        for label, amount in subjects.items():
            subject = resolve_subject(label, unit)
            StudentSubject.objects.create(
                student=student,
                subject=subject,
                amount=Decimal(str(amount or 0)),
            )
    elif isinstance(subjects, list):
        # A bare list of names says nothing about money, so none is charged.
        # `Subject` holds the subjects a class teaches and the fees charged at
        # admission under one relation, and the catalogue price belongs to the
        # subject rather than to this student: stamping it here turned every
        # subject the student takes into debt they never agreed to. Prices
        # travel on the {label: amount} map, where somebody has actually
        # decided what this student owes.
        for label in subjects:
            subject = resolve_subject(label, unit)
            StudentSubject.objects.create(student=student, subject=subject, amount=0)


class FkPublicIdField(serializers.CharField):
    """CharField whose output reads a related object's public_id.

    The input stays keyed by the field name so create/update can pop it.
    """

    def __init__(self, fk_attr="", **kwargs):
        super().__init__(**kwargs)
        self.fk_attr = fk_attr

    def get_attribute(self, instance):
        obj = getattr(instance, self.fk_attr, None)
        if obj is None:
            return ""
        return getattr(obj, "public_id", None) or ""


class SubjectsField(serializers.JSONField):
    """Input is a {label: amount} map; the map for serialization is built manually."""

    def get_attribute(self, instance):
        return {}


class StudentFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    name = serializers.CharField(max_length=255)
    email = serializers.SerializerMethodField()
    dateOfBirth = serializers.DateField(
        source="date_of_birth", required=False, allow_null=True
    )
    gender = serializers.ChoiceField(choices=Student.Gender.choices)
    phone = serializers.CharField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    guardianName = serializers.CharField(required=False, allow_blank=True)
    guardianPhone = serializers.CharField(required=False, allow_blank=True)
    guardianPhone2 = serializers.CharField(required=False, allow_blank=True)
    instituteName = serializers.CharField(
        source="institute_name", required=False, allow_blank=True
    )
    roll = serializers.CharField(required=False, allow_blank=True)
    unitId = FkPublicIdField(fk_attr="unit", required=True)
    batchId = FkPublicIdField(fk_attr="batch", required=False, allow_blank=True)
    subjects = SubjectsField(required=False, default=list)
    admissionId = serializers.SerializerMethodField()
    status = serializers.ChoiceField(choices=Student.Status.choices)
    totalAmount = serializers.SerializerMethodField()
    paidAmount = serializers.SerializerMethodField()
    dueAmount = serializers.SerializerMethodField()
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_email(self, obj):
        return ""

    def get_id(self, obj):
        return str(obj.pk)

    def get_admissionId(self, obj):
        return f"adm_{obj.pk}"

    def get_totalAmount(self, obj):
        return float(obj.total_amount or 0)

    def get_paidAmount(self, obj):
        return float(obj.paid_amount or 0)

    def get_dueAmount(self, obj):
        return float(obj.due_amount or 0)

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data["subjects"] = {
            ss.subject.label: float(ss.amount or 0)
            for ss in obj.studentsubjects.select_related("subject")
        }
        guardian = getattr(obj, "guardian", None)
        if guardian:
            data["guardianName"] = guardian.name or ""
            data["guardianPhone"] = guardian.phone or ""
            data["guardianPhone2"] = guardian.phone2 or ""
        else:
            data["guardianName"] = ""
            data["guardianPhone"] = ""
            data["guardianPhone2"] = ""
        return data

    def validate_roll(self, value):
        if value in (None, "", "0"):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            raise serializers.ValidationError("Invalid roll.")

    def _unit_batch(self, unit_id, batch_id):
        unit = Unit.objects.filter(public_id=unit_id).first()
        if not unit:
            raise serializers.ValidationError({"unitId": "Invalid class."})
        batch = None
        if batch_id:
            batch = Batch.objects.filter(public_id=batch_id).first()
            if batch and batch.unit_id != unit.id:
                raise serializers.ValidationError(
                    {"batchId": "Batch does not belong to this class."}
                )
        return unit, batch

    def create(self, validated_data):
        unit_id = validated_data.pop("unitId")
        batch_id = validated_data.pop("batchId", "")
        subjects = validated_data.pop("subjects", []) or []
        guardian = {
            "name": validated_data.pop("guardianName", ""),
            "phone": validated_data.pop("guardianPhone", ""),
            "phone2": validated_data.pop("guardianPhone2", ""),
        }
        roll = validated_data.pop("roll", None)
        unit, batch = self._unit_batch(unit_id, batch_id)
        obj = Student.objects.create(
            unit=unit,
            batch=batch,
            roll=roll,
            **validated_data,
        )
        if any(guardian.values()):
            Guardian.objects.create(student=obj, **guardian)
        sync_student_subjects(obj, subjects, unit)
        obj.recalculate_fees()
        return obj

    def update(self, obj, validated_data):
        unit_id = validated_data.pop("unitId", None)
        batch_id = validated_data.pop("batchId", None)
        subjects = validated_data.pop("subjects", None)
        update_guardian = {
            "name": validated_data.pop("guardianName", None),
            "phone": validated_data.pop("guardianPhone", None),
            "phone2": validated_data.pop("guardianPhone2", None),
        }
        if unit_id is not None:
            unit, batch = self._unit_batch(unit_id, batch_id or "")
            obj.unit = unit
            obj.batch = batch
        if "roll" in validated_data:
            obj.roll = self.validate_roll(validated_data.pop("roll"))
        for key, value in validated_data.items():
            setattr(obj, key, value)
        obj.save()
        if any(update_guardian.values()):
            Guardian.objects.update_or_create(
                student=obj,
                defaults={
                    k: (v or "") for k, v in update_guardian.items() if v is not None
                },
            )
        if subjects is not None:
            sync_student_subjects(obj, subjects, obj.unit)
            obj.recalculate_fees()
        return obj


def apply_student_filters(qs, params):
    search = params.get("search")
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(phone__icontains=search)
        )
    unit_id = params.get("unitId")
    if unit_id:
        qs = qs.filter(unit__public_id=unit_id)
    batch_id = params.get("batchId")
    if batch_id:
        qs = qs.filter(batch__public_id=batch_id)
    if params.get("gender"):
        qs = qs.filter(gender=params["gender"])
    if params.get("status"):
        qs = qs.filter(status=params["status"])
    if str(params.get("hasDue") or "").lower() in ("1", "true", "yes"):
        qs = qs.filter(due_amount__gt=0)
    return qs


class StudentViewSet(EnvelopeMixin, ModelViewSet):
    queryset = (
        Student.objects.select_related("unit", "batch", "guardian")
        .prefetch_related("studentsubjects__subject")
        .order_by("unit__label", "batch__label", "roll")
    )
    serializer_class = StudentFrontSerializer
    pagination_class = EnvelopePagination
    lookup_field = "pk"
    # Newest-first for the dashboard's "recent students" (`?ordering=-created_at`).
    # Without the param the queryset's own order (class, batch, roll) stands,
    # so the students list page is untouched.
    filter_backends = [OrderingFilter]
    ordering_fields = ["created_at", "name", "roll", "due_amount"]

    def get_queryset(self):
        return apply_student_filters(self.queryset.all(), self.request.query_params)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Student created successfully", status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", True)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Student updated successfully")

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        return ok(None, message="Student deleted successfully")

    def bulk(self, request):
        """Create or update many students from one import.

        Rows are upserted by roll within the class: a centre re-imports a
        corrected sheet every exam season, and without the upsert a second import
        would either duplicate every student or have to be all-or-nothing. A row
        that cannot be read is reported against its row number and the rest still
        go in, because one bad phone number should not cost a whole import.
        """
        records = request.data.get("records") or []
        created = []
        updated = []
        errors = []
        for index, row in enumerate(records):
            row_number = index + 1
            try:
                if not isinstance(row, dict):
                    raise ValueError("Each record must be an object.")
                name = str(row.get("name") or "").strip()
                if not name:
                    raise ValueError("Student name is required.")
                unit, batch = self._bulk_unit_batch(row)
                roll = _clean_roll(row.get("roll"))
                student = None
                if roll is not None:
                    student = Student.objects.filter(unit=unit, roll=roll).first()
                if student is None:
                    student = Student(
                        unit=unit,
                        batch=batch,
                        roll=roll,
                        name=name,
                    )
                else:
                    student.name = name
                    student.batch = batch
                status = str(row.get("status") or "").strip().lower()
                # Spreadsheets speak 1/0: map them to words first, so a row
                # marked 0 actually arrives inactive instead of silently
                # falling back to active.
                status = BULK_STATUS_ALIASES.get(status, status)
                if status in Student.Status.values:
                    student.status = status
                gender = str(row.get("gender") or "").strip().lower()
                if gender in Student.Gender.values:
                    student.gender = gender
                fields = {
                    "phone": str(row.get("phone") or "").strip(),
                    "address": str(row.get("address") or "").strip(),
                    "institute_name": str(
                        row.get("instituteName", row.get("institute_name", ""))
                        or ""
                    ).strip(),
                }
                for field, value in fields.items():
                    if value:
                        setattr(student, field, value)
                # Single entry collects these optionally; bulk used to drop them.
                dob_raw = row.get("dateOfBirth", row.get("date_of_birth", ""))
                if str(dob_raw or "").strip():
                    student.date_of_birth = _clean_date(dob_raw)
                admission_raw = row.get(
                    "admissionDate", row.get("admission_date", "")
                )
                if str(admission_raw or "").strip():
                    student.admission_date = _clean_date(admission_raw)
                guardian_fields = {
                    "name": str(
                        row.get("guardianName", row.get("guardian_name", ""))
                        or ""
                    ).strip(),
                    "phone": str(
                        row.get("guardianPhone", row.get("guardian_phone", ""))
                        or ""
                    ).strip(),
                    "phone2": str(
                        row.get(
                            "guardianPhone2",
                            row.get("guardian_phone2", row.get("guardianphone2", "")),
                        )
                        or ""
                    ).strip(),
                }
                is_new = student.pk is None
                student.save()
                if any(guardian_fields.values()):
                    guardian, _ = Guardian.objects.get_or_create(student=student)
                    for field, value in guardian_fields.items():
                        if value:
                            setattr(guardian, field, value)
                    guardian.save()
                (created if is_new else updated).append(
                    StudentFrontSerializer(student).data
                )
            except ValueError as exc:
                errors.append({"row": row_number, "message": str(exc)})
            except serializers.ValidationError as exc:
                errors.append({"row": row_number, "message": str(exc.messages[0])})
        return ok(
            {"created": created, "updated": updated, "errors": errors},
            message=(
                f"{len(created)} student(s) added, {len(updated)} updated"
                + (f", {len(errors)} skipped" if errors else "")
            ),
            status=201 if created else 200,
        )

    def _bulk_unit_batch(self, row):
        unit = Unit.objects.filter(
            public_id=str(row.get("unitId") or "").strip()
        ).first()
        if not unit:
            raise ValueError("Class not found.")
        batch = None
        batch_id = str(row.get("batchId") or "").strip()
        if batch_id:
            batch = Batch.objects.filter(public_id=batch_id).first()
            if batch and batch.unit_id != unit.id:
                raise ValueError("Batch does not belong to this class.")
        return unit, batch

    @action(detail=False, methods=["post"])
    def bulk_status(self, request):
        """Set one status across many students in a single save.

        This is the flow a centre needs at the end of a year: when a whole class
        finishes or is dropped, every student on it changes at once, and doing it
        one edit form at a time is not a thing anybody can actually do.
        """
        new_status = str(request.data.get("status") or "").strip()
        if new_status not in Student.Status.values:
            raise serializers.ValidationError(
                {"status": "Choose one of: "
                + ", ".join(Student.Status.values) + "."}
            )
        raw_ids = request.data.get("studentIds")
        unit_id = str(request.data.get("unitId") or "").strip()
        batch_id = str(request.data.get("batchId") or "").strip()
        if not raw_ids and not unit_id:
            raise serializers.ValidationError(
                {"studentIds": "Pick students, or name a class to change."}
            )
        # A class-wide run covers exactly what the list shows: the same
        # status/gender/search boxes narrow the write, so the "N in scope"
        # count the page confirmed is the number the save hits.
        scope_filters = {
            "status": str(request.data.get("statusFilter") or "").strip(),
            "gender": str(request.data.get("gender") or "").strip(),
            "search": str(request.data.get("search") or "").strip(),
        }
        if scope_filters["status"] and scope_filters["status"] not in Student.Status.values:
            raise serializers.ValidationError(
                {"statusFilter": "Choose one of: " + ", ".join(Student.Status.values) + "."}
            )
        if scope_filters["gender"] and scope_filters["gender"] not in Student.Gender.values:
            raise serializers.ValidationError(
                {"gender": "Choose one of: " + ", ".join(Student.Gender.values) + "."}
            )

        targets = self._bulk_status_targets(raw_ids, unit_id, batch_id, scope_filters)
        # Counted before the write so the response can say how many actually
        # changed: a request that names 40 students of which 38 are already
        # completed has changed 0, and saying 40 would be a lie about the work.
        changed = [s for s in targets if s.status != new_status]
        for student in changed:
            student.status = new_status
        if changed:
            Student.objects.bulk_update(changed, ["status"])
        return ok(
            {
                "updated": len(changed),
                "unchanged": len(targets) - len(changed),
                "status": new_status,
            },
            message=(
                f"{len(changed)} student(s) marked {dict(Student.Status.choices)[new_status]}"
                + (
                    f", {len(targets) - len(changed)} already were"
                    if len(targets) - len(changed)
                    else ""
                )
            ),
        )

    def _bulk_status_targets(self, raw_ids, unit_id, batch_id, scope_filters=None):
        queryset = self.queryset.all()
        if raw_ids:
            ids = [str(i) for i in raw_ids if str(i).strip()]
            return list(self.queryset.filter(pk__in=student_pks(ids)).distinct())
        params = {"unitId": unit_id}
        if batch_id:
            params["batchId"] = batch_id
        for key, value in (scope_filters or {}).items():
            if value:
                params[key] = value
        return list(apply_student_filters(queryset, params))

    @action(detail=False, methods=["get"], permission_classes=[AllowAny])
    def demo(self, request):
        self.raw_response = True
        students = self.queryset[:6]
        from rest_framework.response import Response

        return Response(
            {
                "message": "This is a demo data",
                "students": [
                    {"id": str(s.pk), "name": s.name, "photo": ""} for s in students
                ],
            }
        )