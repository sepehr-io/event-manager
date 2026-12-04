from django import forms

from .models import DiscountCode, Event

DT_FORMAT = '%Y-%m-%dT%H:%M'


def _dt_widget():
    return forms.DateTimeInput(attrs={'type': 'datetime-local'}, format=DT_FORMAT)


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = (
            'title', 'category', 'description', 'location',
            'start_at', 'end_at', 'capacity', 'price', 'banner',
        )
        widgets = {
            'start_at': _dt_widget(),
            'end_at': _dt_widget(),
            'description': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, organizer=None, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('start_at', 'end_at'):
            self.fields[name].input_formats = [DT_FORMAT]
        if organizer is not None and not self.instance.pk:
            self.instance.organizer = organizer  # needed by Event.clean()
        # FR-13: price is locked after the first registration
        if self.instance.pk and self.instance.registrations.exists():
            self.fields['price'].disabled = True
            self.fields['price'].help_text = 'Locked: this event already has registrations.'


class DiscountCodeForm(forms.ModelForm):
    class Meta:
        model = DiscountCode
        fields = ('code', 'percent', 'max_uses', 'valid_until')
        widgets = {'valid_until': _dt_widget()}

    def __init__(self, *args, event, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.event = event
        self.fields['valid_until'].input_formats = [DT_FORMAT]

    def clean_code(self):
        code = self.cleaned_data['code'].strip().upper()
        if DiscountCode.objects.filter(event=self.instance.event, code=code).exists():
            raise forms.ValidationError('This code already exists for the event.')
        return code