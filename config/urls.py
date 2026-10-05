from django.contrib import admin
from django.urls import include, path

from .views import ApiListView

urlpatterns = [
    path('', include('config.api_urls')),
    path('test/', ApiListView.as_view(), name='api-test'),
    path('admin/', admin.site.urls),
    path('api/auth/', include('accounts.urls')),
    path('api/', include('students.urls')),
]
