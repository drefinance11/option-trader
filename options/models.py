from django.db import models

class OptionData(models.Model):
    ticker = models.CharField(max_length=10)
    expiration_date = models.DateField()
    strike = models.FloatField()
    call_bid = models.FloatField(null=True, blank=True)
    call_ask = models.FloatField(null=True, blank=True)
    put_bid = models.FloatField(null=True, blank=True)
    put_ask = models.FloatField(null=True, blank=True)
    iv = models.FloatField(null=True, blank=True)  # Implied Volatility
    underlying_price = models.FloatField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('ticker', 'expiration_date', 'strike')
        ordering = ['expiration_date', 'strike']

    def __str__(self):
        return f"{self.ticker} {self.expiration_date} {self.strike}"

class Watchlist(models.Model):
    ticker = models.CharField(max_length=10, unique=True)
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.ticker

class ExpirySummary(models.Model):
    ticker = models.CharField(max_length=10, db_index=True)
    expiration_date = models.DateField()
    iv = models.FloatField()
    skew = models.FloatField()
    underlying_price = models.DecimalField(max_digits=10, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'options_expirysummary'
        unique_together = ('ticker', 'expiration_date')

class StrikeData(models.Model):
    # This links the strike to the summary
    summary = models.ForeignKey(ExpirySummary, on_delete=models.CASCADE, related_name='strikes')
    strike = models.DecimalField(max_digits=10, decimal_places=2)
    call_bid = models.FloatField(null=True)
    call_ask = models.FloatField(null=True)
    put_bid = models.FloatField(null=True)
    put_ask = models.FloatField(null=True)
    timestamp = models.DateTimeField(auto_now_add=True)