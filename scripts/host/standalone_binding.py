import uuid
from phase9_target import pinned, require


def r2_binding(out, userdata):
    """Return the verified boot GUID in on-disk GPT order. No device I/O."""
    import json
    records = list(out.glob('private-r2-*'))
    require(len(records) == 1 and not records[0].is_symlink(), 'R2 capture selection')
    raw = pinned(records[0]/'identity.json',
                 '82c9d6276dca7106fb88c789352116470f57923637e9f6898d829578aff3f7f5')
    evidence = json.loads(raw)
    require(set(evidence) == {'boot_a', 'userdata'}, 'R2 targets')
    for name, expected in [('boot_a', (3,19,163552,188127)), ('userdata', (4,27,3903744,61855738))]:
        record = evidence[name]
        require(tuple(record[k] for k in ('lun','index','first','last')) == expected, 'R2 geometry')
    boot = uuid.UUID(evidence['boot_a']['uuid'])
    require(boot.int and boot.bytes_le != userdata and
            uuid.UUID(evidence['userdata']['uuid']).bytes_le == userdata, 'R2 identity')
    return boot.bytes_le
