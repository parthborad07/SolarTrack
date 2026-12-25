from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.landing_page, name="landing"),
    path("post-login/", views.post_login_redirect, name="post-login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("signup/", views.signup_view, name="signup"),
    path("readings/add/", views.add_reading, name="reading-add"),
    path("readings/<int:reading_id>/edit/", views.edit_reading, name="reading-edit"),
    path("profile/", views.profile, name="profile"),
    path("rent/", views.rent_sheet, name="rent-sheet"),
    path("rent/<int:entry_id>/edit/", views.edit_rent_entry, name="rent-edit"),
    path("rent/<int:entry_id>/delete/", views.delete_rent_entry, name="rent-delete"),
    path("rent/viewers/create/", views.create_rent_viewer, name="rent-viewer-create"),
    path("rent/viewers/<int:viewer_id>/delete/", views.delete_rent_viewer, name="rent-viewer-delete"),
    path("rent/deposit/", views.update_rent_deposit, name="rent-deposit"),
    path("billing/", views.billing_dashboard, name="billing-dashboard"),
    path("billing/<int:bill_id>/", views.bill_invoice, name="bill-invoice"),
    path("billing/<int:bill_id>/delete/", views.delete_bill, name="bill-delete"),
    path("404/", views.page_not_found, name="page-404"),
]