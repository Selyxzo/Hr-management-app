from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("recruitment", "0002_recruitmentemail_workflow_record_id_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="application",
            name="position",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="applications",
                to="recruitment.jobposition",
            ),
        ),
    ]
