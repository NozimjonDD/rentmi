from django.urls import path

from .views import FileDetailAPIView, FileUploadAPIView

app_name = "files"

urlpatterns = [
    path("upload/", FileUploadAPIView.as_view(), name="upload"),
    path("<int:pk>/", FileDetailAPIView.as_view(), name="detail"),
]
