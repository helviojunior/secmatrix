"""Create the initial super-admin on first startup.

Runs from the container entrypoint after migrations. It is a no-op once any
admin account exists, so it only fires on a fresh install.

The account is created **without a password and without an MFA secret**:

    Name : Admin
    Email: admin@matrix
    Password: (none)
    MFA secret: (empty)

Nothing is printed here. The operator completes the account from the ``/setup``
page using the per-boot setup token (see ``services/setup_token.py``), which is
logged by the serving process on every boot while the admin has no password.
"""

from django.core.management.base import BaseCommand

from secmatrix.models import User


class Command(BaseCommand):
    help = "Create the initial super-admin on first startup (no-op afterwards)."

    def handle(self, *args, **options):
        if User.objects.filter(is_admin=True).exists():
            self.stdout.write("Super-admin already exists; nothing to do.")
            return

        user = User(
            email="admin@matrix",
            first_name="Admin",
            is_admin=True,
            is_superuser=True,
            is_active=True,
        )
        # No usable password: the operator sets it from the /setup page.
        user.set_unusable_password()
        # otp_key is auto-filled in User.save() when blank; force it empty so the
        # MFA secret is only minted (per refresh, in-session) during /setup and
        # persisted together with the password.
        user.otp_key = ""
        user.save()
        User.objects.filter(pk=user.pk).update(otp_key="")

        self.stdout.write(
            "Super-admin 'admin@matrix' created without a password. "
            "Complete it from the /setup page using the setup token printed in "
            "the application logs."
        )
