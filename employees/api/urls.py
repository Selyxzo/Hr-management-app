from django.urls import path

from employees.api.views import (
    EmployeeListCreateView,
    EmployeeDetailView,
    EmployeeStatusView,
    EmployeeCVUploadView,
)


urlpatterns = [
    path(
        "",
        EmployeeListCreateView.as_view(),
        name="employee-list-create"
    ),

    path(
        "<int:employee_id>/",
        EmployeeDetailView.as_view(),
        name="employee-detail"
    ),

    path(
        "<int:employee_id>/status/",
        EmployeeStatusView.as_view(),
        name="employee-status"
    ),
    path(
        "<int:employee_id>/cv-attachments/",
        EmployeeCVUploadView.as_view(),
        name="employee-cv-upload"
    ),
]