from django.conf import settings
from django.db import models

from core.models import PublicIdModel, StatusModel, TimeStampedModel


class Teacher(TimeStampedModel, StatusModel, PublicIdModel):
    object_prefix = "tch"
    class SalaryType(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        WEEKLY = "weekly", "Weekly"
        DAILY = "daily", "Daily"
        PER_CLASS = "per-class", "Per class"

    name = models.CharField(max_length=255, db_index=True)
    phone = models.CharField(max_length=20, blank=True)
    designation = models.CharField(max_length=128, blank=True)
    joining_date = models.DateField(null=True, blank=True)
    salary_type = models.CharField(
        max_length=20, choices=SalaryType.choices, default=SalaryType.MONTHLY
    )
    basic_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teacher_profile",
    )

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Employee(TimeStampedModel, StatusModel, PublicIdModel):
    object_prefix = "emp"
    class Type(models.TextChoices):
        TEACHER = "teacher", "Teacher"
        STAFF = "staff", "Staff"

    class SalaryType(models.TextChoices):
        FIXED = "fixed", "Fixed"
        PERCENT = "percent", "Percent"

    class Role(models.TextChoices):
        ACCOUNTANT = "accountant", "Accountant"
        ADMIN = "admin", "Admin"
        STAFF = "staff", "Staff"
        OTHER = "other", "Other"

    name = models.CharField(max_length=255, db_index=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    role = models.CharField(
        max_length=32, choices=Role.choices, default=Role.STAFF, blank=True
    )
    joining_date = models.DateField(null=True, blank=True)
    salary_type = models.CharField(
        max_length=20, choices=SalaryType.choices, default=SalaryType.FIXED
    )
    basic_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    type = models.CharField(
        max_length=20, choices=Type.choices, default=Type.STAFF, db_index=True
    )
    teacher = models.OneToOneField(
        Teacher,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee_profile",
    )

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Leave(TimeStampedModel, PublicIdModel):
    object_prefix = "lv"
    class Type(models.TextChoices):
        LEAVE = "leave", "Leave"
        CASUAL = "casual", "Casual"
        SICK = "sick", "Sick"
        SPECIAL = "special", "Special"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    teacher = models.ForeignKey(
        Teacher, on_delete=models.CASCADE, related_name="leaves", db_index=True
    )
    type = models.CharField(
        max_length=20, choices=Type.choices, default=Type.LEAVE
    )
    start_date = models.DateField()
    end_date = models.DateField()
    days = models.PositiveIntegerField()
    reason = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    salary_deductible = models.BooleanField(default=False)
    note = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-start_date",)

    def __str__(self):
        return f"{self.teacher.name} — {self.type} ({self.start_date})"

    def save(self, *args, **kwargs):
        if self.start_date and self.end_date:
            self.days = (self.end_date - self.start_date).days + 1
        super().save(*args, **kwargs)