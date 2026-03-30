from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from django.conf import settings
from django.conf.urls.static import static
from agro_app.views import BotWidgetHTMLAPIView

def home(request):
    return JsonResponse({
        "message": "Welcome to Agro API",
        "status": "running",
        "endpoints": {
            "admin": "/admin/",
            "api": "/api/"
        }
    })

urlpatterns = [
    path("", home, name="home"),  # Root URL
    path("admin/", admin.site.urls),
    path("api/", include("agro_app.urls")),
    path("widget/bot", BotWidgetHTMLAPIView.as_view(), name="widget-bot"),
]

# Serve media files during development
# In production, configure Nginx/Apache to serve media files directly
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
