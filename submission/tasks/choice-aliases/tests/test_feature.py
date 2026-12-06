import pytest
from click.types import Choice
from click.testing import CliRunner
import click

def test_choice_aliases_success():
    c = Choice(['foo', 'bar'], aliases={'f': 'foo', 'b': 'bar'})
    assert c.convert('f', None, None) == 'foo'
    assert c.convert('foo', None, None) == 'foo'

def test_choice_aliases_collision():
    with pytest.raises(ValueError, match='Collision detected'):
        Choice(['foo', 'bar'], aliases={'foo': 'bar'})

def test_choice_aliases_invalid_target():
    with pytest.raises(ValueError, match='Unknown target'):
        Choice(['foo'], aliases={'f': 'baz'})

def test_choice_aliases_case_insensitive():
    c = Choice(['Foo', 'Bar'], case_sensitive=False, aliases={'f': 'Foo'})
    assert c.convert('F', None, None) == 'Foo'
    assert c.convert('f', None, None) == 'Foo'

def test_choice_aliases_cli_integration():
    @click.command()
    @click.option('--opt', type=Choice(['apple', 'banana'], aliases={'a': 'apple'}))
    def cli(opt):
        click.echo(opt)
    runner = CliRunner()
    assert runner.invoke(cli, ['--opt', 'a']).output == 'apple\n'
    assert runner.invoke(cli, ['--opt', 'apple']).output == 'apple\n'
