from django.db.models import Q
from django.views.generic import ListView

from accounts.models import User
from accounts.permissions import RoleRequiredMixin

from .models import AuditLog


class AuditLogListView(RoleRequiredMixin, ListView):
    model = AuditLog
    template_name = "audit/audit_list.html"
    context_object_name = "logs"
    paginate_by = 25
    allowed_roles = (User.Role.ADMIN, User.Role.OWNER)

    def get_queryset(self):
        qs = super().get_queryset().select_related("user")
        q = self.request.GET.get("q", "").strip()
        action = self.request.GET.get("action", "").strip()
        model_name = self.request.GET.get("model", "").strip()
        if q:
            qs = qs.filter(
                Q(username_snapshot__icontains=q)
                | Q(object_repr__icontains=q)
                | Q(model_name__icontains=q)
                | Q(object_id__icontains=q)
            )
        if action:
            qs = qs.filter(action=action)
        if model_name:
            qs = qs.filter(model_name__icontains=model_name)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["actions"] = AuditLog.Action.choices
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["selected_action"] = self.request.GET.get("action", "").strip()
        ctx["selected_model"] = self.request.GET.get("model", "").strip()
        return ctx
