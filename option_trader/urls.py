from django.contrib import admin
from django.urls import path, include
from options.views import VolatilitySkewChartJSONView


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('options.urls')),
    path('options/<str:ticker>/skew-json/', VolatilitySkewChartJSONView.as_view(), name='vol_skew_json'),
]