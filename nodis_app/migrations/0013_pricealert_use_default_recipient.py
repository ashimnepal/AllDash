from django.db import migrations, models


def preserve_recipient_choice(apps, schema_editor):
    PriceAlert = apps.get_model('nodis_app', 'PriceAlert')
    PriceAlert.objects.filter(recipient__isnull=False).update(use_default_recipient=False)


class Migration(migrations.Migration):

    dependencies = [
        ('nodis_app', '0012_pricealert_reached_direction'),
    ]

    operations = [
        migrations.AddField(
            model_name='pricealert',
            name='use_default_recipient',
            field=models.BooleanField(default=True),
        ),
        migrations.RunPython(preserve_recipient_choice, migrations.RunPython.noop),
    ]
