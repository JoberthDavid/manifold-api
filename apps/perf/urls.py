from django.urls import path

from apps.perf.api import ClientTimingView

urlpatterns = [
    path("client/", ClientTimingView.as_view(), name="perf-client"),
]
