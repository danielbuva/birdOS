#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Select a fixed, stratified offscreen subset of the pinned Khronos mustpass names."""
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(sys.argv[1]) / 'external/vulkancts/mustpass/main/vk-default'


def read(name):
    return (ROOT / (name + '.txt')).read_text().splitlines()


def choose(cases, n, key):
    # Deterministic, round-robin across families before repeating a family.
    # Hash ranking avoids sampling only the first format or first operation.
    groups = defaultdict(list)
    for c in set(cases):
        groups[key(c)].append(c)
    ring = deque(deque(sorted(groups[g], key=lambda c: sha256(c.encode()).digest()))
                 for g in sorted(groups))
    result = []
    while ring and len(result) < n:
        group = ring.popleft()
        result.append(group.popleft())
        if group:
            ring.append(group)
    if len(result) != n:
        raise ValueError(f'only {len(result)} candidates for quota {n}')
    return result


def fields(n):
    return lambda c: '.'.join(c.split('.')[:n])


descriptors = read('descriptor-indexing')
subgroups = [c for c in read('subgroups') if c.split('.')[2] in
             {'arithmetic','ballot','ballot_broadcast','ballot_mask','ballot_other','basic',
              'builtin_mask_var','builtin_var','clustered','quad','shape','shuffle','size_control','vote'}]
images = read('image/load-store') + read('image/store') + read('image/load-store-lod')
consistency = read('image/store-load-consistency')
render = [c for c in read('renderpasses') if c.split('.')[2] in ('renderpass1','renderpass2')]
# Use every explicit extent; the remaining sample spans allocation and format families.
extents = [c for c in render if '.render_size_' in c]
render_other = [c for c in render if c.split('.')[3] in ('dedicated_allocation','suballocation')
                and c.split('.')[4] in ('attachment','formats','simple','multisample','sampleread',
                                       'load_store_op_none','unused_attachment','attachment_write_mask')]
indirect = [c for c in read('draw') if c.startswith('dEQP-VK.draw.renderpass.') and 'indirect' in c]
draw_cases = []
for family, quota in [('basic_draw',120),('indexed_draw',32),('indirect_draw',220),
                      ('indirect_instanced',4),('instanced',74)]:
    draw_cases += choose([c for c in indirect if c.split('.')[3] == family], quota, fields(5 if family != 'instanced' else 4))
sync = []
for f in ('synchronization','synchronization2'):
    sync.extend(c for c in read(f) if c.split('.')[2] in ('basic','smoke') or '.op.single_queue.' in c)

selected = [
    ('descriptor indexing', sorted(descriptors)),
    ('subgroups', choose(subgroups, 700, fields(4))),
    ('image load/store', sorted(consistency) + choose(images, 685-len(consistency), fields(5))),
    ('render passes', sorted(extents) + choose(render_other, 650-len(extents), fields(5))),
    ('indirect draws', draw_cases),
    ('synchronization', choose(sync, 3000-len(descriptors)-700-685-650-450, fields(5))),
]
all_cases = [c for _, group in selected for c in group]
assert len(all_cases) == len(set(all_cases)) == 3000
print('# Khronos VK-GL-CTS vulkan-cts-1.4.7.2: selected mustpass case names, not full conformance.')
for name, group in selected:
    print(f'# {name}: {len(group)}')
    print('\n'.join(group))
