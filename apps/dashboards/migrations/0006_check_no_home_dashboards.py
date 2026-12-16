from django.db import migrations

HOME = 10


def check_no_home_dashboards(apps, schema_editor):
    # 0004 removed the HOME choice without a data check. Rows still using it
    # fail to load (IntegerChoicesField can't convert 10), so refuse to migrate.
    # Raw SQL: filtering page=10 through the ORM would itself fail validation.
    ExternalDashboard = apps.get_model("dashboards", "ExternalDashboard")
    table = schema_editor.quote_name(ExternalDashboard._meta.db_table)
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(f"SELECT id, title FROM {table} WHERE page = %s ORDER BY id", [HOME])
        rows = cursor.fetchall()
    if rows:
        listing = ", ".join(f"{title!r} ({pk})" for pk, title in rows)
        raise RuntimeError(
            f"{len(rows)} external dashboard(s) still use the removed 'Home' page: {listing}. "
            f"Move them with SQL (the ORM can't filter on the removed value), e.g. "
            f"UPDATE {table} SET page = <new page> WHERE page = {HOME}; or delete them, then re-run migrate.",
        )


class Migration(migrations.Migration):

    dependencies = [
        ("dashboards", "0005_remove_operations_page_choice"),
    ]

    operations = [
        migrations.RunPython(check_no_home_dashboards, migrations.RunPython.noop),
    ]
