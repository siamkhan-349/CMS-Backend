from django.db import models

from core.models import StatusModel, TimeStampedModel


def student_pks(values):
    """The numeric ids inside a mixed list.

    A request names students by number now, but a stale link or a hand-written
    body still arrives carrying something else, and comparing a foreign key
    against a non-number raises rather than simply matching nothing. Filtering
    the list down first keeps a bad token a miss instead of a 500.
    """
    pks = []
    for value in values:
        text = str(value or "").strip()
        if text.isdigit():
            pks.append(int(text))
    return pks


class Student(TimeStampedModel, StatusModel):
    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        COMPLETED = "completed", "Completed"
        # Stored as "left", read as "Dropout" everywhere it is shown: the word is
        # about leaving for good, not about a chair.
        LEFT = "left", "Dropout"

    name = models.CharField(max_length=255, db_index=True)
    gender = models.CharField(
        max_length=10, choices=Gender.choices, default=Gender.MALE
    )
    date_of_birth = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    roll = models.PositiveIntegerField(null=True, blank=True)
    unit = models.ForeignKey(
        "academics.Unit",
        on_delete=models.CASCADE,
        related_name="students",
        db_index=True,
    )
    batch = models.ForeignKey(
        "academics.Batch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
        db_index=True,
    )
    institute_name = models.CharField(max_length=255, blank=True)
    admission_date = models.DateField(null=True, blank=True)
    subjects = models.ManyToManyField(
        "academics.Subject", through="StudentSubject", related_name="students"
    )
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    due_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ("unit", "batch", "roll")
        constraints = [
            models.UniqueConstraint(
                fields=("unit", "batch", "roll"),
                name="unique_student_roll",
            )
        ]
        indexes = [
            models.Index(fields=("unit", "batch"), name="idx_student_class_batch"),
        ]

    def __str__(self):
        return f"Student #{self.pk} — {self.name}"

    @classmethod
    def find(cls, value, unit_id=None):
        """The student an incoming id names, or None for anything that names none.

        Ids are numbers now, but a stale link or a hand-typed body still arrives
        carrying `stu_xxxx` or a word, and asking the database for a foreign key
        that is not a number raises instead of simply finding nothing. Checking
        first turns a bad token into an ordinary miss. Passing `unit_id` also
        pins the match to one class, for the places that grade on its behalf.
        """
        text = str(value or "").strip()
        if not text.isdigit():
            return None
        queryset = cls.objects.filter(pk=int(text))
        if unit_id is not None:
            queryset = queryset.filter(unit_id=unit_id)
        return queryset.first()

    def set_subject_amounts(self, amounts_map):
        from academics.models import Subject

        StudentSubject.objects.filter(student=self).delete()
        for subject_label, amount in amounts_map.items():
            subject = Subject.objects.filter(label=subject_label).first()
            if subject:
                StudentSubject.objects.create(
                    student=self, subject=subject, amount=amount
                )

    def recalculate_fees(self):
        from django.db.models import Sum

        from finance.models import Payment

        self.total_amount = self.studentsubjects.aggregate(s=Sum("amount"))["s"] or 0
        # A collection counts toward the balance whether the receipt closed the
        # row (paid) or only part of it (partial). Only cancelled/pending rows
        # carry no money, so only those are left out.
        paid = Payment.objects.filter(
            student=self, status__in=[Payment.Status.PAID, Payment.Status.PARTIAL]
        ).aggregate(s=Sum("paid"))["s"] or 0
        self.paid_amount = paid
        self.due_amount = self.total_amount - self.paid_amount
        self.save(update_fields=["total_amount", "paid_amount", "due_amount"])


class StudentSubject(TimeStampedModel):
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name="studentsubjects"
    )
    subject = models.ForeignKey(
        "academics.Subject",
        on_delete=models.CASCADE,
        related_name="studentsubjects",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("student", "subject"), name="unique_student_subject"
            )
        ]

    def __str__(self):
        return f"{self.student.name} — {self.subject.label}"


class Guardian(TimeStampedModel):
    student = models.OneToOneField(
        Student, on_delete=models.CASCADE, related_name="guardian"
    )
    name = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    phone2 = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return f"{self.name} ({self.student.name})"