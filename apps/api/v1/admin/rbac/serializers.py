from rest_framework import serializers

from apps.rbac.models import Permission, Role, UserPermission


class PermissionSerializer(serializers.ModelSerializer):
    action = serializers.CharField(source="action.code")
    action_name = serializers.CharField(source="action.name")
    code = serializers.CharField(read_only=True)

    class Meta:
        model = Permission
        fields = ("id", "action", "action_name", "code", "status")


class ModuleSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ("id", "short_code", "name", "status", "sort_order", "permissions")

    def get_permissions(self, obj):
        # View'dagi Prefetch allaqachon is_deleted=False bilan cheklangan.
        return PermissionSerializer(obj.permissions.all(), many=True).data


class UserPermissionListSerializer(serializers.ModelSerializer):
    code = serializers.CharField(source="permission.code", read_only=True)
    permission_id = serializers.IntegerField(source="permission.id", read_only=True)

    class Meta:
        model = UserPermission
        fields = ("permission_id", "code", "status")


class UserRolesUpdateSerializer(serializers.Serializer):
    role_ids = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=True
    )

    def validate_role_ids(self, value):
        ids = set(value)
        existing = set(
            Role.objects.filter(id__in=ids, is_deleted=False).values_list(
                "id", flat=True
            )
        )
        missing = ids - existing
        if missing:
            raise serializers.ValidationError(
                f"Mavjud bo'lmagan rol id'lar: {sorted(missing)}"
            )
        return list(ids)


class UserPermissionUpdateSerializer(serializers.Serializer):
    permission_ids = serializers.ListField(
        child=serializers.IntegerField(), allow_empty=True
    )

    def validate_permission_ids(self, value):
        ids = set(value)
        existing = set(
            Permission.objects.filter(id__in=ids, is_deleted=False).values_list(
                "id", flat=True
            )
        )
        missing = ids - existing
        if missing:
            raise serializers.ValidationError(
                f"Mavjud bo'lmagan permission id'lar: {sorted(missing)}"
            )
        return list(ids)
