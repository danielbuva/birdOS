"""Independent expected normal logical masks; CC0."""
# Expected masks are explicit literal values, not produced by the electrical
# adapter, CPU opcode encoder, or port selection.
STATES = (
    ('neutral', (), 0x00),
    ('up', ('up',), 0x01),
    ('down', ('down',), 0x02),
    ('left', ('left',), 0x04),
    ('right', ('right',), 0x08),
    ('trigger-a', ('a',), 0x10),
    ('trigger-b', ('b',), 0x20),
    ('up-left', ('up', 'left'), 0x05),
    ('up-right', ('up', 'right'), 0x09),
    ('down-left', ('down', 'left'), 0x06),
    ('down-right', ('down', 'right'), 0x0a),
    ('left-both', ('left', 'a', 'b'), 0x34),
    ('right-both', ('right', 'a', 'b'), 0x38),
    ('both-triggers', ('a', 'b'), 0x30),
)
def expected(first, second):
    a,b = first[2],second[2]
    return bytes((a,b,b,a,b,a))
