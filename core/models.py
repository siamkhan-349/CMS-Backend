import uuid

from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PublicIdModel(models.Model):
    """Mixin that adds a stable, non-integer public id used by the frontend."""

    object_prefix = "obj"
    public_id = models.CharField(
        max_length=64, unique=True, db_index=True, null=True, blank=True
    )

    class Meta:
        abstract = True
        indexes = [models.Index(fields=["public_id"])]

    def save(self, *args, **kwargs):
        if not self.public_id:
            self.public_id = f"{self.object_prefix}_{uuid.uuid4().hex[:10]}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.public_id


class StatusModel(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True
    )

    class Meta:
        abstract = True


class SystemConfig(TimeStampedModel):
    class InstituteType(models.TextChoices):
        COACHING = "coaching", "Coaching"
        SCHOOL = "school", "School"
        COLLEGE = "college", "College"
        OTHERS = "others", "Others"

    class ResultSmsMode(models.TextChoices):
        """When a result is allowed to reach a guardian.

        The two modes answer one question the institute has to decide for
        itself: is a result that a teacher has only just entered a fact that may
        go out, or is it a number somebody has to sign off on first?
        """

        AFTER_PUBLISH = "after_publish", "After publish"
        PER_STUDENT = "per_student", "Per student"

    platform_name = models.CharField(max_length=255)
    support_email = models.EmailField(blank=True)
    default_seat_limit = models.PositiveIntegerField(default=0)
    invite_only = models.BooleanField(default=False)
    maintenance_mode = models.BooleanField(default=False)
    institute_type = models.CharField(
        max_length=20,
        choices=InstituteType.choices,
        default=InstituteType.COACHING,
    )
    # `after_publish` is the default because it is the mode that cannot be
    # regretted: a result that went out before anybody read it cannot be taken
    # back from a guardian's phone. `per_student` trades that for immediacy and
    # is an explicit choice the platform makes.
    result_sms_mode = models.CharField(
        max_length=20,
        choices=ResultSmsMode.choices,
        default=ResultSmsMode.AFTER_PUBLISH,
    )
    # Which template `per_student` texts. Held as the template's public id
    # rather than a foreign key so `core` does not have to know about `sms` at
    # import time, and so a deleted template leaves the setting readable instead
    # of raising on every read of the config.
    result_sms_template_id = models.CharField(max_length=64, blank=True)
    # Whether the coaching admin gets the Filter Options page. Some centres ask
    # the platform team to configure every filter for them and want no filter
    # page in the admin panel at all — then only the super admin can reach it.
    # On by default so existing installs keep the page they already have.
    admin_filters_enabled = models.BooleanField(default=True)
    # The coaching's day start (HH:MM), used as the default entry time on the
    # payroll attendance roster. Empty means no default.
    class_start_time = models.TimeField(null=True, blank=True)
    # Weekly off days (["friday"], ["friday", "saturday"], or []). Null means
    # the default (Friday); an explicit empty list means no weekly off day.
    weekly_off_days = models.JSONField(null=True, blank=True)

    class Meta:
        verbose_name = "System Config"
        verbose_name_plural = "System Configs"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return self.platform_name


class SmsBalance(TimeStampedModel):
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    used = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        verbose_name = "SMS Balance"
        verbose_name_plural = "SMS Balances"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def remaining(self):
        return self.total - self.used

    def __str__(self):
        return f"SMS Balance: {self.remaining}"


class Module(TimeStampedModel, StatusModel):
    class Category(models.TextChoices):
        ACADEMIC = "academic", "Academic"
        ADMIN = "admin", "Admin"
        FINANCE = "finance", "Finance"
        COMMUNICATION = "communication", "Communication"
        SCANNING = "scanning", "Scanning"

    key = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    category = models.CharField(
        max_length=32, choices=Category.choices, default=Category.ACADEMIC
    )
    base_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    is_mandatory = models.BooleanField(default=False)
    dependencies = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Subscription(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        CANCELLED = "cancelled", "Cancelled"

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        db_index=True,
    )
    enabled_modules = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return f"Subscription ({self.status})"


class FilterOption(TimeStampedModel, PublicIdModel):
    object_prefix = "fo"
    class Category(models.TextChoices):
        CLASS = "class", "Class"
        BATCH = "batch", "Batch"
        SUBJECT = "subject", "Subject"
        OTHER = "other", "Other"

    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        db_index=True,
    )
    label = models.CharField(max_length=255)
    value = models.CharField(max_length=64)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("category", "label")
        constraints = [
            models.UniqueConstraint(
                fields=("category", "value"), name="unique_filter_option"
            )
        ]

    def __str__(self):
        return f"{self.category}: {self.label}"


class PaymentMethod(TimeStampedModel):
    class Type(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank"
        BKASH = "bkash", "bKash"
        NOJOKH = "nojokh", "Nagad"
        MOBILE = "mobile", "Mobile"

    label = models.CharField(max_length=255)
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.CASH)
    account_holder = models.CharField(max_length=255, blank=True)
    account_number = models.CharField(max_length=64, blank=True)
    instructions = models.TextField(blank=True)
    enabled = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("sort_order", "label")

    def __str__(self):
        return self.label