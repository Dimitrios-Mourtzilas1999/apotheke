import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def ensure_auth_user_tables(apps, schema_editor):
    """Create auth_user (+ M2M throughs) if missing.

    Databases provisioned with `migrate --fake-initial` while a custom user
    model was swapped in never got the real auth_user tables, even though the
    auth migrations are recorded as applied. On fresh databases auth.0001
    already created them, so this is a no-op there.
    """
    if "auth_user" in schema_editor.connection.introspection.table_names():
        return
    User = apps.get_model("auth", "User")
    schema_editor.create_model(User)


def repoint_legacy_user_fks(apps, schema_editor):
    """Repoint any leftover FKs from the legacy `users` table to `auth_user`.

    Tables created during the fake-initial era (socialaccount, admin_log,
    account_emailaddress, password_reset_otps, ...) have user_id constraints
    referencing `users`. The swappable `to=` in their migrations already
    resolves to auth.User in Django state, so no migration ever fixes the
    physical constraint — repoint them here. Rows were copied preserving ids,
    so all existing values are valid.
    """
    if schema_editor.connection.vendor != "mysql":
        return
    cursor = schema_editor.connection.cursor()
    cursor.execute(
        "SELECT table_name, column_name, constraint_name "
        "FROM information_schema.key_column_usage "
        "WHERE constraint_schema = DATABASE() AND referenced_table_name = 'users'"
    )
    for table, column, constraint in cursor.fetchall():
        schema_editor.execute(f"ALTER TABLE `{table}` DROP FOREIGN KEY `{constraint}`")
        schema_editor.execute(
            f"ALTER TABLE `{table}` ADD CONSTRAINT `{constraint}` "
            f"FOREIGN KEY (`{column}`) REFERENCES `auth_user` (`id`)"
        )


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
        # atomic=False required: these run DDL, and MySQL forbids DDL inside
        # the transaction RunPython would otherwise be wrapped in.
        migrations.RunPython(ensure_auth_user_tables, migrations.RunPython.noop, atomic=False),
        migrations.RunPython(copy_users_to_auth_user, migrations.RunPython.noop, atomic=False),
        migrations.RunPython(repoint_legacy_user_fks, migrations.RunPython.noop, atomic=False),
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
