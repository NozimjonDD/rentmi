from rest_framework import serializers

from .models import File


class FileSerializer(serializers.ModelSerializer):
    """Read-only serializer for the File row.

    ``url`` is computed at serialization time so private files always get
    a fresh presigned URL with the configured TTL.
    """

    url = serializers.ReadOnlyField()

    class Meta:
        model = File
        fields = [
            "id",
            "original_name",
            "storage_key",
            "content_type",
            "size",
            "extension",
            "checksum",
            "is_public",
            "uploaded_by",
            "url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
