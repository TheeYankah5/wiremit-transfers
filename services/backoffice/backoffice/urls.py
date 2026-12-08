from django.contrib import admin
from django.http import JsonResponse
from django.urls import path

from ops.reports import reports

admin.site.site_header = "Wiremit back office"
admin.site.site_title = "Wiremit"
admin.site.index_title = "Operations"
admin.site.site_url = "/"

urlpatterns = [
    path("backoffice/health", lambda request: JsonResponse({"status": "ok"})),
    path("backoffice/reports/", admin.site.admin_view(reports), name="reports"),
    path("backoffice/", admin.site.urls),
]
