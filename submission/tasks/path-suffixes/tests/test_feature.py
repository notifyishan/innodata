import pytest
import os
from click import Path, BadParameter

def test_path_suffix_valid(tmp_path):
    f = tmp_path / 'test.txt'
    f.write_text('')
    p = Path(suffix='.txt')
    assert p.convert(str(f), None, None) == str(f)

def test_path_suffix_invalid(tmp_path):
    f = tmp_path / 'test.log'
    f.write_text('')
    p = Path(suffix='.txt')
    with pytest.raises(BadParameter, match='must have one of the following extensions'):
        p.convert(str(f), None, None)

def test_path_suffix_list(tmp_path):
    f = tmp_path / 'data.json'
    f.write_text('')
    p = Path(suffix=['.txt', '.json'])
    assert p.convert(str(f), None, None) == str(f)

def test_path_suffix_directory_ignored(tmp_path):
    d = tmp_path / 'subdir'
    d.mkdir()
    p = Path(suffix='.txt')
    # Suffix check should apply even if it is a directory
    with pytest.raises(BadParameter, match='must have one of the following extensions'):
        p.convert(str(d), None, None)
