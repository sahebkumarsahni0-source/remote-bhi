from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health_check(request):
    return JsonResponse({"status": "ok", "service": "remote-bhi-api", "version": "1.0.0"})


urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("admin/", admin.site.urls),
    # API v1
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/connections/", include("apps.connections.urls")),
    path("api/v1/signaling/", include("apps.signaling.urls")),
    path("api/v1/files/", include("apps.file_transfer.urls")),
    path("api/v1/subscriptions/", include("apps.subscriptions.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/admin-api/", include("apps.admin_panel.urls")),
    # OpenAPI / Swagger Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
