## Project Description

A multiple file field for Django models and forms.

Paths are stored as a JSON list on the model (Django 5.2+ / Python 3.10+). The 0.1.x `CharField` + `str(list)` format is still read for existing rows.

[![PyPI version](https://badge.fury.io/py/django-multiplefilefield.svg)](https://badge.fury.io/py/django-multiplefilefield)
[![Tests](https://github.com/Inokinoki/django-multiplefilefield/actions/workflows/tests.yml/badge.svg)](https://github.com/Inokinoki/django-multiplefilefield/actions/workflows/tests.yml)

### Requirements

- Python 3.10+
- Django 5.2, 6.0, or 6.1

### Installation

Install with pip:

```bash
pip install django-multiplefilefield
```

Add `multiplefilefield` to `INSTALLED_APPS`:

```python
INSTALLED_APPS = [
    # …
    "multiplefilefield",
]
```

### Usage

`MultipleFileModelField` is compatible with a single-file `FileField` at the Python API level. Change `models.FileField` to `MultipleFileModelField`, then migrate:

```bash
./manage.py makemigrations
./manage.py migrate
```

Or create a new model:

```python
from django.db import models
from multiplefilefield.fields import MultipleFileModelField

class SimpleMultipleFileFieldModel(models.Model):
    hash = models.CharField(max_length=128)
    files = MultipleFileModelField()
```

Access files like a list of Django `FieldFile` objects:

```python
for file in instance.files:
    print(file.name, file.url)
```

### Template

```html
{% if object.files %}
    {% for file in object.files %}
    <li><a href="{{ file.url }}">{{ file.name }}</a></li>
    {% endfor %}
{% endif %}
```

### Regular Forms / Admin

The form widget is a file `<input>` with `multiple` set. Use Command-click (macOS) or Ctrl-click (Windows/Linux) to select several files.

### Upgrading from 0.1.x

0.2.0 is a breaking change:

- Django 1.8 / Python 2.7 are no longer supported.
- The database column is a `JSONField` list of storage paths, not a `CharField` holding Python `str(list)` (which broke on quotes in filenames).

After upgrading the package:

1. Convert existing string values to JSON arrays, then alter the column. Example data migration:

```python
import json
from django.db import migrations
from multiplefilefield.utils import parse_stored_files

def forwards(apps, schema_editor):
    MyModel = apps.get_model("myapp", "MyModel")
    for obj in MyModel.objects.all():
        names = parse_stored_files(obj.files)
        # Still a CharField at this step: write valid JSON text.
        obj.files = json.dumps(names)
        obj.save(update_fields=["files"])

class Migration(migrations.Migration):
    dependencies = [("myapp", "0001_previous")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
```

2. Then `makemigrations` / `migrate` so the field becomes `JSONField`.

Unread 0.1.x strings are still parsed on load, but rewriting them to JSON (as above) avoids backend-specific JSON column issues.

`max_length` now limits each stored path, not the concatenated `str(list)`.

### License

<a href="http://philippbosch.mit-license.org/">MIT</a>
