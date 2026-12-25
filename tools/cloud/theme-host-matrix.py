#!/usr/bin/env python3
"""Ordinary host-only theme matrix. No physical media, QEMU, releases or network.

Run from a fresh scratch directory: theme-host-matrix.py REPO OUT [LOOK ...]
Uses the existing real launcher/film and indexer, no product changes. The card
files are invented empty game placeholders; no games are executed. Tour checks
are liveness/checkpoints only. The separate 10k one-system case requests an
exact named game, verifies retained preferences, and reopens the same selection.
A different theme navigation plan must be reviewed and supplied explicitly.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

TARGET = '000 日本語 Café ' + 'A very long invented title ' * 6 + 'Fin.gba'
PRIOR = '001 Prior game.gba'
FAVORITE = '002 Favorite.gba'
NEAR = TARGET.replace('Fin.gba', 'Fin 2.gba')
PATH = lambda n: '/storage/roms/GBA/' + n
EXTERNAL = {'artbook': 'Art Book Next art pack not available; plain fallback only',
            'plumage': 'converted theme pack not available; ordinary valid pack required'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cmd, *, stdout=subprocess.PIPE, env=None, timeout=120):
    return subprocess.run([str(x) for x in cmd], stdout=stdout, stderr=subprocess.PIPE,
                          text=True, env=env, timeout=timeout, check=True)


def runtime(root):
    battery = root / 'sys/class/power_supply/battery'
    battery.mkdir(parents=True)
    (battery / 'capacity').write_text('64\n')
    (battery / 'status').write_text('Discharging\n')
    (root / 'run/bird').mkdir(parents=True)
    (root / 'run/bird/application-contract-ready').touch()


def index(repo, card):
    run([sys.executable, '-B', repo / 'bird-library-index.py', '--no-normalize', card / 'bird-data'])
    found = card / 'bird-data/Bird/state/library.catalog'
    if not found.is_file():
        raise RuntimeError('indexer emitted no catalog')
    return found


def owner_card(repo, root, count):
    card = root / 'storage'
    games = card / 'roms/GBA'
    state = card / 'bird-data/Bird/state'
    games.mkdir(parents=True)
    state.mkdir(parents=True)
    (card / 'media').mkdir()
    assert len(TARGET.encode()) < 255 and len(NEAR.encode()) < 255
    names = [] if count == 0 else [TARGET] if count == 1 else [TARGET, NEAR, PRIOR, FAVORITE]
    for name in names:
        (games / name).touch()
    for i in range(count - len(names)):
        (games / f'Game {i:05d}.gba').touch()
    for name, target in (('ROMS', '../roms'), ('MEDIA', '../media')):
        (card / 'bird-data' / name).symlink_to(target)
    favorite = FAVORITE if count > 1 else TARGET if count else None
    recent = PRIOR if count > 1 else TARGET if count else None
    (state / 'favorites.txt').write_text(PATH(favorite) + '\n' if favorite else '', encoding='utf-8')
    (state / 'recent.txt').write_text(PATH(recent) + '\n' if recent else '', encoding='utf-8')
    assert len(list(games.iterdir())) == count
    return index(repo, card)


def clone_large(base, root):
    # Only the ordinary, read-only placeholder game names are shared. Each
    # launcher's state, request, catalog, marker and settings are private.
    card = root / 'storage'
    card.mkdir(parents=True)
    (card / 'roms').symlink_to(base / 'storage/roms', target_is_directory=True)
    (card / 'media').mkdir()
    shutil.copytree(base / 'storage/bird-data', card / 'bird-data', symlinks=True)
    runtime(root)
    return card / 'bird-data/Bird/state'


def film_source(repo, work):
    # The existing host adapter omits O_APPEND, so a genuine recent append
    # can overwrite seed history in the model. Correct only a scratch test
    # copy. Extra observations at ordinary scripted checkpoints don't change
    # navigation, launcher state, or the actual product.
    source = (repo / 'tools/look/film.c').read_text()
    include = '#include "../../launcher/bird-launcher.c"'
    flags = 'if (a2 & O_TRUNC) flags |= 01000;'
    marker = '        if (film_button == \'p\')\n            fprintf(stderr, "frame %llu %s\\n", (unsigned long long)(film_frames - 1), film_note);'
    if any(source.count(x) != 1 for x in (include, flags, marker)):
        raise RuntimeError('film source changed; review scratch adapter before building')
    source = source.replace(include, f'#include "{repo / "launcher/bird-launcher.c"}"')
    if 'if (a2 & O_APPEND)' not in source:
        source = source.replace(flags, flags + '\n        if (a2 & O_APPEND) flags |= 02000;')
    observed = r'''        if (film_button == 'p') {
            fprintf(stderr, "frame %llu %s\n", (unsigned long long)(film_frames - 1), film_note);
            fprintf(stderr, "STATE %s view=%u selection=%u first=%u menu=%u system=%u catalog=%u favorites=%u recent=%u\n",
                    film_note, view, selection, viewport_first(view, selection), menu_page,
                    active_system, catalog.entry_count, favorite_count, recent_count);
        }'''
    source = source.replace(marker, observed)
    path = work / 'film-host.c'
    path.write_text(source)
    return path


def observations(text):
    rows = []
    for line in text.splitlines():
        if not line.startswith('STATE '):
            continue
        _, label, *fields = line.split()
        rows.append({'label': label, **{k: int(v) for k, v in (x.split('=', 1) for x in fields)}})
    return rows


def coverage(rows):
    # These are observed production states, not guesses based on the tour's
    # filename or button characters. Default page boundary is a launcher
    # viewport fact, not proof of theme-specific visual paging.
    pairs = list(zip(rows, rows[1:]))
    game_pairs = [(a, b) for a, b in pairs if a['view'] == b['view'] == 3 and a['system'] == b['system']]
    return {'game_list_seen': any(x['view'] == 3 for x in rows),
            'game_cursor_changed': any(a['selection'] != b['selection'] for a, b in game_pairs),
            'launcher_page_changed': any(a['first'] != b['first'] for a, b in game_pairs),
            'game_to_parent_observed': any(a['view'] == 3 and b['view'] in (0, 2) for a, b in pairs),
            'favorites_view_seen': any(x['view'] == 4 for x in rows),
            'recent_view_seen': any(x['view'] == 9 for x in rows),
            'add_view_seen': any(x['view'] == 12 for x in rows)}

def film(binary, root, script, log):
    proc = subprocess.run([str(binary),str(root),str(script)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                          env={**os.environ, 'FILM_OPENS': '1'}, timeout=90, check=False)
    log.write_text(proc.stderr, encoding='utf-8')
    if proc.returncode:
        raise RuntimeError(f'ordinary film exited {proc.returncode}; inspect {log.name}')
    return proc.stderr


def exact_request(text, root, want):
    if not re.search(r'^menu left with 10 after \d+ frames$', text, re.M):
        raise RuntimeError('no normal game request action (plan may need theme-specific review)')
    request = root / 'run/bird/bird-launch-request'
    if not request.is_file():
        raise RuntimeError('game action has no request file')
    lines = request.read_text(encoding='utf-8').splitlines()
    if len(lines) != 4 or lines[-1] != want:
        raise RuntimeError(f'expected exact game path {want!r}, got {lines!r}')
    return lines


def buttons(path, keys):
    if not keys or any(k not in 'udlrabxytmsLRCZ' for k in keys):
        raise ValueError('only ordinary named controller inputs are allowed')
    path.write_text('1000 p initial\n' + ''.join(f'500 {key}\n300 p key{i:02d}\n' for i, key in enumerate(keys)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('repo', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('looks', nargs='*')
    p.add_argument('--plan', action='append', default=[], metavar='LOOK=KEYS')
    p.add_argument('--cc', default='clang')
    p.add_argument('--sanitizers', action='store_true', help='ordinary positive controls, ASan+UBSan (repository harness exclusions)')
    p.add_argument('--expect-head', default='d4211422')
    a = p.parse_args()
    repo = a.repo.resolve()
    out = a.out.resolve()
    head = run(['git', '-C', repo, 'rev-parse', 'HEAD']).stdout.strip()
    if not head.startswith(a.expect_head):
        p.error('source identity differs; review fixture before running on another commit')
    if out == repo or repo in out.parents:
        p.error('output must be outside the source checkout')
    looks = sorted(x.parent.name for x in (repo / 'apps').glob('*/app.tsv')
                   if re.search(r'^menu\t', x.read_text(), re.M))
    if not looks:
        p.error('no themes in this checkout')
    if set(a.looks) - set(looks):
        p.error('unknown theme')
    plans = dict(x.split('=', 1) for x in a.plan)
    if set(plans) - set(looks):
        p.error('unknown theme plan')
    # Deliberately require a new private output directory.
    out.mkdir(parents=True, exist_ok=False)
    demo = runpy.run_path(str(repo / 'tools/look/demo.py'), run_name='theme_matrix')
    rows = []
    metadata = {'source': head, 'compiler': run([a.cc, '--version']).stdout.splitlines()[0],
                'scope': 'host film only, no game execution; fake pad/framebuffer/clock',
                'sanitizers': 'address,undefined; exclude function,shift,alignment,pointer-overflow (existing harness)' if a.sanitizers else None,
                'inventory': looks, 'rows': rows}
    result = out / 'results.json'
    with tempfile.TemporaryDirectory(prefix='card-', dir=out) as td:
        td = Path(td)
        source = film_source(repo, td)
        metadata['film_adapter'] = 'scratch copy, O_APPEND translation and read-only checkpoint observations'
        metadata['film_adapter_sha256'] = digest(source)
        bases = {}
        metadata['catalogs'] = {}
        for count in (0, 1, 10000):
            base = bases[count] = td / str(count)
            catalog = owner_card(repo, base, count)
            metadata['catalogs'][str(count)] = {'sha256': digest(catalog), 'bytes': catalog.stat().st_size}
        for look in a.looks or looks:
            row = {'look': look, 'scope': 'plain fallback only' if look == 'artbook' else 'repo source'}
            rows.append(row)
            if look in EXTERNAL:
                row['full_art'] = 'NOT TESTED: ' + EXTERNAL[look]
            # Artbook fallback is documented in the existing test; Plumage's
            # legitimate converted pack is mandatory for a meaningful look.
            if look == 'plumage':
                row['result'] = 'UNAVAILABLE'; result.write_text(json.dumps(metadata, indent=2)); continue
            try:
                with tempfile.TemporaryDirectory(prefix=look + '-', dir=td) as wd:
                    wd = Path(wd)
                    binary = wd / 'film'
                    flags = ['-O1','-g','-fsanitize=address,undefined','-fno-sanitize=function,shift,alignment,pointer-overflow','-fno-sanitize-recover=all'] if a.sanitizers else ['-O2']
                    run([a.cc, '-std=gnu11', *flags, '-w', f'-DBIRD_LOOK="{look}/look.h"', '-o', binary, source], timeout=240)
                    row['film_sha256'] = digest(binary)
                    root = wd / 'tour'
                    demo['make_card'](root / 'storage')
                    card_py = repo / 'tools' / look / 'card.py'
                    if card_py.is_file():
                        run([sys.executable, '-B', card_py, root / 'storage'])
                    runtime(root)
                    script = repo / 'tools' / look / 'tour.txt'
                    log = film(binary, root, script, out / f'{look}.tour.log')
                    expected = re.findall(r'^\d+\s+p\s+(\S+)', script.read_text(), re.M)
                    observed = re.findall(r'^frame \d+ (\S+)$', log, re.M)
                    if not expected or expected != observed:
                        row['tour_unverified'] = f'incomplete checkpoints: expected {expected}, observed {observed}'
                    if not re.search(r'^(filmed \d+ frames|menu left with \d+ after \d+ frames)$', log, re.M):
                        row['tour_unverified'] = 'no normal tour termination'
                    row['tour_checkpoints'] = {'observed': len(observed), 'expected': len(expected)}
                    tour_obs = observations(log)
                    row['tour_coverage'] = coverage(tour_obs)
                    if not tour_obs:
                        raise RuntimeError('no observed launcher state in normal tour')
                    # These four authored tours used to mistake the Quit tile
                    # for Manage when optional home rows were absent. Guard
                    # the meaning of the checkpoints, not just their count.
                    menu_checkpoints = {
                        'amber': {'03-play': 'PLAY', '09-manage': 'MANAGE',
                                  '10-appearance': 'MANAGE_APPEARANCE',
                                  '11-value-changed': 'MANAGE_APPEARANCE', '16-home-again': 'HOME'},
                        'artbook': {'manage': 'MANAGE', 'appearance': 'MANAGE_APPEARANCE',
                                    'setting': 'MANAGE_APPEARANCE', 'play': 'PLAY', 'home-end': 'HOME'},
                        'birdcube': {'07-play': 'PLAY', '13-manage-screen': 'MANAGE',
                                     '14-appearance': 'MANAGE_APPEARANCE', '15-value-changed': 'MANAGE_APPEARANCE'},
                        'familiar': {'03-play': 'PLAY', '09-manage': 'MANAGE',
                                     '10-appearance': 'MANAGE_APPEARANCE', '11-value': 'MANAGE_APPEARANCE'},
                    }.get(look, {})
                    if menu_checkpoints:
                        if not re.search(r'^filmed \d+ frames$', log, re.M):
                            row['tour_unverified'] = 'tour did not finish on the menu'
                        nodes = {name: int(value) for name, value in re.findall(
                            r'^#define MENU_NODE_(\w+) (\d+)U$', (repo / 'launcher/menu.generated.h').read_text(), re.M)}
                        by_label = {entry['label']: entry for entry in tour_obs}
                        for label, node in menu_checkpoints.items():
                            entry = by_label.get(label)
                            if entry is None or entry['view'] != 0 or entry['menu'] != nodes[node]:
                                row['tour_unverified'] = f'{label}: expected menu {node}'
                                break
                    # A few looks begin inside Play rather than on Home. The
                    # actual first named checkpoint distinguishes those routes;
                    # always verify real game-view and exact path afterward.
                    # Existing author tours show these three grid looks use Right
                    # rather than Down to select Systems; Pigeonholes has an
                    # ordinary A preview before its second A launches.
                    special = {'lovebird': 'araaa', 'tanager': 'araaa', 'pigeonholes': 'araaaa'}
                    plan = plans.get(look, special.get(look, 'daaa' if tour_obs[0]['menu'] == 1 and tour_obs[0]['view'] == 0 else 'adaaa'))
                    row['plan_basis'] = {'initial_view': tour_obs[0]['view'], 'initial_menu': tour_obs[0]['menu']}
                    row['plan'] = plan
                    # Empty-card observation uses real navigation and verifies
                    # no game command. If the candidate script doesn't reach
                    # an empty-list state, that case is expressly not covered.
                    root = wd / 'empty'
                    clone_large(bases[0], root)
                    path = wd / 'empty.plan'
                    buttons(path, 'dubb')
                    empty_log = film(binary, root, path, out / f'{look}.empty.log')
                    empty_obs = observations(empty_log)
                    row['empty'] = {'observed': coverage(empty_obs),
                                    'empty_catalog_seen': any(x['catalog'] == 0 for x in empty_obs),
                                    'systems_list_seen': any(x['view'] == 2 for x in empty_obs),
                                    'no_game_request': not (root / 'run/bird/bird-launch-request').exists()}
                    if not row['empty']['no_game_request']:
                        raise RuntimeError('empty-card case emitted a launch request; inspect fixture/plan')
                    # Single-title long/Unicode path, actual requested file.
                    root = wd / 'single'
                    single_state = clone_large(bases[1], root)
                    single_fav = (single_state / 'favorites.txt').read_bytes()
                    single_recent = (single_state / 'recent.txt').read_bytes()
                    path = wd / 'single.plan'
                    buttons(path, plan)
                    single_log = film(binary, root, path, out / f'{look}.single.log')
                    row['single'] = {'observed': coverage(observations(single_log)),
                                     'catalog_seen': any(x['catalog'] == 1 for x in observations(single_log))}
                    try:
                        row['single']['request'] = exact_request(single_log, root, PATH(TARGET))
                        if (single_state / 'favorites.txt').read_bytes() != single_fav or not (single_state / 'recent.txt').read_bytes().startswith(single_recent):
                            raise RuntimeError('single game changed owner history')
                    except RuntimeError as error:
                        row['single']['unverified'] = str(error)
                    # Ordinary Menu button opens Recent; its sole prior
                    # selection is known, so the launch request must match.
                    # This fixture has its own mutable state, never game data.
                    root = wd / 'recent'
                    recent_state = clone_large(bases[10000], root)
                    before_fav = (recent_state / 'favorites.txt').read_bytes()
                    path = wd / 'recent.plan'
                    buttons(path, 'maa' if look == 'pigeonholes' else 'ma')
                    recent_log = film(binary, root, path, out / f'{look}.recent.log')
                    row['recent_view'] = {'observed': coverage(observations(recent_log))}
                    try:
                        row['recent_view']['request'] = exact_request(recent_log, root, PATH(PRIOR))
                        if (recent_state / 'favorites.txt').read_bytes() != before_fav:
                            raise RuntimeError('opening prior game changed favorites')
                    except RuntimeError as error:
                        row['recent_view']['unverified'] = str(error)
                    # An ordinary owner preference can place Favorites first
                    # (documented Bird/state/home-tiles). Accept only the exact
                    # starred path; candidate A sequence may need look review.
                    root = wd / 'favorite'
                    favorite_state = clone_large(bases[10000], root)
                    if tour_obs[0]['menu'] != 1:
                        (favorite_state / 'home-tiles').write_text('favorites listen read watch create tools recent manage quit\n')
                    before_fav = (favorite_state / 'favorites.txt').read_bytes()
                    path = wd / 'favorite.plan'
                    buttons(path, 'ddddaa' if tour_obs[0]['menu'] == 1 else 'aaa' if look == 'pigeonholes' else 'aa')
                    favorite_log = film(binary, root, path, out / f'{look}.favorite.log')
                    row['favorite_view'] = {'observed': coverage(observations(favorite_log))}
                    try:
                        row['favorite_view']['request'] = exact_request(favorite_log, root, PATH(FAVORITE))
                        if (favorite_state / 'favorites.txt').read_bytes() != before_fav:
                            raise RuntimeError('opening favorite changed starred choices')
                    except RuntimeError as error:
                        row['favorite_view']['unverified'] = str(error)
                    # Browser-style cursor/back replay on the large card. A
                    # candidate prefix ends just before the launch button; the
                    # observations prove whether it actually entered a games
                    # list. Wrong navigation is an unexercised plan, not a
                    # product failure. No real game is opened by the host film.
                    root = wd / 'browse'
                    clone_large(bases[10000], root)
                    path = wd / 'browse.plan'
                    buttons(path, (plan[:-2] if look == 'pigeonholes' else plan[:-1]) + ('r' * 12 + 'R' if look in special or look == 'dunnock' else 'd' * 12) + 'b')
                    browse_log = film(binary, root, path, out / f'{look}.browse.log')
                    browse_obs = observations(browse_log)
                    row['large_navigation'] = {'observed': coverage(browse_obs),
                                               'catalog_seen': any(x['catalog'] == 10000 for x in browse_obs),
                                               'no_game_request': not (root / 'run/bird/bird-launch-request').exists()}
                    if not row['large_navigation']['no_game_request']:
                        row['large_navigation']['unverified'] = 'the candidate navigation unexpectedly requested an action; no game was executed'
                    # Start a fresh launcher on an identical indexed 10k owner
                    # card; deliberately omit art for the selected long name.
                    root = wd / 'large'
                    state = clone_large(bases[10000], root)
                    favorites_before = (state / 'favorites.txt').read_bytes()
                    recent_before = (state / 'recent.txt').read_bytes()
                    path = wd / 'launch.plan'
                    buttons(path, plan)
                    row['plan'] = plan
                    launch_log = film(binary, root, path, out / f'{look}.launch.log')
                    row['large'] = {'observed': coverage(observations(launch_log)),
                                    'catalog_seen': any(x['catalog'] == 10000 for x in observations(launch_log))}
                    request = exact_request(launch_log, root, PATH(TARGET))
                    row['game_request'] = request
                    if (state / 'favorites.txt').read_bytes() != favorites_before:
                        raise RuntimeError('favorite selection changed during ordinary game request')
                    recent = (state / 'recent.txt').read_bytes()
                    if not recent.startswith(recent_before) or recent.decode().splitlines()[-1] != PATH(TARGET):
                        raise RuntimeError('ordinary launch did not retain prior recent path and append selected game')
                    # Only remove the launch markers/requests: retain genuine
                    # UI/frame resume files produced by the first run.
                    for name in ('bird-first-frame-ready', 'bird-launch-request'):
                        (root / 'run/bird' / name).unlink(missing_ok=True)
                    buttons(path, 'aa' if look == 'pigeonholes' else 'a')
                    exact_request(film(binary, root, path, out / f'{look}.return.log'), root, PATH(TARGET))
                    if ((state / 'favorites.txt').read_bytes() != favorites_before or
                        not (state / 'recent.txt').read_bytes().startswith(recent)):
                        raise RuntimeError('reopening selection changed prior owner history')
                    row['large_same_selection'] = True
                    row['exact_large_path_pass'] = True
                    if any('unverified' in row[name] for name in ('single', 'large_navigation', 'recent_view', 'favorite_view')) or 'tour_unverified' in row:
                        row['result'] = 'REVIEW'
                    else:
                        row['result'] = 'PASS' if look != 'artbook' else 'FALLBACK PASS'
                    # Additional view/cursor/page coverage remains explicit;
                    # no overall pass of all aspects is implied by path pass.
            except (RuntimeError, OSError, subprocess.SubprocessError, UnicodeError, ValueError) as e:
                row['result'] = 'REVIEW'
                row['detail'] = str(e)
            result.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            print(look, row['result'], row.get('detail', ''), flush=True)
    # Always retains an explicit inventory; unavailable asset and REVIEW rows
    # are not passes. No environment facility silently becomes a pass.
    return 1 if any(row['result'] == 'REVIEW' for row in rows) else 0


if __name__ == '__main__':
    raise SystemExit(main())
