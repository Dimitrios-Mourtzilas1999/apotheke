import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def copy_users_to_auth_user(apps, schema_editor):
    """Copy rows from the legacy Flask `users`/`roles` tables into `auth_user`.

    Ids are preserved so `password_reset_otps.user_id` stays valid. Legacy
    password hashes are carried over; LegacyPasswordBackend rehashes them to
    PBKDF2 on first login. `role='admin'` maps to is_staff + is_superuser.
    """
    cursor = schema_editor.connection.cursor()
    cursor.execute(
        """
        INSERT INTO auth_user
            (id, password, last_login, is_superuser, username,
             first_name, last_name, email, is_staff, is_active, date_joined)
        SELECT u.id, u.password, NULL,
               IF(r.role = 'admin', 1, 0),
               u.username, '', '',
               IFNULL(u.email, ''),
               IF(r.role = 'admin', 1, 0),
               1, NOW()
        FROM users u
        LEFT JOIN roles r ON u.role_id = r.id
        WHERE NOT EXISTS (SELECT 1 FROM auth_user au WHERE au.username = u.username)
        """
    )
    cursor.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM auth_user")
    next_id = cursor.fetchone()[0]
    cursor.execute(f"ALTER TABLE auth_user AUTO_INCREMENT = {next_id}")


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_user_email_passwordresetotp"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(copy_users_to_auth_user, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="passwordresetotp",
            name="user",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        # Remove the legacy models from Django's state only — the `users` and
        # `roles` tables are left in the database untouched for rollback/audit.
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(name="User"),
                migrations.DeleteModel(name="Role"),
            ],
        ),
    ]
