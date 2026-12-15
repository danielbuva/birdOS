#!/usr/bin/env python3
"""Turn a sunxi U-Boot FIT (or a whole raw boot area) into the U-Boot proper
payload that SPL would place in DRAM: the 'uboot' image at its load address
followed by the first fdt, 8-byte aligned, exactly as spl_fit_append_fdt."""
import hashlib, struct, sys

def fdt_nodes(blob):
    magic, total, off_struct, off_strings = struct.unpack_from('>IIII', blob, 0)
    if magic != 0xd00dfeed:
        raise SystemExit('not an FDT')
    strings = blob[off_strings:]
    pos, path, nodes = off_struct, [], {}
    while True:
        tag, = struct.unpack_from('>I', blob, pos); pos += 4
        if tag == 1:
            end = blob.index(b'\0', pos); name = blob[pos:end].decode(); pos = (end + 4) & ~3
            path.append(name); nodes['/'.join(path)] = {}
        elif tag == 2:
            path.pop()
        elif tag == 3:
            ln, nameoff = struct.unpack_from('>II', blob, pos); pos += 8
            name = strings[nameoff:strings.index(b'\0', nameoff)].decode()
            nodes['/'.join(path)][name] = blob[pos:pos + ln]; pos = (pos + ln + 3) & ~3
        elif tag == 4:
            continue
        elif tag == 9:
            return nodes, (total + 3) & ~3
        else:
            raise SystemExit('bad FDT tag')

def image(nodes, fit, ext, name):
    props = nodes['/images/' + name]
    if 'data' in props:
        return props['data'], props
    off = struct.unpack('>I', props['data-offset'])[0]
    size = struct.unpack('>I', props['data-size'])[0]
    return fit[ext + off:ext + off + size], props

def main():
    raw = open(sys.argv[1], 'rb').read()
    start = raw.find(b'\xd0\x0d\xfe\xed', 0, 1 << 20)
    while start >= 0:
        try:
            nodes, ext = fdt_nodes(raw[start:])
            if '/images' in nodes:
                break
        except Exception:
            pass
        start = raw.find(b'\xd0\x0d\xfe\xed', start + 4, 1 << 20)
    fit = raw[start:]
    conf = nodes['/configurations']
    default = conf['default'].rstrip(b'\0').decode()
    cfg = nodes['/configurations/' + default]
    firm = cfg.get('firmware', b'uboot').split(b'\0')[0].decode()
    loadables = [x.decode() for x in cfg.get('loadables', b'').split(b'\0') if x]
    fdtname = cfg['fdt'].split(b'\0')[0].decode()
    uboot = None
    for name in [firm] + loadables:
        data, props = image(nodes, fit, ext, name)
        if props.get('os', b'').rstrip(b'\0') == b'u-boot':
            uboot, load = data, struct.unpack('>I', props['load'][-4:])[0]
    dtb, _ = image(nodes, fit, ext, fdtname)
    out = uboot + b'\0' * (-len(uboot) % 8) + dtb
    open(sys.argv[2], 'wb').write(out)
    print('load=%#x uboot=%d fdt=%d payload=%d sha256=%s' % (
        load, len(uboot), len(dtb), len(out), hashlib.sha256(out).hexdigest()))

if __name__ == '__main__':
    main()
