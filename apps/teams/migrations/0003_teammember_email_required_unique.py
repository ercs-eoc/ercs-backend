import django.db.models.functions.text
from django.db import migrations, models
from django.db.models.functions import Lower


def check_emails(apps, schema_editor):
    # Emails can't be made up or merged automatically, so stop with the rows to fix.
    # Member ids rather than emails, to keep personal data out of deploy logs.
    TeamMember = apps.get_model("teams", "TeamMember")
    is_missing = models.Q(email__isnull=True) | models.Q(email="")
    missing = TeamMember.objects.filter(is_missing).values_list("id", flat=True)
    problems = [f"no email: {pk}" for pk in missing]

    ids_by_email = {}
    members = TeamMember.objects.exclude(is_missing).annotate(lemail=Lower("email"))
    for pk, email in members.values_list("id", "lemail"):
        ids_by_email.setdefault(email, []).append(str(pk))
    problems += [f"same email: {', '.join(ids)}" for ids in ids_by_email.values() if len(ids) > 1]

    if problems:
        raise RuntimeError("Team members need a unique email before migrating: " + "; ".join(problems))


class Migration(migrations.Migration):

    dependencies = [
        ('teams', '0002_backfill_and_require_teammember_sex'),
    ]

    operations = [
        migrations.RunPython(check_emails, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='teammember',
            name='email',
            field=models.EmailField(max_length=254),
        ),
        migrations.AddConstraint(
            model_name='teammember',
            constraint=models.UniqueConstraint(django.db.models.functions.text.Lower('email'), name='teammember_email_ci_unique', violation_error_message='A team member with this email already exists.'),
        ),
    ]
