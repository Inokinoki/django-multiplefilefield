from django.shortcuts import render
from django.utils.translation import gettext_lazy as _

from .models import MultipleMultipleFileFieldModel


def index(request):
    obj = MultipleMultipleFileFieldModel.objects.first()
    if obj:
        return render(
            request,
            "index.html",
            {
                "title": _("Show object ") + str(obj.hash),
                "object": obj,
            },
        )
    return render(request, "tutorial.html", {"title": _("How to use it")})
