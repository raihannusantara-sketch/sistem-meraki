import os

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User


class Command(BaseCommand):
    help = (
        "Membuat user demo (admin, gudang, owner) secara idempotent "
        "menggunakan password dari variabel environment di .env."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        specs = [
            ("admin", User.Role.ADMIN, "DEMO_ADMIN_PASSWORD", True),
            ("gudang", User.Role.GUDANG, "DEMO_GUDANG_PASSWORD", False),
            ("owner", User.Role.OWNER, "DEMO_OWNER_PASSWORD", False),
        ]
        created_any = False
        for username, role, env_key, is_staff in specs:
            password = os.environ.get(env_key, "").strip()
            if not password:
                self.stdout.write(
                    self.style.WARNING(f"Lewati '{username}': {env_key} belum diisi di .env.")
                )
                continue
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "role": role,
                    "is_staff": is_staff,
                    "is_superuser": role == User.Role.ADMIN,
                    "is_active": True,
                },
            )
            if created:
                user.set_password(password)
                user.save()
                created_any = True
                self.stdout.write(self.style.SUCCESS(f"User '{username}' ({role}) dibuat."))
            else:
                self.stdout.write(f"User '{username}' sudah ada (tidak diubah).")

        if not created_any:
            self.stdout.write(
                "Tidak ada user baru dibuat. Anda juga bisa pakai 'python manage.py createsuperuser'."
            )
