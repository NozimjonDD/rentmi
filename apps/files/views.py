import hashlib
import mimetypes
import uuid
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from .models import File
from .serializers import FileSerializer


def _truthy(value) -> bool:
    return str(value).lower() in ("true", "1", "yes", "on")


_FILE_PARAM = openapi.Parameter(
    "file",
    in_=openapi.IN_FORM,
    type=openapi.TYPE_FILE,
    required=True,
    description="Yuklanadigan fayl (multipart/form-data).",
)
_IS_PUBLIC_PARAM = openapi.Parameter(
    "is_public",
    in_=openapi.IN_FORM,
    type=openapi.TYPE_BOOLEAN,
    required=False,
    default=True,
    description=(
        "true → public bucket'ga (anonim o'qish). "
        "false → private bucket'ga (har get'da yangi presigned URL, 5 daq TTL)."
    ),
)


class FileUploadAPIView(generics.CreateAPIView):
    """POST /api/v1/files/upload/

    Multipart form-data with a single ``file`` field. Optional
    ``is_public`` field (default ``true``) decides which bucket the file
    lands in: the public bucket for ``true``, the private (presigned-URL
    only) bucket for ``false``.

    Returns the persisted File row including the database ID, storage
    key, and a usable URL.
    """

    serializer_class = FileSerializer
    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    @swagger_auto_schema(
        operation_id="files_upload",
        operation_description=(
            "Yangi faylni yuklaydi va metadata'ni qaytaradi. "
            "Storage backend `USE_S3_STORAGE` flagi va `is_public` qiymatiga "
            "qarab tanlanadi (public/private bucket yoki local FS)."
        ),
        tags=["FILES: Storage"],
        manual_parameters=[_FILE_PARAM, _IS_PUBLIC_PARAM],
        consumes=["multipart/form-data"],
        responses={201: FileSerializer()},
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"detail": "`file` field is required (multipart/form-data)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_public = _truthy(request.data.get("is_public", "true"))

        original_name = upload.name
        extension = Path(original_name).suffix.lower()
        content_type = (
            upload.content_type
            or mimetypes.guess_type(original_name)[0]
            or ""
        )

        # Stream-hash the upload so large files don't blow up memory.
        sha256 = hashlib.sha256()
        for chunk in upload.chunks():
            sha256.update(chunk)
        checksum = sha256.hexdigest()
        upload.seek(0)

        today = date.today()
        storage_key = (
            f"files/{today.year}/{today.month:02d}/{uuid.uuid4().hex}{extension}"
        )

        # Default storage = PublicMediaStorage when S3 is on, FileSystemStorage
        # otherwise. For private uploads we explicitly route to the private
        # bucket; in dev (USE_S3_STORAGE=False) we still go via default storage
        # since there is no separate "private" local FS path.
        backend = default_storage
        if not is_public and getattr(settings, "USE_S3_STORAGE", False):
            from apps.common.storages import PrivateMediaStorage
            backend = PrivateMediaStorage()

        actual_key = backend.save(storage_key, upload)

        file_obj = File.objects.create(
            original_name=original_name,
            storage_key=actual_key,
            content_type=content_type,
            size=upload.size,
            extension=extension,
            checksum=checksum,
            is_public=is_public,
            uploaded_by=request.user if request.user.is_authenticated else None,
        )

        serializer = self.get_serializer(file_obj)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class FileDetailAPIView(generics.RetrieveAPIView):
    """GET /api/v1/files/<id>/

    Returns the file's metadata together with a fresh URL. For private
    files the URL is a presigned link valid for the configured TTL.
    """

    serializer_class = FileSerializer
    permission_classes = [permissions.AllowAny]
    queryset = File.objects.filter(is_deleted=False)
    lookup_field = "pk"

    @swagger_auto_schema(
        operation_id="files_detail",
        operation_description=(
            "Fayl metadata'sini va yangi URL'ni qaytaradi. "
            "Private fayllar uchun har so'rovda yangi presigned URL "
            "generatsiya qilinadi (5 daq TTL)."
        ),
        tags=["FILES: Storage"],
        responses={200: FileSerializer()},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
