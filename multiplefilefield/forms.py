from django.core.exceptions import ValidationError
from django.forms import FileField
from django.forms.widgets import FILE_INPUT_CONTRADICTION

from multiplefilefield.widgets import MultipleFileInput


class MultipleFileField(FileField):
    widget = MultipleFileInput

    def to_python(self, data):
        if isinstance(data, (list, tuple)):
            return [super().to_python(item) for item in data]
        return super().to_python(data)

    def clean(self, data, initial=None):
        if data is FILE_INPUT_CONTRADICTION:
            raise ValidationError(
                self.error_messages["contradiction"], code="contradiction"
            )
        if data is False:
            if not self.required:
                return []
            data = None
        if not data and initial:
            return initial
        if isinstance(data, (list, tuple)):
            if not data:
                return super().clean(None, initial)
            return [super().clean(item, initial) for item in data]
        cleaned = super().clean(data, initial)
        if cleaned in (None, ""):
            return []
        if isinstance(cleaned, list):
            return cleaned
        return [cleaned]
