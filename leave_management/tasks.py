from celery import shared_task

from leave_management.services.annual_leave_service import (
    allocate_current_year_annual_leave_balances,
)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def allocate_annual_leave_balances():
    return allocate_current_year_annual_leave_balances()
