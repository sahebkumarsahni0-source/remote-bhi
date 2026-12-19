import os
from django.core.management.base import BaseCommand
from apps.accounts.models import User


class Command(BaseCommand):
    help = "Ensure the primary owner email has SUPER_ADMIN & unlimited free access."

    def handle(self, *args, **options):
        email = os.environ.get("SUPER_ADMIN_EMAIL", "sahebkumarsahni0@gmail.com").strip().lower()
        new_password = os.environ.get("SUPER_ADMIN_PASSWORD", "").strip()

        user = User.objects.filter(email__iexact=email).first()
        if not user and new_password:
            user = User.objects.create_superuser(
                email=email,
                password=new_password,
                role=User.Role.SUPER_ADMIN,
            )
            self.stdout.write(self.style.SUCCESS(f"Created SUPER_ADMIN user {email}"))
            return

        if user:
            changed = []
            if not user.is_staff:
                user.is_staff = True
                changed.append("is_staff")
            if not user.is_superuser:
                user.is_superuser = True
                changed.append("is_superuser")
            if user.role != User.Role.SUPER_ADMIN:
                user.role = User.Role.SUPER_ADMIN
                changed.append("role")
            if new_password:
                user.set_password(new_password)
                changed.append("password")
            if changed:
                user.save(update_fields=changed)
            self.stdout.write(self.style.SUCCESS(f"Admin access active for {user.email}"))
        else:
            self.stdout.write(self.style.WARNING(f"User {email} not registered yet; register in app first."))
