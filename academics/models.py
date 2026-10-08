from django.db import models

from core.models import PublicIdModel, StatusModel, TimeStampedModel


class Unit(TimeStampedModel):
    label = models.CharField(max_length=255)
    public_id = models.CharField(max_length=64, unique=True, db_index=True)

    class Meta:
        # The model was ClassRoom once, and the table it lived in was renamed
        # with it rather than left behind under the old name.
        db_table = "academics_class_unit"
        ordering = ("label",)

    def __str__(self):
        return self.label


class Batch(TimeStampedModel, PublicIdModel):
    object_prefix = "fo_bat"

    label = models.CharField(max_length=255)
    unit = models.ForeignKey(
        Unit, on_delete=models.CASCADE, related_name="batches", db_index=True
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("unit", "label")
        constraints = [
            models.UniqueConstraint(
                fields=("unit", "label"), name="unique_batch_per_unit"
            )
        ]

    def __str__(self):
        return self.label


class Subject(TimeStampedModel, PublicIdModel):
    object_prefix = "fo_sub"

    class FeeType(models.IntegerChoices):
        SUBJECT = 1, "Subject"
        ADMISSION = 2, "Admission"
        OTHER = 3, "Other"

    category = models.CharField(max_length=64, blank=True, db_index=True)
    label = models.CharField(max_length=255)
    unit_name = models.CharField(max_length=255, blank=True)
    unit = models.ForeignKey(
        Unit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subjects",
    )
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    status = models.IntegerField(
        choices=FeeType.choices, default=FeeType.SUBJECT, db_index=True
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("label",)

    def __str__(self):
        return self.label


class Routine(TimeStampedModel, PublicIdModel):
    object_prefix = "rtn"
    class Day(models.TextChoices):
        SATURDAY = "Sat", "Saturday"
        SUNDAY = "Sun", "Sunday"
        MONDAY = "Mon", "Monday"
        TUESDAY = "Tue", "Tuesday"
        WEDNESDAY = "Wed", "Wednesday"
        THURSDAY = "Thu", "Thursday"
        FRIDAY = "Fri", "Friday"

    class RoutineType(models.TextChoices):
        REGULAR = "regular", "Regular"
        REVIEW = "review", "Review"
        EXTRA = "extra", "Extra"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    unit = models.ForeignKey(
        Unit, on_delete=models.CASCADE, related_name="routines", db_index=True
    )
    batch = models.ForeignKey(
        Batch,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="routines",
        db_index=True,
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="routines",
        db_index=True,
    )
    # One sitting can cover several subjects (e.g. four 10-mark MCQ papers in a
    # single 40-minute exam slot), so the rest travel here while `subject` stays
    # the primary one for clash messages and old readers.
    extra_subjects = models.JSONField(default=list, blank=True)
    teacher = models.ForeignKey(
        "staff.Teacher",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="routines",
        db_index=True,
    )
    # One exam often has several invigilators, so the rest travel here while
    # `teacher` stays the primary one for clash messages and old readers.
    extra_teachers = models.JSONField(default=list, blank=True)
    room = models.CharField(max_length=128, blank=True)
    # Exam routines belong to a named exam ("1st Term Exam", "Model Test 1") so
    # the timetable says which exam each sitting is part of. Class routines
    # leave this blank — their identity is the subject + batch + time.
    title = models.CharField(max_length=255, blank=True, default="")
    day = models.CharField(max_length=9, choices=Day.choices)
    # The calendar date this sitting happens on. Exams live on a date (not a
    # weekday); weekly classes leave it empty and repeat by `day`.
    date = models.DateField(null=True, blank=True, db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True
    )
    routine_type = models.CharField(
        max_length=20,
        choices=RoutineType.choices,
        default=RoutineType.REGULAR,
    )

    class Meta:
        ordering = ("day", "start_time")
        constraints = [
            models.UniqueConstraint(
                fields=("unit", "batch", "room", "day", "start_time"),
                name="unique_routine_slot",
            )
        ]

    @property
    def subject_labels(self):
        """Every subject this slot covers, primary first."""
        labels = [self.subject.label]
        for extra in self.extra_subjects or []:
            label = str(extra or "").strip()
            if label and label not in labels:
                labels.append(label)
        return labels

    @property
    def teacher_ids(self):
        """Every teacher on this slot, primary first, as public ids."""
        ids = [self.teacher.public_id] if self.teacher else []
        for extra in self.extra_teachers or []:
            pid = str(extra or "").strip()
            if pid and pid not in ids:
                ids.append(pid)
        return ids

    def __str__(self):
        return f"{', '.join(self.subject_labels)} — {self.day} {self.start_time}"