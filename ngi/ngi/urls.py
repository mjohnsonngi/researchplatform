"""ngi URL configuration."""
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path('', RedirectView.as_view(url='/finder/', permanent=False)),
    path('finder/', include('finder.urls')),
    path('accounts/login/', auth_views.LoginView.as_view(), name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('ronto/', include('ronto.urls')),
    path('bantha/', include('bantha.urls')),
    path('sarlacc/', include('sarlacc.urls')),
    path('tauntaun/', include('tauntaun.urls')),
    path('admin/', admin.site.urls),
]
