"""Wattline compute resource workbench."""

from importlib.metadata import version
from pathlib import Path
import tomllib


def _product_version():
    # An editable/source checkout can have stale generated metadata next to the code.
    # A wheel/container installation uses metadata built from this same project file.
    project_file = Path(__file__).resolve().parent.parent / 'pyproject.toml'
    if project_file.is_file():
        with project_file.open('rb') as source:
            project = tomllib.load(source).get('project', {})
        if project.get('name') == 'wattline':
            return project['version']
    return version('wattline')


__version__ = _product_version()
