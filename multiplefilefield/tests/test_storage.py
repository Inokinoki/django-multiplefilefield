import json

from django import forms
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.utils.datastructures import MultiValueDict

from multiplefilefield.forms import MultipleFileField
from multiplefilefield.utils import parse_stored_files
from multiplefilefield_example.models import TestMultipleFile


class ParseStoredFilesTests(SimpleTestCase):
    def test_empty_values(self):
        self.assertEqual(parse_stored_files(None), [])
        self.assertEqual(parse_stored_files(""), [])
        self.assertEqual(parse_stored_files([]), [])
        self.assertEqual(parse_stored_files("[]"), [])

    def test_json_array(self):
        self.assertEqual(
            parse_stored_files('["a.txt", "it\'s \\"quoted\\".txt"]'),
            ["a.txt", "it's \"quoted\".txt"],
        )

    def test_legacy_python2_repr(self):
        self.assertEqual(
            parse_stored_files("[u'something.txt', u'else.txt']"),
            ["something.txt", "else.txt"],
        )

    def test_legacy_comma_in_name(self):
        self.assertEqual(
            parse_stored_files("[u'some,thi,ng.txt', u'else.txt']"),
            ["some,thi,ng.txt", "else.txt"],
        )

    def test_legacy_quote_in_name(self):
        self.assertEqual(
            parse_stored_files('[u"quote\'s.txt", u"plain.txt"]'),
            ["quote's.txt", "plain.txt"],
        )

    def test_list_of_names(self):
        self.assertEqual(parse_stored_files(["a.txt", "b.txt"]), ["a.txt", "b.txt"])


class MultipleFileStorageTests(TestCase):
    def test_json_roundtrip_with_quotes_and_commas(self):
        # Storage backends sanitize uploaded names; the JSON column must still
        # be able to hold already-stored paths that contain quotes and commas.
        obj = TestMultipleFile(name="quoted", files=['it\'s "quoted".txt', "some,thi,ng.txt"])
        obj.save()
        obj.refresh_from_db()
        self.assertEqual(len(obj.files), 2)
        stored_names = [f.name for f in obj.files]
        self.assertIn('it\'s "quoted".txt', stored_names)
        self.assertIn("some,thi,ng.txt", stored_names)

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT files FROM multiplefilefield_example_testmultiplefile WHERE id=%s",
                [obj.pk],
            )
            raw = cursor.fetchone()[0]
        if not isinstance(raw, str):
            raw = json.dumps(raw)
        parsed = json.loads(raw)
        self.assertEqual(parsed, ['it\'s "quoted".txt', "some,thi,ng.txt"])
        self.assertNotIn("u'", raw)

    def test_save_and_read_multiple_uploads(self):
        obj = TestMultipleFile(
            name="uploads",
            files=[
                SimpleUploadedFile("a.txt", b"hello"),
                SimpleUploadedFile("b.txt", b"world"),
            ],
        )
        obj.save()
        obj = TestMultipleFile.objects.get(pk=obj.pk)
        self.assertEqual(len(obj.files), 2)
        self.assertTrue(all(f.size for f in obj.files))
        contents = sorted(f.read() for f in obj.files)
        self.assertEqual(contents, [b"hello", b"world"])

    def test_two_instances_do_not_share_uploads(self):
        first = TestMultipleFile(
            name="a", files=[SimpleUploadedFile("a.txt", b"A")]
        )
        second = TestMultipleFile(
            name="b", files=[SimpleUploadedFile("b.txt", b"B")]
        )
        first.save()
        second.save()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual([f.read() for f in first.files], [b"A"])
        self.assertEqual([f.read() for f in second.files], [b"B"])

    def test_legacy_string_is_parsed_and_saved_as_json(self):
        field = TestMultipleFile._meta.get_field("files")
        self.assertEqual(
            field.from_db_value("[u'old.txt', u\"quote's.txt\"]", None, connection),
            ["old.txt", "quote's.txt"],
        )

        obj = TestMultipleFile(
            name="legacy", files="[u'old.txt', u\"quote's.txt\"]"
        )
        obj.save()
        obj.refresh_from_db()
        self.assertEqual(len(obj.files), 2)
        self.assertIn("old.txt", obj.files)
        self.assertIn("quote's.txt", obj.files)

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT files FROM multiplefilefield_example_testmultiplefile WHERE id=%s",
                [obj.pk],
            )
            raw = cursor.fetchone()[0]
        if not isinstance(raw, str):
            raw = json.dumps(raw)
        self.assertEqual(json.loads(raw), ["old.txt", "quote's.txt"])

    def test_empty_field_default(self):
        obj = TestMultipleFile.objects.create(name="empty")
        self.assertEqual(obj.files, [])


class MultipleFileFormTests(SimpleTestCase):
    def test_form_accepts_multiple_files(self):
        class SampleForm(forms.Form):
            files = MultipleFileField()

        upload = MultiValueDict(
            {
                "files": [
                    SimpleUploadedFile("a.txt", b"aa"),
                    SimpleUploadedFile("b.txt", b"bb"),
                ]
            }
        )
        form = SampleForm(data={}, files=upload)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(len(form.cleaned_data["files"]), 2)

    def test_form_required_without_files(self):
        class SampleForm(forms.Form):
            files = MultipleFileField()

        form = SampleForm(data={}, files={})
        self.assertFalse(form.is_valid())

    def test_filename_max_length(self):
        class SampleForm(forms.Form):
            files = MultipleFileField(max_length=5)

        upload = MultiValueDict(
            {"files": [SimpleUploadedFile("toolong.txt", b"aa")]}
        )
        form = SampleForm(data={}, files=upload)
        self.assertFalse(form.is_valid())
        self.assertIn("files", form.errors)
