"""ngi URL configuration."""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path('', RedirectView.as_view(url='/admin/', permanent=False)),
    path('ronto/', include('ronto.urls')),
    path('bantha/', include('bantha.urls')),
    path('sarlacc/', include('sarlacc.urls')),
    path('tauntaun/', include('tauntaun.urls')),
    path('admin/', admin.site.urls),
]
