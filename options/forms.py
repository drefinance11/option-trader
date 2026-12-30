from django import forms

class OptionForm(forms.Form):
    ticker = forms.CharField(max_length=10, label='Stock Ticker')
    dte_min = forms.IntegerField(label='Min DTE', min_value=0)
    dte_max = forms.IntegerField(label='Max DTE', min_value=0)
    put_call = forms.ChoiceField(choices=[('call', 'Call'), ('put', 'Put'), ('both', 'Both')], label='Put/Call')
    risk_reward = forms.FloatField(label='Risk:Reward Ratio', min_value=0)
    spread_width = forms.FloatField(label='Spread Width', min_value=0)


class ApiConfigurationForm(forms.Form):
    webull_username = forms.CharField(
        max_length=254,
        required=False,
        label='Webull username',
    )
    webull_password = forms.CharField(
        required=False,
        label='Webull password',
        widget=forms.PasswordInput(render_value=False),
        help_text='Leave blank to keep the saved password.',
    )