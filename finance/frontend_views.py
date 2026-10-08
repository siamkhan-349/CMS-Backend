"""Frontend-facing payments + salary API (bare routes, envelope-wrapped)."""

from datetime import date

from django.db.models import Q
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.status import HTTP_400_BAD_REQUEST
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from core.api import EnvelopeMixin, as_date_iso, as_datetime_iso, ok
from core.models import PaymentMethod
from staff.models import Employee, Leave, Teacher
from students.models import Student, student_pks

from .models import Payment, SalaryRecord


def compute_payment(amount, discount, paid, payment_date):
    due = max(0.0, float(amount) - float(discount) - float(paid))
    if due <= 0:
        status_value = "paid"
    elif float(paid) <= 0:
        status_value = "overdue" if str(payment_date) < date.today().isoformat() else "unpaid"
    else:
        status_value = "partial"
    return {"due": round(due, 2), "status": status_value}


def resolve_payment_method(value):
    if not value:
        return None
    normalized = str(value).strip().lower()
    method = (
        PaymentMethod.objects.filter(type=normalized).first()
        or PaymentMethod.objects.filter(label__iexact=value).first()
    )
    if not method:
        method = PaymentMethod.objects.create(
            label=str(value).title(), type=normalized, enabled=True
        )
    return method


def method_type_of(method):
    return method.type if method else "cash"


def next_receipt_number(payment_date, instance_id=None):
    prefix = f"RCP-{payment_date.replace('-', '')}-"
    seqs = [
        int(r.receipt_number[len(prefix):])
        for r in Payment.objects.filter(receipt_number__startswith=prefix)
        if r.receipt_number[len(prefix):].isdigit()
    ]
    nxt = max(seqs, default=0) + 1
    return f"{prefix}{nxt:03d}"


class PaymentFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    studentId = serializers.SerializerMethodField()
    studentName = serializers.SerializerMethodField()
    feeType = serializers.CharField(source="fee_type")
    amount = serializers.SerializerMethodField()
    discount = serializers.SerializerMethodField()
    paid = serializers.SerializerMethodField()
    due = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    paymentMethod = serializers.SerializerMethodField()
    paymentMethodLabel = serializers.SerializerMethodField()
    paymentDate = serializers.DateField(source="payment_date", format="%Y-%m-%d")
    paymentMonths = serializers.SerializerMethodField()
    collectorName = serializers.CharField(source="collector_name")
    collectorEmail = serializers.SerializerMethodField()
    receiptNumber = serializers.CharField(source="receipt_number")
    notes = serializers.CharField()
    studentTotal = serializers.SerializerMethodField()
    studentPaid = serializers.SerializerMethodField()
    studentDue = serializers.SerializerMethodField()
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id or f"pay_{obj.pk}"

    def get_studentId(self, obj):
        return str(obj.student_id)

    def get_studentName(self, obj):
        return obj.student.name

    def get_amount(self, obj):
        return float(obj.amount)

    def get_discount(self, obj):
        return float(obj.discount)

    def get_paid(self, obj):
        return float(obj.paid)

    def get_due(self, obj):
        return float(obj.due)

    def get_status(self, obj):
        return obj.status

    def get_paymentMethod(self, obj):
        return method_type_of(obj.payment_method)

    def get_paymentMethodLabel(self, obj):
        return obj.payment_method.label if obj.payment_method else ""

    def get_paymentMonths(self, obj):
        return obj.payment_months or []

    def get_collectorEmail(self, obj):
        return ""

    def get_studentTotal(self, obj):
        return float(obj.student.total_amount or 0)

    def get_studentPaid(self, obj):
        return float(obj.student.paid_amount or 0)

    def get_studentDue(self, obj):
        return float(obj.student.due_amount or 0)

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)

    def to_representation(self, obj):
        data = super().to_representation(obj)
        computed = compute_payment(
            data["amount"], data["discount"], data["paid"], data["paymentDate"]
        )
        data["due"] = computed["due"]
        data["status"] = computed["status"]
        return data


def apply_payment_filters(qs, params):
    search = params.get("search")
    if search:
        qs = qs.filter(
            Q(student__name__icontains=search)
            | Q(student_id__in=student_pks([search]))
            | Q(receipt_number__icontains=search)
        )
    if params.get("feeType"):
        qs = qs.filter(fee_type=params["feeType"])
    if params.get("status"):
        qs = qs.filter(status=params["status"])
    if params.get("studentId"):
        qs = qs.filter(student_id__in=student_pks([params["studentId"]]))
    if params.get("from"):
        qs = qs.filter(payment_date__gte=params["from"])
    if params.get("to"):
        qs = qs.filter(payment_date__lte=params["to"])
    return qs.order_by("-payment_date")


class PaymentViewSet(EnvelopeMixin, ModelViewSet):
    queryset = Payment.objects.select_related("student", "payment_method")
    serializer_class = PaymentFrontSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        return apply_payment_filters(self.queryset.all(), self.request.query_params)

    def list(self, request, *args, **kwargs):
        return ok(
            PaymentFrontSerializer(self.get_queryset(), many=True).data,
            message="Payments retrieved",
        )

    def _build(self, payload, skip_receipt=False):
        student_id = str(payload.get("studentId", "")).strip()
        student = Student.find(student_id)
        if not student:
            raise ValueError("Student not found")
        amount = float(payload.get("amount") or 0)
        discount = float(payload.get("discount") or 0)
        paid = float(payload.get("paid") or 0)
        payment_date = str(payload.get("paymentDate") or date.today().isoformat())
        computed = compute_payment(amount, discount, paid, payment_date)
        receipt = "" if skip_receipt else next_receipt_number(payment_date)
        return {
            "student": student,
            "fee_type": str(payload.get("feeType") or "monthly"),
            "amount": amount,
            "discount": discount,
            "paid": paid,
            "due": computed["due"],
            "status": computed["status"],
            "payment_method": resolve_payment_method(payload.get("paymentMethod") or "cash"),
            "payment_date": payment_date,
            "payment_months": payload.get("paymentMonths") or [],
            "collector_name": str(payload.get("collectorName") or "Admin"),
            "receipt_number": receipt,
            "notes": str(payload.get("notes") or ""),
        }

    def create(self, request, *args, **kwargs):
        try:
            fields = self._build(request.data)
        except ValueError as exc:
            return Response(
                {"success": False, "message": str(exc), "errors": {}},
                status=HTTP_400_BAD_REQUEST,
            )
        payment = Payment.objects.create(**fields)
        return ok(PaymentFrontSerializer(payment).data, message="Payment recorded", status=201)

    def update(self, request, *args, **kwargs):
        payment = self.get_object()
        payload = request.data
        if payload.get("paid") is not None:
            paid = float(payload["paid"])
            payment.paid = paid
            computed = compute_payment(
                payment.amount, payment.discount, paid, as_date_iso(payment.payment_date)
            )
            payment.due = computed["due"]
            payment.status = computed["status"]
        for key, value in payload.items():
            if key in ("id", "paid", "status", "due", "receiptNumber", "studentId", "createdAt", "updatedAt"):
                continue
            if key == "paymentMethod":
                payment.payment_method = resolve_payment_method(value)
            elif key == "paymentDate":
                payment.payment_date = value
            elif key == "paymentMonths":
                payment.payment_months = value or []
            elif key == "feeType":
                payment.fee_type = value
            elif key == "collectorName":
                payment.collector_name = value
            elif key == "notes":
                payment.notes = value
            else:
                setattr(payment, key, value)
        payment.save()
        return ok(PaymentFrontSerializer(payment).data, message="Payment updated")

    def destroy(self, request, *args, **kwargs):
        payment = self.get_object()
        payment.delete()
        return ok(None, message="Payment deleted")

    def bulk(self, request, *args, **kwargs):
        rows = request.data.get("records") or []
        created = []
        errors = []
        for index, row in enumerate(rows):
            row_number = index + 1
            try:
                student_id = str(row.get("studentId") or "").strip()
                if not student_id:
                    raise ValueError("studentId is required")
                student = Student.find(student_id)
                if not student:
                    raise ValueError("Student not found")
                payment_date = str(row.get("paymentDate") or "") or date.today().isoformat()
                fields = self._build(
                    {
                        "studentId": student_id,
                        "feeType": row.get("feeType") or "monthly",
                        "amount": row.get("amount"),
                        "discount": row.get("discount"),
                        "paid": row.get("paid"),
                        "paymentMethod": row.get("paymentMethod") or "cash",
                        "paymentDate": payment_date,
                        "collectorName": row.get("collectorName") or "Admin",
                        "notes": row.get("notes") or "",
                    }
                )
                if not fields["receipt_number"]:
                    fields["receipt_number"] = next_receipt_number(payment_date)
                payment = Payment.objects.create(**fields)
                created.append(PaymentFrontSerializer(payment).data)
            except ValueError as exc:
                errors.append({"row": row_number, "message": str(exc)})
        return ok({"created": created, "errors": errors}, message="Bulk payments created", status=201)


class PaymentMethodView(EnvelopeMixin, APIView):
    def get(self, request):
        methods = PaymentMethod.objects.filter(enabled=True).order_by("sort_order", "label")
        data = [
            {
                "id": f"pm_{m.pk}",
                "label": m.label,
                "value": m.type,
                "type": "card" if m.type in ("card", "online") else "mfs",
                "accountHolder": m.account_holder,
                "accountNumber": m.account_number,
                "instructions": m.instructions or f"Pay via {m.label}",
                "enabled": m.enabled,
                "sortOrder": m.sort_order,
            }
            for m in methods
        ]
        return ok(data, message="Payment methods retrieved")


class SalaryFrontSerializer(serializers.Serializer):
    id = serializers.SerializerMethodField()
    employeeId = serializers.SerializerMethodField()
    employeeName = serializers.SerializerMethodField()
    teacherId = serializers.SerializerMethodField()
    month = serializers.SerializerMethodField()
    year = serializers.IntegerField()
    basic = serializers.SerializerMethodField()
    allowance = serializers.SerializerMethodField()
    deduction = serializers.SerializerMethodField()
    bonus = serializers.SerializerMethodField()
    grossSalary = serializers.SerializerMethodField()
    netSalary = serializers.SerializerMethodField()
    status = serializers.CharField()
    attendanceDays = serializers.IntegerField(source="attendance_days")
    presentDays = serializers.IntegerField(source="present_days")
    absentDays = serializers.IntegerField(source="absent_days")
    lateDays = serializers.IntegerField(source="late_days")
    paymentDate = serializers.DateField(source="payment_date", required=False, allow_null=True, format="%Y-%m-%d")
    notes = serializers.CharField()
    createdAt = serializers.SerializerMethodField()
    updatedAt = serializers.SerializerMethodField()

    def get_id(self, obj):
        return obj.public_id or f"sal_{obj.pk}"

    def get_employeeId(self, obj):
        return obj.employee.public_id

    def get_employeeName(self, obj):
        return obj.employee.name

    def get_teacherId(self, obj):
        return obj.teacher.public_id if obj.teacher else ""

    def get_month(self, obj):
        return f"{obj.year}-{obj.month:02d}"

    def get_basic(self, obj):
        return float(obj.basic)

    def get_allowance(self, obj):
        return float(obj.allowance)

    def get_deduction(self, obj):
        return float(obj.deduction)

    def get_bonus(self, obj):
        return float(obj.bonus)

    def get_grossSalary(self, obj):
        return float(obj.gross_salary)

    def get_netSalary(self, obj):
        return float(obj.net_salary)

    def get_createdAt(self, obj):
        return as_datetime_iso(obj.created_at)

    def get_updatedAt(self, obj):
        return as_datetime_iso(obj.updated_at)


def parse_month(value, default_year=None, default_month=None):
    if value is None or value == "":
        return None, None
    text = str(value).strip()
    if len(text) >= 7 and text[4] == "-":
        try:
            return int(text[5:7]), int(text[0:4])
        except ValueError:
            pass
    try:
        return int(text), default_year
    except (TypeError, ValueError):
        try:
            suffix = text.lower()
            months = {name: i + 1 for i, name in enumerate([
                "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
            ])}
            if any(suffix.startswith(name) for name in months):
                return months[next(name for name in months if suffix.startswith(name))], default_year
        except (TypeError, ValueError):
            pass
    return None, None


def apply_salary_filters(qs, params):
    search = params.get("search")
    if search:
        qs = qs.filter(
            Q(employee__name__icontains=search) | Q(employee__public_id__icontains=search)
        )
    if params.get("employeeId"):
        qs = qs.filter(employee__public_id=params["employeeId"])
    if params.get("teacherId"):
        qs = qs.filter(teacher__public_id=params["teacherId"])
    month_value, year_value = parse_month(params.get("month"), None, None)
    if month_value is not None:
        qs = qs.filter(month=month_value)
    if params.get("year"):
        qs = qs.filter(year=int(params["year"]))
    if params.get("status"):
        qs = qs.filter(status=params["status"])
    return qs.order_by("-year", "-month")


class SalaryViewSet(EnvelopeMixin, ModelViewSet):
    queryset = SalaryRecord.objects.select_related("employee", "teacher")
    serializer_class = SalaryFrontSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        return apply_salary_filters(self.queryset.all(), self.request.query_params)

    def list(self, request, *args, **kwargs):
        return ok(
            SalaryFrontSerializer(self.get_queryset(), many=True).data,
            message="Salary sheets retrieved",
        )

    def _build(self, payload):
        employee = Employee.objects.filter(
            public_id=payload.get("employeeId", "")
        ).first()
        if not employee and payload.get("teacherId"):
            # Teachers are not employees until their first salary sheet: link
            # the existing row or provision one from the teacher's profile, so
            # the teacher detail page can jump straight into a sheet.
            teacher = Teacher.objects.filter(
                public_id=payload.get("teacherId")
            ).first()
            if not teacher:
                raise ValueError("Teacher not found")
            employee = getattr(teacher, "employee", None)
            if not employee:
                # Teacher pay is always a fixed amount (monthly/daily/per-class
                # are all fixed-amount schedules); the employee row only knows
                # fixed vs percent.
                salary_type = str(getattr(teacher, "salary_type", "") or "").strip()
                if salary_type == "percent":
                    salary_type = Employee.SalaryType.PERCENT
                else:
                    salary_type = Employee.SalaryType.FIXED
                try:
                    basic = float(getattr(teacher, "basic_salary", 0) or 0)
                except (TypeError, ValueError):
                    basic = 0
                employee = Employee.objects.create(
                    name=teacher.name,
                    phone=getattr(teacher, "phone", "") or "",
                    type=Employee.Type.TEACHER,
                    teacher=teacher,
                    joining_date=getattr(teacher, "joining_date", None),
                    salary_type=salary_type,
                    basic_salary=basic,
                )
        if not employee:
            raise ValueError("Employee not found")
        month_value, year_value = parse_month(
            payload.get("month"), None, None
        )
        if month_value is None:
            today = date.today()
            month_value, year_value = today.month, today.year
        basic = float(payload.get("basic") or 0)
        allowance = float(payload.get("allowance") or 0)
        deduction = float(payload.get("deduction") or 0)
        bonus = float(payload.get("bonus") or 0)
        gross = basic + allowance + bonus
        net = gross - deduction
        status_value = (
            "paid"
            if net > 0 and payload.get("paymentDate")
            else "approved"
            if net > 0
            else "pending"
        )
        return {
            "employee": employee,
            "teacher": employee.teacher,
            "month": month_value,
            "year": year_value or date.today().year,
            "basic": basic,
            "allowance": allowance,
            "deduction": deduction,
            "bonus": bonus,
            "gross_salary": gross,
            "net_salary": net,
            "status": status_value,
            "attendance_days": int(payload.get("attendanceDays") or 26),
            "present_days": int(payload.get("presentDays") or 24),
            "absent_days": int(payload.get("absentDays") or 2),
            "late_days": int(payload.get("lateDays") or 0),
            "payment_date": payload.get("paymentDate") or date.today(),
            "notes": str(payload.get("notes") or ""),
        }

    def create(self, request, *args, **kwargs):
        try:
            fields = self._build(request.data)
        except ValueError as exc:
            return Response(
                {"success": False, "message": str(exc), "errors": {}},
                status=HTTP_400_BAD_REQUEST,
            )
        salary = SalaryRecord.objects.create(**fields)
        return ok(SalaryFrontSerializer(salary).data, message="Salary sheet created", status=201)

    def update(self, request, *args, **kwargs):
        salary = self.get_object()
        payload = request.data
        for key, value in payload.items():
            if key in ("id", "createdAt", "updatedAt"):
                continue
            if key in ("employeeId", "teacherId"):
                continue
            if key == "month":
                month_value, year_value = parse_month(value, salary.year, salary.month)
                if month_value is not None:
                    salary.month = month_value
                if year_value:
                    salary.year = year_value
            elif key in ("basic", "allowance", "deduction", "bonus"):
                setattr(salary, key, value)
            elif key == "status":
                salary.status = value
            elif key in ("attendanceDays", "presentDays", "absentDays", "lateDays"):
                attr = {"attendanceDays": "attendance_days", "presentDays": "present_days", "absentDays": "absent_days", "lateDays": "late_days"}[key]
                setattr(salary, attr, int(value or 0))
            elif key == "paymentDate":
                salary.payment_date = value or None
            elif key == "notes":
                salary.notes = value
        salary.save()
        return ok(SalaryFrontSerializer(salary).data, message="Salary sheet updated")

    def destroy(self, request, *args, **kwargs):
        salary = self.get_object()
        salary.delete()
        return ok(None, message="Salary sheet deleted")

    def deductions(self, request):
        teacher_id = str(request.query_params.get("teacherId") or "")
        month_param = str(request.query_params.get("month") or "")
        month_value, year_value = parse_month(month_param, date.today().year, date.today().month)
        days = 0
        if month_value is not None and teacher_id:
            leaves = Leave.objects.filter(
                teacher__public_id=teacher_id,
                status="approved",
                salary_deductible=True,
                start_date__month=month_value,
            )
            days = sum(
                max(0, (leave.end_date - leave.start_date).days + 1) for leave in leaves
            )
        basic = 0.0
        salary = SalaryRecord.objects.filter(teacher__public_id=teacher_id).first()
        if salary:
            basic = float(salary.basic)
        per_day = basic / 30
        amount = round(days * per_day * 100) / 100
        return ok(
            {
                "teacherId": teacher_id,
                "month": month_param,
                "days": days,
                "perDay": round(per_day * 100) / 100,
                "amount": amount,
            },
            message="Salary deductions retrieved",
        )