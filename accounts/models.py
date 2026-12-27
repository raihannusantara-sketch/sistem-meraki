from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        GUDANG = "gudang", "Gudang"
        OWNER = "owner", "Owner"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.GUDANG,
        db_index=True,
    )
    phone = models.CharField(max_length=30, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["username"]
        verbose_name = "User"
        verbose_name_plural = "Users"

    @property
    def is_admin_role(self) -> bool:
        return self.is_superuser or self.role == self.Role.ADMIN

    @property
    def is_gudang_role(self) -> bool:
        return self.role == self.Role.GUDANG

    @property
    def is_owner_role(self) -> bool:
        return self.role == self.Role.OWNER

    def has_any_role(self, roles) -> bool:
        if not self.is_authenticated or not self.is_active:
            return False
        if self.is_superuser:
            return True
        return self.role in roles

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
