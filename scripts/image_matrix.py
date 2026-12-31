"""Build-side image manifest and recipe module traversal."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "files/setup/usr/lib"))
from current_setup.matrix import (FIELDS, ALLOWED_ARCHITECTURES, ALLOWED_PLATFORMS,
    ALLOWED_JOBS, ALLOWED_ROLES, ALLOWED_ENVIRONMENTS, ALLOWED_DRIVERS, ARM_DRIVERS,
    RECIPE_SUFFIXES, expected_image, expected_recipe, recipe_ref, load_rows as _load_rows)
MATRIX_FILE = ROOT / "files/base/runtime/usr/share/current/image-matrix.tsv"


def die(message: str) -> None:
    raise SystemExit(message)


def load_rows():
    try:
        return _load_rows(MATRIX_FILE)
    except ValueError as error:
        die(str(error))


def read_recipe(path: Path) -> dict:
    # Keep the matrix rendering and publication CLIs independent of PyYAML.
    import yaml

    if not path.is_file():
        die(f'missing recipe/layer included by the matrix graph: {path}')
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        die(f'{path}: {exc}')
    if not isinstance(data, dict) or not isinstance(data.get('modules'), list):
        die(f'{path}: expected a modules list')
    return data


def include_path(path, module):
    ref = module.get('from-file')
    if (len(module) != 1 or not isinstance(ref, str) or '..' in Path(ref).parts
            or not ref.startswith(('layers/', 'recipes/'))):
        die(f'{path}: unsupported from-file path: {ref}')
    root = ROOT / 'recipes' if ref.startswith('layers/') else ROOT
    return root / ref


def recipe_modules(path: Path, *, files=None, stack=()):
    """Yield (owner, module) in build order, optionally recording each file visit."""
    if path in stack:
        cycle = ' -> '.join(str(item) for item in (*stack, path))
        die(f'recursive from-file graph: {cycle}')
    data = read_recipe(path)
    if files is not None:
        files.append(path)
        # Builders use separate roots. Track their includes for validation,
        # without yielding their packages or scripts as installed modules.
        for stage in data.get('stages', []):
            if not isinstance(stage, dict):
                die(f'{path}: expected a stage mapping')
            list(recipe_modules(include_path(path, stage), files=files, stack=(*stack, path)))
    for module in data['modules']:
        if not isinstance(module, dict):
            die(f'{path}: expected a module mapping')
        if 'from-file' not in module:
            if 'type' not in module:
                die(f'{path}: missing module type')
            yield path, module
            continue
        yield from recipe_modules(include_path(path, module), files=files, stack=(*stack, path))


def recipe_graph(path):
    """Include builder files without counting their modules in the installed image."""
    files = []
    list(recipe_modules(path, files=files))
    return files


def rpm_packages(module):
    if module.get('type') == 'dnf':
        for item in module.get('install', {}).get('packages', []):
            if isinstance(item, dict):
                yield from item['packages']
            else:
                yield item


def managed_flatpaks(module):
    if module.get('type') == 'default-flatpaks':
        for config in module['configurations']:
            if config['scope'] == 'system' and config['repo']['name'] == 'org-system':
                yield from config.get('install', [])
