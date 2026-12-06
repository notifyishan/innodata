import pytest
from click.formatting import HelpFormatter

def test_section_omit_empty_true():
    f = HelpFormatter()
    with f.section('Empty', omit_empty=True):
        pass
    assert f.getvalue() == ''

def test_section_omit_empty_false():
    f = HelpFormatter()
    with f.section('Empty', omit_empty=False):
        pass
    assert 'Empty:' in f.getvalue()

def test_section_with_content_omit_empty_true():
    f = HelpFormatter()
    with f.section('Filled', omit_empty=True):
        f.write_text('content')
    assert 'Filled:' in f.getvalue()
    assert 'content' in f.getvalue()

def test_section_nested_omit_empty_true():
    f = HelpFormatter()
    with f.section('Outer', omit_empty=True):
        with f.section('Inner', omit_empty=True):
            pass
    assert f.getvalue() == ''
