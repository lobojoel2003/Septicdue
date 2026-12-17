from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path, reverse_lazy

from septicdue.core import views as core
from septicdue.registry import views as registry

urlpatterns = [
    path("", core.home, name="home"),
    path("dashboard/", core.dashboard, name="dashboard"),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(redirect_authenticated_user=True),
        name="login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "accounts/password/",
        auth_views.PasswordChangeView.as_view(success_url=reverse_lazy("password_change_done")),
        name="password_change",
    ),
    path(
        "accounts/password/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path("systems/", include("septicdue.registry.urls")),
    path("reports/", include("septicdue.service.urls")),
    path("provider/", include("septicdue.service.provider_urls")),
    path("queue/", include("septicdue.compliance.urls")),
    path("messages/", include("septicdue.notify.urls")),
    path("imports/", include("septicdue.imports.urls")),
    path("h/<str:token>/", registry.homeowner_status, name="homeowner_status"),
    path("lookup/", registry.homeowner_lookup, name="homeowner_lookup"),
    path("healthz", core.healthz, name="healthz"),
    path("version.json", core.version, name="version"),
    path("manifest.webmanifest", core.manifest, name="manifest"),
    path("sw.js", core.service_worker, name="service_worker"),
    path("offline/", core.offline, name="offline"),
    path("admin/", admin.site.urls),
]
