#!/usr/bin/env python3
"""Offline, file-level migration mechanism. No card/device operations.

Callers supply firmware-specific path mappings. Unknown and unsupported
regular files are retained in a verified content-addressed backup.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import shutil
from pathlib import Path
import stat
import tempfile
from typing import Callable
import unicodedata

SCHEMA = 1
CHUNK = 1024 * 1024


class MigrationError(RuntimeError):
    """Cannot safely finish the requested migration operation."""


@dataclass(frozen=True)
class Mapping:
    category: str
    destination: str | None = None
    reason: str = ""
    logical_path: str | None = None


def _relative(value: str) -> tuple[str, ...]:
    if not isinstance(value, str) or not value or value.startswith('/'):
        raise MigrationError("expected relative inventory path")
    parts = tuple(value.split('/'))
    if any(p in ('', '.', '..') or '\x00' in p for p in parts):
        raise MigrationError("invalid relative inventory path")
    return parts


def _portable(value: str) -> bool:
    parts = _relative(value)
    for part in parts:
        if (any(ch in '<>:"\\|?*' or ord(ch) < 32 for ch in part)
                or part.endswith((' ', '.'))):
            return False
        stem = part.split('.')[0].upper()
        if stem in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)),
                    *(f'LPT{i}' for i in range(1, 10))}:
            return False
    return True


def _key(part: str) -> str:
    return unicodedata.normalize('NFC', part).casefold()


def _root(path: Path) -> Path:
    p = Path(path)
    if p.is_symlink() or not p.is_dir():
        raise MigrationError(f"not a real directory: {p}")
    return p.resolve()


def _separate(first: Path, second: Path) -> None:
    if first == second or first in second.parents or second in first.parents:
        raise MigrationError("source, backup and restore directories must be separate")


def _stat_identity(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _hash_file(path: Path, output=None) -> tuple[str, int, int]:
    """Read one regular file, retaining its identity over the complete read."""
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise MigrationError(f"not a regular file: {path}")
        digest = hashlib.sha256()
        total = 0
        with path.open('rb') as stream:
            if _stat_identity(os.fstat(stream.fileno())) != _stat_identity(before):
                raise MigrationError(f"file changed before reading: {path}")
            while chunk := stream.read(CHUNK):
                digest.update(chunk)
                total += len(chunk)
                if output is not None:
                    output.write(chunk)
            if _stat_identity(os.fstat(stream.fileno())) != _stat_identity(before):
                raise MigrationError(f"file changed while reading: {path}")
        if (_stat_identity(path.lstat()) != _stat_identity(before)
                or total != before.st_size):
            raise MigrationError(f"file changed during read: {path}")
        return digest.hexdigest(), total, before.st_mtime_ns
    except OSError as exc:
        raise MigrationError(f"cannot read {path}: {exc}") from exc


def _snapshot(root: Path) -> tuple[list[dict], list[dict], list[str]]:
    files = []
    unsupported = []
    directories = []

    def scan(folder: Path) -> None:
        for path in sorted(folder.iterdir(), key=lambda p: p.name):
            relative = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                directories.append(relative)
                scan(path)
            elif stat.S_ISREG(info.st_mode):
                sha, size, modified = _hash_file(path)
                files.append(dict(path=relative, size=size, sha256=sha, mtime_ns=modified))
            elif stat.S_ISLNK(info.st_mode):
                unsupported.append(dict(path=relative, kind='symlink',
                                        reason='symbolic link metadata only; not followed or restored',
                                        target=os.readlink(path)))
            else:
                unsupported.append(dict(path=relative, kind='special',
                                        reason='non-regular data cannot be copied'))

    try:
        scan(root)
    except OSError as exc:
        raise MigrationError(f"cannot inventory {root}: {exc}") from exc
    return sorted(files, key=lambda f: f['path']), sorted(unsupported, key=lambda f: f['path']), sorted(directories)


def inventory(source: Path, classify: Callable[[str], Mapping], *, firmware: str,
              target_firmware: str = "birdos") -> dict:
    root = _root(source)
    files, unsupported, directories = _snapshot(root)
    for record in files:
        mapping = classify(record['path'])
        destination, reason = mapping.destination, mapping.reason
        if destination is not None and not _portable(destination):
            destination = None
            reason = 'destination filename is not portable; retained in backup'
        if destination is None and not reason:
            reason = 'no reviewed destination mapping; retained in backup'
        record.update(category=mapping.category, destination=destination, reason=reason,
                      logical_path=mapping.logical_path)
    return dict(schema=SCHEMA, firmware=firmware, target_firmware=target_firmware, files=files,
                unsupported=unsupported, directories=directories)


def _validated(manifest: dict) -> dict:
    if not isinstance(manifest, dict) or manifest.get('schema') != SCHEMA:
        raise MigrationError('unsupported inventory schema')
    if not isinstance(manifest.get('firmware'), str) or not isinstance(manifest.get('target_firmware'), str):
        raise MigrationError('inventory lacks firmware identity')
    paths = set()
    sizes = {}
    try:
        for field in ('files', 'unsupported', 'directories'):
            if not isinstance(manifest[field], list):
                raise MigrationError(f'invalid inventory {field}')
        for path in manifest['directories']:
            _relative(path)
            if path in paths:
                raise MigrationError('duplicate source path')
            paths.add(path)
        for record in manifest['unsupported']:
            _relative(record['path'])
            if record['path'] in paths:
                raise MigrationError('duplicate source path')
            paths.add(record['path'])
            if record['kind'] not in ('symlink', 'special'):
                raise MigrationError('unknown special inventory entry')
        for record in manifest['files']:
            path, size, sha = record['path'], record['size'], record['sha256']
            _relative(path)
            if path in paths:
                raise MigrationError('duplicate source path')
            paths.add(path)
            if (type(size) is not int or size < 0 or not isinstance(sha, str)
                    or len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha)):
                raise MigrationError('invalid object identity')
            if sha in sizes and size != sizes[sha]:
                raise MigrationError('inconsistent object size')
            sizes[sha] = size
            if (type(record['mtime_ns']) is not int or not isinstance(record['category'], str)
                    or not isinstance(record['reason'], str)):
                raise MigrationError('invalid inventory metadata')
            logical_path = record['logical_path']
            if logical_path is not None:
                _relative(logical_path)
            destination = record['destination']
            if destination is not None and not _portable(destination):
                raise MigrationError('destination is not portable')
    except (TypeError, KeyError) as exc:
        raise MigrationError('incomplete inventory record') from exc
    return manifest


def _sync_dir(path: Path) -> None:
    if os.name == 'posix':
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _assert_snapshot(source: Path, manifest: dict) -> None:
    files, unsupported, directories = _snapshot(source)
    expected = [{key: record[key] for key in ('path', 'size', 'sha256', 'mtime_ns')}
                for record in manifest['files']]
    if files != expected or unsupported != manifest['unsupported'] or directories != manifest['directories']:
        raise MigrationError('source inventory changed; keep the original and rescan')


def backup(source: Path, target: Path, manifest: dict) -> None:
    """Create a fresh, verified backup; manifest is published last.

    A failed backup is intentionally left incomplete, so it cannot be used
    to authorize any later action. Retry with a new target after rescanning.
    """
    manifest = _validated(manifest)
    source = _root(source)
    target = Path(target)
    _separate(source, target.resolve())
    unique_sizes = {record['sha256']: record['size'] for record in manifest['files']}
    try:
        # Byte floor only: filesystem metadata, overhead and changing free
        # space can still fail later. Never use incomplete data as a backup.
        if shutil.disk_usage(target.parent).free < sum(unique_sizes.values()):
            raise MigrationError('insufficient free space for backup objects')
        target.mkdir(mode=0o700)  # never replace an existing backup
        objects = target / 'objects'
        objects.mkdir(mode=0o700)
        written = set()
        for record in manifest['files']:
            sha = record['sha256']
            if sha not in written:
                obj = objects / sha
                with obj.open('xb') as stream:
                    observed = _hash_file(source.joinpath(*_relative(record['path'])), stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                if observed != (sha, record['size'], record['mtime_ns']):
                    raise MigrationError('source changed while making backup; keep the original')
                if _hash_file(obj)[:2] != (sha, record['size']):
                    raise MigrationError('backup object did not verify')
                written.add(sha)
        _assert_snapshot(source, manifest)
        _sync_dir(objects)
        with (target / 'manifest.pending').open('x', encoding='utf-8') as stream:
            json.dump(manifest, stream, sort_keys=True, indent=2, ensure_ascii=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(target / 'manifest.pending', target / 'manifest.json')
        _sync_dir(target)
        _sync_dir(target.parent)
        verify_backup(target)
    except OSError as exc:
        raise MigrationError(f'backup incomplete: {exc}') from exc


def verify_backup(target: Path) -> dict:
    target = _root(target)
    try:
        marker = target / 'manifest.json'
        if marker.is_symlink() or not marker.is_file():
            raise MigrationError('backup incomplete: no verified manifest')
        with marker.open(encoding='utf-8') as stream:
            manifest = _validated(json.load(stream))
        objects = _root(target / 'objects')
        seen = set()
        for record in manifest['files']:
            sha = record['sha256']
            if sha not in seen:
                if _hash_file(objects / sha)[:2] != (sha, record['size']):
                    raise MigrationError(f'backup object did not verify: {sha}')
                seen.add(sha)
        return manifest
    except (OSError, ValueError) as exc:
        raise MigrationError(f'backup did not verify: {exc}') from exc


def _collision_paths(records: list[dict]) -> set[str]:
    """Hold conflicting destination names rather than silently choose one."""
    aliases: dict[tuple, dict[tuple, set]] = {}
    roles: dict[tuple, dict[bool, set]] = {}
    for record in records:
        parts = _relative(record['destination'])
        for n in range(1, len(parts) + 1):
            exact = parts[:n]
            folded = tuple(map(_key, exact))
            aliases.setdefault(folded, {}).setdefault(exact, set()).add(record['path'])
            roles.setdefault(folded, {}).setdefault(n == len(parts), set()).add(record['path'])
    collisions = set()
    for variants in aliases.values():
        if len(variants) > 1:
            collisions.update(*variants.values())
    for variants in roles.values():
        if len(variants) > 1 or len(variants.get(True, ())) > 1:
            collisions.update(*variants.values())
    return collisions


def _destination(root: Path, mapped: str) -> tuple[Path | None, str]:
    parts = _relative(mapped)
    parent = root
    for i, name in enumerate(parts):
        matches = [p for p in parent.iterdir() if _key(p.name) == _key(name)]
        if matches and (len(matches) != 1 or matches[0].name != name):
            return None, 'existing case or Unicode-equivalent path'
        path = parent / name
        if i == len(parts) - 1:
            return path, ''
        if matches:
            if path.is_symlink() or not path.is_dir():
                return None, 'destination parent is not a real directory'
        else:
            path.mkdir()
            _sync_dir(parent)
        parent = path
    raise AssertionError('empty destination')


def _install(obj: Path, path: Path, record: dict) -> str:
    if path.exists() or path.is_symlink():
        if (not path.is_symlink() and path.is_file()
                and _hash_file(path)[:2] == (record['sha256'], record['size'])):
            return 'unchanged'
        return 'conflict'
    # Stage on the same filesystem, verify the full bytes and then publish
    # without replacement. Hard-link publication is available on the simulated
    # POSIX filesystem; a filesystem that lacks links must fail closed until
    # its platform-specific no-replace primitive is implemented and tested.
    with tempfile.NamedTemporaryFile(prefix='.bird-migration-', dir=path.parent,
                                     delete=False) as stream:
        staged = Path(stream.name)
        try:
            if _hash_file(obj, stream)[:2] != (record['sha256'], record['size']):
                raise MigrationError('backup object changed during restoration')
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            if _hash_file(staged)[:2] != (record['sha256'], record['size']):
                raise MigrationError('restored bytes did not verify')
            os.utime(staged, ns=(record['mtime_ns'], record['mtime_ns']))
            with staged.open('rb') as ready:
                os.fsync(ready.fileno())
            try:
                os.link(staged, path)
            except FileExistsError:
                return 'conflict'
            _sync_dir(path.parent)
            return 'restored'
        finally:
            if not stream.closed:
                stream.close()
            staged.unlink()
            _sync_dir(path.parent)


def restore(backup_root: Path, destination_root: Path) -> dict:
    """Recheck all backup bytes, then restore reviewed mappings without overwrite."""
    backup_root = _root(backup_root)
    destination_root = _root(destination_root)
    _separate(backup_root, destination_root)
    manifest = verify_backup(backup_root)
    results = []
    mapped = [r for r in manifest['files'] if r['destination'] is not None]
    collisions = _collision_paths(mapped)
    for record in manifest['files']:
        dest = record['destination']
        result = dict(path=record['path'], destination=dest, category=record['category'],
                      logical_path=record['logical_path'])
        if dest is None:
            result.update(status='retained', reason=record['reason'])
        elif record['path'] in collisions:
            result.update(status='conflict', reason='multiple source mappings collide; retained in backup')
        else:
            try:
                target, reason = _destination(destination_root, dest)
                if target is None:
                    result.update(status='conflict', reason=reason)
                else:
                    status = _install(backup_root / 'objects' / record['sha256'], target, record)
                    result.update(status=status, reason='existing bytes differ' if status == 'conflict' else '')
            except (OSError, MigrationError) as exc:
                result.update(status='failed', reason=str(exc))
        results.append(result)
    return dict(schema=SCHEMA, firmware=manifest['firmware'], target_firmware=manifest['target_firmware'], files=results,
                unsupported=manifest['unsupported'],
                directories_retained=manifest['directories'])
