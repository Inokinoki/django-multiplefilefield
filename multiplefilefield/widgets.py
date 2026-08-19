from django.forms.widgets import FileInput
from django.utils.translation import gettext_lazy as _


class MultipleFileInput(FileInput):
    allow_multiple_selected = True
    template_name = "multiplefilefield/widgets/multiple_file_input.html"
    multiple_tip = _("Multiple files possible")

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        files = []
        if isinstance(value, (list, tuple)):
            for item in value:
                if getattr(item, "url", None):
                    files.append(item)
        context["widget"]["files"] = files
        context["widget"]["count"] = len(files)
        context["widget"]["multiple_tip"] = self.multiple_tip
        return context

    def value_from_datadict(self, data, files, name):
        if not files or name not in files:
            return None
        getter = getattr(files, "getlist", None)
        if getter is not None:
            return getter(name)
        return files.get(name)
