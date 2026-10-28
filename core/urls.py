from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.landing_page, name="landing"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("signup/", views.signup_view, name="signup"),
    path("readings/add/", views.add_reading, name="reading-add"),
    path("profile/", views.profile, name="profile"),
    path("billing/", views.billing_dashboard, name="billing-dashboard"),
    path("billing/<int:bill_id>/", views.bill_invoice, name="bill-invoice"),
    path("billing/<int:bill_id>/delete/", views.delete_bill, name="bill-delete"),
    path("404/", views.page_not_found, name="page-404"),
]