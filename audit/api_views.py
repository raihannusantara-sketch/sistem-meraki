from rest_framework import viewsets

from accounts.permissions import IsAdminOrOwnerReadOnly

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("user").all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminOrOwnerReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        action = self.request.query_params.get("action")
        model_name = self.request.query_params.get("model")
        if action:
            qs = qs.filter(action=action)
        if model_name:
            qs = qs.filter(model_name__icontains=model_name)
        return qs
