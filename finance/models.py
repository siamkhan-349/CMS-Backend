from django.db import models

from core.models import PublicIdModel, TimeStampedModel


class Payment(TimeStampedModel, PublicIdModel):
    object_prefix = "pay"
    class FeeType(models.TextChoices):
        ADMISSION = "admission", "Admission"
        MONTHLY = "monthly", "Monthly"
        EXAM = "exam", "Exam"
        RE_REGISTRATION = "re-registration", "Re-Registration"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PAID = "paid", "Paid"
        PENDING = "pending", "Pending"
        PARTIAL = "partial", "Partial"
        CANCELLED = "cancelled", "Cancelled"

    student = models.ForeignKey(
        "students.Student",
        on_delete=models.CASCADE,
        related_name="payments",
        db_index=True,
    )
    fee_type = models.CharField(
        max_length=32, choices=FeeType.choices, default=FeeType.MONTHLY
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    due = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    payment_method = models.ForeignKey(
        "core.PaymentMethod",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )
    payment_date = models.DateField(db_index=True)
    collector_name = models.CharField(max_length=255, blank=True)
    receipt_number = models.CharField(max_length=64, unique=True)
    notes = models.TextField(blank=True)
    payment_months = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ("-payment_date",)
        indexes = [
            models.Index(fields=("student", "payment_date"), name="idx_payment_student_date"),
        ]

    def __str__(self):
        return f"{self.receipt_number} — {self.student.name} ({self.paid})"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.student.recalculate_fees()


class SalaryRecord(TimeStampedModel, PublicIdModel):
    object_prefix = "sal"
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        PROCESSING = "processing", "Processing"

    employee = models.ForeignKey(
        "staff.Employee",
        on_delete=models.CASCADE,
        related_name="salaries",
        db_index=True,
    )
    teacher = models.ForeignKey(
        "staff.Teacher",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="salaries",
        db_index=True,
    )
    month = models.PositiveSmallIntegerField()
    year = models.PositiveIntegerField()
    basic = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    allowance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deduction = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    bonus = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gross_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    attendance_days = models.PositiveIntegerField(default=0)
    present_days = models.PositiveIntegerField(default=0)
    absent_days = models.PositiveIntegerField(default=0)
    late_days = models.PositiveIntegerField(default=0)
    payment_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ("-year", "-month")
        constraints = [
            models.UniqueConstraint(
                fields=("employee", "month", "year"),
                name="unique_salary_per_employee_month",
            )
        ]

    def __str__(self):
        return f"{self.employee.name} — {self.month}/{self.year}"

    def save(self, *args, **kwargs):
        self.gross_salary = self.basic + self.allowance + self.bonus
        self.net_salary = self.gross_salary - self.deduction
        super().save(*args, **kwargs)