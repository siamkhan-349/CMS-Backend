"""Frontend-facing teacher/employee/leave API (bare routes, envelope-wrapped)."""

from datetime import datetime, timezone

from django.db.models import Q
from rest_framework import serializers, status as http_status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from core.api import EnvelopeMixin, EnvelopePagination, as_date_iso, as_datetime_iso, ok

from .models import Employee, Leave, Teacher


class TeacherFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    name = serializers.CharField(max_length=255)
    phone = serializers.CharField(required=False, allow_blank=True)
    email = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()
    designation = serializers.CharField(required=False, allow_blank=True)
    joiningDate = serializers.DateField(
        source="joining_date", required=False, allow_null=True
    )
    salaryType = serializers.CharField(source="salary_type", required=False, default="monthly")
    basicSalary = serializers.SerializerMethodField()
    status = serializers.ChoiceField(choices=Teacher.Status.choices)
    employeeId = serializers.SerializerMethodField()
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id

    def get_employeeId(self, obj):
        employee = getattr(obj, "employee", None)
        return employee.public_id if employee else ""

    def get_email(self, obj):
        employee = getattr(obj, "employee", None)
        user = getattr(employee, "user", None) if employee else None
        return getattr(user, "email", "") or ""

    def get_address(self, obj):
        employee = getattr(obj, "employee", None)
        return employee.address if employee else ""

    def get_basicSalary(self, obj):
        return f"{obj.basic_salary:.2f}"

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)

    def create(self, validated_data):
        return Teacher.objects.create(**validated_data)

    def update(self, obj, validated_data):
        for key, value in validated_data.items():
            setattr(obj, key, value)
        obj.save()
        return obj


class EmployeeFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    name = serializers.CharField(max_length=255)
    email = serializers.SerializerMethodField()
    phone = serializers.CharField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    role = serializers.CharField(required=False, allow_blank=True)
    joiningDate = serializers.DateField(
        source="joining_date", required=False, allow_null=True
    )
    salaryType = serializers.CharField(source="salary_type", required=False, default="fixed")
    basicSalary = serializers.SerializerMethodField()
    status = serializers.ChoiceField(choices=Employee.Status.choices)
    type = serializers.SerializerMethodField()
    teacherId = serializers.SerializerMethodField()
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id

    def get_email(self, obj):
        return getattr(getattr(obj, "user", None), "email", "") or ""

    def get_basicSalary(self, obj):
        return f"{obj.basic_salary:.2f}"

    def get_type(self, obj):
        return obj.type

    def get_teacherId(self, obj):
        return obj.teacher.public_id if obj.teacher else ""

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)

    def create(self, validated_data):
        return Employee.objects.create(**validated_data)

    def update(self, obj, validated_data):
        for key, value in validated_data.items():
            setattr(obj, key, value)
        obj.save()
        return obj


def apply_teacher_filters(qs, params):
    search = params.get("search")
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(phone__icontains=search)
            | Q(designation__icontains=search)
        )
    if params.get("designation"):
        qs = qs.filter(designation__icontains=params["designation"])
    return qs


class TeacherViewSet(EnvelopeMixin, ModelViewSet):
    queryset = Teacher.objects.select_related("employee").order_by("name")
    serializer_class = TeacherFrontSerializer
    pagination_class = EnvelopePagination
    lookup_field = "public_id"

    def get_queryset(self):
        return apply_teacher_filters(self.queryset.all(), self.request.query_params)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Teacher created successfully", status=201)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Teacher updated successfully")

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        return ok(None, message="Teacher deleted successfully")


def apply_employee_filters(qs, params):
    search = params.get("search")
    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(phone__icontains=search)
            | Q(role__icontains=search)
        )
    if params.get("type"):
        qs = qs.filter(type=params["type"])
    if params.get("role"):
        qs = qs.filter(role__icontains=params["role"])
    return qs


class StaffViewSet(EnvelopeMixin, ModelViewSet):
    queryset = Employee.objects.select_related("teacher", "user").order_by("name")
    serializer_class = EmployeeFrontSerializer
    pagination_class = EnvelopePagination
    lookup_field = "public_id"

    def get_queryset(self):
        qs = Employee.objects.filter(type="staff").select_related("teacher", "user")
        return apply_employee_filters(qs, self.request.query_params)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Staff created successfully", status=201)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Staff updated successfully")

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        return ok(None, message="Staff deleted successfully")


class EmployeeViewSet(EnvelopeMixin, ModelViewSet):
    queryset = Employee.objects.select_related("teacher", "user").order_by("name")
    serializer_class = EmployeeFrontSerializer
    lookup_field = "public_id"

    def list(self, request, *args, **kwargs):
        qs = apply_employee_filters(self.get_queryset(), request.query_params)
        return ok(EmployeeFrontSerializer(qs, many=True).data, message="Employees retrieved")


class LeaveFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField(read_only=True)
    teacherId = serializers.SerializerMethodField(read_only=True)
    teacherName = serializers.SerializerMethodField(read_only=True)
    type = serializers.CharField()
    startDate = serializers.DateField(source="start_date")
    endDate = serializers.DateField(source="end_date")
    days = serializers.IntegerField(read_only=True)
    reason = serializers.CharField(required=False, allow_blank=True)
    status = serializers.SerializerMethodField(read_only=True)
    salaryDeductible = serializers.BooleanField(
        source="salary_deductible", required=False, default=False
    )
    note = serializers.CharField(required=False, allow_blank=True)
    createdAt = serializers.SerializerMethodField()
    resolvedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id

    def get_teacherId(self, obj):
        return obj.teacher.public_id

    def get_teacherName(self, obj):
        return obj.teacher.name

    def get_status(self, obj):
        return obj.status

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_resolvedAt(self, obj):
        return as_datetime_iso(obj.resolved_at)

    def create(self, validated_data):
        return Leave.objects.create(**validated_data)

    def update(self, obj, validated_data):
        for key, value in validated_data.items():
            setattr(obj, key, value)
        obj.save()
        return obj


class LeaveViewSet(EnvelopeMixin, ModelViewSet):
    queryset = Leave.objects.select_related("teacher").order_by("-start_date")
    serializer_class = LeaveFrontSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        qs = self.queryset.all()
        if self.request.query_params.get("teacherId"):
            qs = qs.filter(teacher__public_id=self.request.query_params["teacherId"])
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs

    def create(self, request, *args, **kwargs):
        teacher = Teacher.objects.filter(
            public_id=request.data.get("teacherId", "")
        ).first()
        if not teacher:
            return Response(
                {"success": False, "message": "Invalid teacher.", "errors": {}},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        serializer = self.get_serializer(
            data={**request.data, "teacher": teacher}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Leave request created", status=201)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return ok(serializer.data, message="Leave updated")

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return ok(None, message="Leave deleted successfully")

    @action(detail=True, methods=["put"], url_path="approve")
    def approve(self, request, public_id=None):
        leave = self.get_object()
        serializer = self.get_serializer(leave, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        leave = serializer.save(status="approved", resolved_at=datetime.now(timezone.utc))
        return ok(LeaveFrontSerializer(leave).data, message="Leave approved")

    @action(detail=True, methods=["put"], url_path="reject")
    def reject(self, request, public_id=None):
        leave = self.get_object()
        serializer = self.get_serializer(leave, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        leave = serializer.save(status="rejected", resolved_at=datetime.now(timezone.utc))
        return ok(LeaveFrontSerializer(leave).data, message="Leave rejected")