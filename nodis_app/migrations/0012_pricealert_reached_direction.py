from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('nodis_app', '0011_pricealert_recipients_alter_alertrecipient_id_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='pricealert',
            name='triggered_direction',
            field=models.CharField(
                blank=True,
                choices=[('up', 'Crossed above'), ('down', 'Dropped below'), ('at', 'Reached')],
                max_length=4,
            ),
        ),
    ]
