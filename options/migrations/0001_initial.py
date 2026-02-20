# Generated manually

from django.db import migrations, models

class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='OptionData',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('ticker', models.CharField(max_length=10)),
                ('expiration_date', models.DateField()),
                ('strike', models.FloatField()),
                ('call_bid', models.FloatField(blank=True, null=True)),
                ('call_ask', models.FloatField(blank=True, null=True)),
                ('put_bid', models.FloatField(blank=True, null=True)),
                ('put_ask', models.FloatField(blank=True, null=True)),
                ('iv', models.FloatField(blank=True, null=True)),
                ('underlying_price', models.FloatField()),
                ('timestamp', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'unique_together': {('ticker', 'expiration_date', 'strike')},
            },
        ),
    ]