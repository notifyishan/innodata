import pytest
import click
from click.termui import style

def test_underline_color_rgb():
    result = style('test', underline=True, underline_color=(255, 0, 0))
    assert '\u001b[58;2;255;0;0m' in result

def test_underline_color_256():
    result = style('test', underline=True, underline_color=196)
    assert '\u001b[58;5;196m' in result

def test_underline_color_invalid():
    with pytest.raises(ValueError):
        style('test', underline=True, underline_color=999)

def test_underline_color_no_underline_flag():
    # Should not include underline color if underline is not enabled
    result = style('test', underline_color='red')
    assert '\u001b[58' not in result

def test_underline_color_with_reset():
    result = style('test', underline=True, underline_color='blue', reset=True)
    assert result.endswith('\u001b[0m')
