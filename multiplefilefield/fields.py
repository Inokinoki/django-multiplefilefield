import datetime
import posixpath

from django.core import checks
from django.core.exceptions import ValidationError
from django.core.files.base import File
from django.core.files.storage import Storage, default_storage
from django.core.files.utils import validate_file_name
from django.db.models.fields import Field
from django.db.models.fields.files import FieldFile as DjangoFieldFile
from django.db.models.fields.json import JSONField
from django.db.models.query_utils import DeferredAttribute
from django.utils.translation import gettext_lazy as _

from multiplefilefield.forms import MultipleFileField
from multiplefilefield.utils import parse_stored_files


class FieldFile(DjangoFieldFile):
    """A FileField-like wrapper that does not replace the parent list on save."""

    def _set_instance_attribute(self, name, content):
        # Multiple files share one field; pre_save collects names from the list.
        return

    def delete(self, save=True):
        if not self:
            return
        if hasattr(self, "_file"):
            self.close()
            del self.file

        removed_name = self.name
        self.storage.delete(removed_name)

        current = self.instance.__dict__.get(self.field.attname) or []
        remaining = []
        if isinstance(current, (list, tuple)):
            items = current
        else:
            items = parse_stored_files(current)
        for item in items:
            item_name = item if isinstance(item, str) else getattr(item, "name", None)
            if item_name and item_name != removed_name:
                remaining.append(item)

        self.name = None
        self._committed = False
        self.instance.__dict__[self.field.attname] = remaining
        if save:
            self.instance.save()

    delete.alters_data = True


class MultipleFileDescriptor(DeferredAttribute):
    def __get__(self, instance, cls=None):
        if instance is None:
            return self

        files = super().__get__(instance, cls)
        wrapped = []
        for item in self._iter_items(files):
            wrapped_item = self._wrap(item, instance)
            if wrapped_item is not None:
                wrapped.append(wrapped_item)
        return wrapped

    def __set__(self, instance, value):
        instance.__dict__[self.field.attname] = value

    def _iter_items(self, files):
        if files is None or files is False or files == "":
            return []
        if isinstance(files, (list, tuple)):
            return list(files)
        if isinstance(files, str):
            return parse_stored_files(files)
        return [files]

    def _wrap(self, item, instance):
        if item is None or item == "":
            return None
        if isinstance(item, File) and not isinstance(item, FieldFile):
            file_copy = self.field.attr_class(instance, self.field, item.name)
            file_copy.file = item
            file_copy._committed = False
            return file_copy
        if isinstance(item, FieldFile):
            if not hasattr(item, "field"):
                item.instance = instance
                item.field = self.field
                item.storage = self.field.storage
            elif item.instance is not instance:
                item.instance = instance
            return item
        return self.field.attr_class(instance, self.field, str(item))


class MultipleFileModelField(JSONField):
    """Store several uploaded files as a JSON list of storage paths."""

    attr_class = FieldFile
    descriptor_class = MultipleFileDescriptor
    description = _("Multiple files")
    _default_hint = ("list", "[]")

    def __init__(
        self, verbose_name=None, name=None, upload_to="", storage=None, **kwargs
    ):
        self._primary_key_set_explicitly = "primary_key" in kwargs
        self._unique_set_explicitly = "unique" in kwargs

        self.storage = storage or default_storage
        if callable(self.storage):
            self._storage_callable = self.storage
            self.storage = self.storage()
            if not isinstance(self.storage, Storage):
                raise TypeError(
                    "%s.storage must be a subclass/instance of %s.%s"
                    % (
                        self.__class__.__qualname__,
                        Storage.__module__,
                        Storage.__qualname__,
                    )
                )
        self.upload_to = upload_to
        file_max_length = kwargs.pop("max_length", 100)
        kwargs.setdefault("default", list)
        super().__init__(verbose_name, name, **kwargs)
        self.max_length = file_max_length

    def check(self, **kwargs):
        return [
            *super().check(**kwargs),
            *self._check_unique(),
            *self._check_primary_key(),
            *self._check_upload_to(),
        ]

    def _check_unique(self):
        if self._unique_set_explicitly:
            return [
                checks.Error(
                    "'unique' is not a valid argument for a %s."
                    % self.__class__.__name__,
                    obj=self,
                    id="fields.E200",
                )
            ]
        return []

    def _check_primary_key(self):
        if self._primary_key_set_explicitly:
            return [
                checks.Error(
                    "'primary_key' is not a valid argument for a %s."
                    % self.__class__.__name__,
                    obj=self,
                    id="fields.E201",
                )
            ]
        return []

    def _check_upload_to(self):
        if isinstance(self.upload_to, str) and self.upload_to.startswith("/"):
            return [
                checks.Error(
                    "%s's 'upload_to' argument must be a relative path, not an "
                    "absolute path." % self.__class__.__name__,
                    obj=self,
                    id="fields.E202",
                    hint="Remove the leading slash.",
                )
            ]
        return []

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        if kwargs.get("max_length") == 100:
            kwargs.pop("max_length", None)
        elif self.max_length is not None:
            kwargs["max_length"] = self.max_length
        kwargs["upload_to"] = self.upload_to
        storage = getattr(self, "_storage_callable", self.storage)
        if storage is not default_storage:
            kwargs["storage"] = storage
        return name, path, args, kwargs

    def from_db_value(self, value, expression, connection):
        if value is None:
            return None if self.null else []
        if isinstance(value, list):
            return value
        parsed = super().from_db_value(value, expression, connection)
        if isinstance(parsed, list):
            return parsed
        return parse_stored_files(parsed)

    def get_prep_value(self, value):
        if value is None:
            return None if self.null else []
        return parse_stored_files(value)

    def pre_save(self, model_instance, add):
        raw = model_instance.__dict__.get(self.attname)
        names = []
        for item in self._as_item_list(raw):
            if isinstance(item, FieldFile):
                if item.name and not item._committed:
                    item.save(item.name, item.file, save=False)
                if item.name:
                    names.append(item.name)
            elif isinstance(item, File):
                field_file = self.attr_class(
                    model_instance, self, getattr(item, "name", None)
                )
                field_file.file = item
                field_file._committed = False
                field_file.save(item.name, item, save=False)
                if field_file.name:
                    names.append(field_file.name)
            elif item:
                names.append(str(item))
        return names

    def _as_item_list(self, raw):
        if raw is None or raw is False or raw == "":
            return []
        if isinstance(raw, (list, tuple)):
            return list(raw)
        if isinstance(raw, str):
            return parse_stored_files(raw)
        return [raw]

    def save_form_data(self, instance, data):
        # None means "no change"; other false values mean "clear".
        if data is not None:
            if not data:
                data = []
            setattr(instance, self.name, data)

    def contribute_to_class(self, cls, name, **kwargs):
        super().contribute_to_class(cls, name, **kwargs)
        setattr(cls, self.attname, self.descriptor_class(self))

    def generate_filename(self, instance, filename):
        if callable(self.upload_to):
            filename = self.upload_to(instance, filename)
        else:
            dirname = datetime.datetime.now().strftime(str(self.upload_to))
            filename = posixpath.join(dirname, filename)
        filename = validate_file_name(filename, allow_relative_path=True)
        return self.storage.generate_filename(filename)

    def formfield(self, **kwargs):
        defaults = {
            "form_class": MultipleFileField,
            "max_length": self.max_length,
        }
        if "initial" in kwargs:
            defaults["required"] = False
        defaults.update(kwargs)
        return Field.formfield(self, **defaults)

    def validate(self, value, model_instance):
        super().validate(parse_stored_files(value), model_instance)
        if self.max_length is not None:
            for name in parse_stored_files(value):
                if len(name) > self.max_length:
                    raise ValidationError(
                        _("Ensure this filename has at most %(max)d characters."),
                        code="max_length",
                        params={"max": self.max_length},
                    )
