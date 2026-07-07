from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("lms", "0005_course_price_payment"),
    ]

    operations = [
        migrations.AddField(
            model_name="course",
            name="updated_at",
            field=models.DateTimeField(
                auto_now=True,
                verbose_name="дата обновления",
            ),
        ),
    ]
