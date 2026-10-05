from django.contrib import admin

from .models import Payment, SalaryRecord


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("receipt_number", "student", "fee_type", "amount", "paid", "due", "status", "payment_date", "collector_name")
    list_filter = ("status", "fee_type", "payment_method", "payment_date")
    search_fields = ("receipt_number", "student__name", "=student__id", "collector_name")
    date_hierarchy = "payment_date"


@admin.register(SalaryRecord)
class SalaryRecordAdmin(admin.ModelAdmin):
    list_display = ("employee", "teacher", "month", "year", "basic", "net_salary", "status", "payment_date")
    list_filter = ("status", "month", "year")
    search_fields = ("employee__name", "teacher__name")
