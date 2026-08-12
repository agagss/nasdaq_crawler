# forms.py
from django import forms
from django_select2.forms import Select2Widget
from django_select2 import forms as s2forms
from .models import *

from datetime import date

# ---option---
class ArbitrageForm(forms.Form):
    stock_id = forms.ChoiceField(choices=[('', '-- Select --')], label="Select a stock",
                                    required=True)
    expiration = forms.ChoiceField(choices=[('', '-- Select --')], label="Select an expiration date",
                                        required=False)
    total_position = forms.IntegerField(label="Total position", min_value=3,
                                        required=False)


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        options = NasdaqOption.objects.values_list('stock_id', flat=True).distinct()
        self.fields['stock_id'].choices = [('', '-- Select --')] + [(v, v) for v in options]

        if self.is_bound:
            stock_id = self.data.get('stock_id')
            if stock_id:
                self.fields['expiration'].choices = [(v,v) for v in 
                                                        NasdaqOption.objects.filter(
                                                            stock_id=stock_id
                                                        ).values_list('expiration', flat=True).distinct()]


# ---stock---
class KlineForm(forms.Form):

    stock_id = forms.ChoiceField(
        widget=Select2Widget,
        label="Select a stock",
        required=True
    )
    
    start_date = forms.DateField(
        label="Select start date",
        widget=forms.DateInput(
            attrs={
                "type": "date",  # HTML5 date picker
                "class": "form-control"
            }
        ),
        required=True
    )
    end_date = forms.DateField(
        label="Select end date",
        widget=forms.DateInput(
            attrs={
                "type": "date",  # HTML5 date picker
                "class": "form-control"
            }
        ),
        required=True
    )
    SCALE_CHOICES = [
        ('daily',   'Daily'),
        ('weekly',  'Weekly'),
        ('monthly', 'Monthly'),
        ('yearly',  'Yearly'),
    ]
    scale = forms.ChoiceField(
        choices=SCALE_CHOICES,
        initial='daily',
        widget=forms.Select(attrs={'id': 'timeframe-select'}),
    )

    def __init__(self, model, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.model = model
        self.distinct_fields = ['stock_id', 'stock_name']

        seen = set()
        choices = [('', '-- Select --')]
        queryset = self.model.objects.values_list(*self.distinct_fields).distinct()
        for fields in queryset:
            if fields not in seen:
                display_text = " - ".join(str(field) for field in fields)
                choices.append((fields[0], display_text))
                seen.add(fields)
        self.fields['stock_id'].choices = choices



class EastmoneyKlineForm(KlineForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.model = SSEStockStatic
        queryset = self.model.objects.values_list(*self.distinct_fields).distinct()
        seen = set()
        choices = [('', '-- Select --')]
        for fields in queryset:
            if fields not in seen:
                display_text = " - ".join(str(field) for field in fields)
                choices.append((fields[0], display_text))
                seen.add(fields)
        self.fields['stock_id'].choices = choices



class NasdaqKlineForm(KlineForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.model = NasdaqStatic
        queryset = self.model.objects.values_list(*self.distinct_fields).distinct()
        seen = set()
        choices = [('', '-- Select --')]
        for fields in queryset:
            if fields not in seen:
                display_text = " - ".join(str(field) for field in fields)
                choices.append((fields[0], display_text))
                seen.add(fields)
        self.fields['stock_id'].choices = choices


class NasdaqFinForm(forms.Form):
    fin_field = forms.ChoiceField(
        widget=Select2Widget,
        label="Select a financial field",
        required=True
    )

    # columns to exclude when scanning the model for candidate fin fields
    EXCLUDE_FIELDS = {'id', 'stock_id', 'date'}

    def __init__(self, model, stock_id, start_date, end_date, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.model = model
        self.stock_id = stock_id
        self.start_date = start_date
        self.end_date = end_date

        candidate_fields = [
            f.name for f in self.model._meta.get_fields()
            if f.concrete and f.name not in self.EXCLUDE_FIELDS
        ]
        candidate_fields.sort()  # Sort the candidate fields alphabetically

        qs = self.model.objects.filter(
            stock_id=stock_id,
            date__range=[start_date, end_date],
        )

        choices = [('', '-- Select --')]
        for field_name in candidate_fields:
            has_value = qs.exclude(**{f'{field_name}__isnull': True}).exists()
            if has_value:
                display_text = field_name.replace('_', ' ').title()
                choices.append((field_name, display_text))

        self.fields['fin_field'].choices = choices
