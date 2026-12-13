#!/usr/bin/env python3
"""Independent AVB 1.x check of a stock firmware directory (host-only, read-only).

For vbmeta.img and every chained vbmeta_<x>.img next to it:
  * the auth-block hash over header+aux, and the RSA PKCS#1 v1.5 signature
    with the embedded public key;
  * each hash descriptor: sha256(salt || image[:image_size]), compared with
    the stored digest; and the AVB footer of that image;
  * the vbmeta digest as libavb computes it for ro.boot.vbmeta.digest:
    sha256 over the top-level vbmeta struct followed by each chained
    partition's vbmeta struct, in descriptor order (struct sizes only, no
    padding).

Usage: avb_verify.py <firmware-dir> [--device-digest-file F] [--device-size N]
The device digest is compared but never printed.
"""
import hashlib
import os
import struct
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

HDR_FMT = ">4sLLQQL" + "Q" * 10 + "QLL"


def parse_vbmeta(blob):
    if blob[:4] != b"AVB0":
        raise ValueError("no AVB0 magic")
    (_, _maj, _min, auth_sz, aux_sz, alg, hash_off, hash_sz, sig_off, sig_sz,
     pk_off, pk_sz, _pkm_off, _pkm_sz, desc_off, desc_sz, rb_idx, flags,
     rb_loc) = struct.unpack(HDR_FMT, blob[:struct.calcsize(HDR_FMT)])
    auth = blob[256:256 + auth_sz]
    aux = blob[256 + auth_sz:256 + auth_sz + aux_sz]
    return {
        "alg": alg, "header": blob[:256], "aux": aux,
        "hash": auth[hash_off:hash_off + hash_sz],
        "sig": auth[sig_off:sig_off + sig_sz],
        "pk": aux[pk_off:pk_off + pk_sz],
        "desc": aux[desc_off:desc_off + desc_sz],
        "size": 256 + auth_sz + aux_sz, "rollback": rb_idx,
        "flags": flags, "rollback_location": rb_loc,
    }


def check_signature(v):
    """Return (hash_ok, sig_ok, pubkey_sha1). Only SHA256_RSA* is handled."""
    if not v["pk"]:
        return (None, None, None)
    nbits, = struct.unpack(">L", v["pk"][:4])
    n = int.from_bytes(v["pk"][8:8 + nbits // 8], "big")
    key = rsa.RSAPublicNumbers(65537, n).public_key()
    signed = v["header"] + v["aux"]
    hash_ok = hashlib.sha256(signed).digest() == v["hash"]
    try:
        key.verify(v["sig"], signed, padding.PKCS1v15(), hashes.SHA256())
        sig_ok = True
    except InvalidSignature:
        sig_ok = False
    return (hash_ok, sig_ok, hashlib.sha1(v["pk"]).hexdigest())


def descriptors(d):
    o = 0
    while o + 16 <= len(d):
        tag, nb = struct.unpack(">QQ", d[o:o + 16])
        body = d[o + 16:o + 16 + nb]
        if tag == 2:  # hash
            isz, _alg, plen, slen, dlen, _fl = struct.unpack(">Q32sLLLL", body[:56])
            p = 56 + 60
            yield ("hash", body[p:p + plen].decode(), isz,
                   body[p + plen:p + plen + slen],
                   body[p + plen + slen:p + plen + slen + dlen])
        elif tag == 4:  # chain partition
            _loc, plen, klen, _fl = struct.unpack(">LLLL", body[:16])
            p = 16 + 60
            yield ("chain", body[p:p + plen].decode(), None, None, None)
        o += 16 + nb


def footer(path):
    with open(path, "rb") as f:
        f.seek(-64, 2)
        ft = f.read(64)
    if ft[:4] != b"AVBf":
        return None
    _, _maj, _min, orig, vboff, vbsz = struct.unpack(">4sLLQQQ", ft[:36])
    return orig, vboff, vbsz


def salted_digest(path, salt, size):
    h = hashlib.sha256(salt)
    with open(path, "rb") as f:
        left = size
        while left:
            c = f.read(min(left, 1 << 20))
            if not c:
                raise ValueError(f"{path} shorter than {size}")
            h.update(c)
            left -= len(c)
    return h.digest()


def main():
    fw = sys.argv[1]
    dev_digest_file = None
    dev_size = None
    args = sys.argv[2:]
    while args:
        a = args.pop(0)
        if a == "--device-digest-file":
            dev_digest_file = args.pop(0)
        elif a == "--device-size":
            dev_size = int(args.pop(0))
    fails = 0
    top = parse_vbmeta(open(os.path.join(fw, "vbmeta.img"), "rb").read())
    chain = [top]
    order = ["vbmeta"]
    for kind, name, *_ in descriptors(top["desc"]):
        if kind == "chain":
            chain.append(parse_vbmeta(open(os.path.join(fw, f"{name}.img"), "rb").read()))
            order.append(name)
    for name, v in zip(order, chain):
        hok, sok, sha1 = check_signature(v)
        ok = bool(hok and sok)
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: struct={v['size']} rollback_index={v['rollback']} "
              f"location={v['rollback_location']} flags={v['flags']} auth_hash={hok} rsa_signature={sok} "
              f"pubkey_sha1={sha1}")
    for name, v in zip(order, chain):
        for kind, part, isz, salt, dig in descriptors(v["desc"]):
            if kind != "hash":
                continue
            path = os.path.join(fw, f"{part}.img")
            ok = salted_digest(path, salt, isz) == dig
            fails += not ok
            ft = footer(path)
            print(f"{'PASS' if ok else 'FAIL'}  {part}: salted sha256 over {isz} bytes matches {name} descriptor; "
                  f"footer={'none' if not ft else f'orig={ft[0]} vbmeta@{ft[1]}+{ft[2]}'}")
    total = sum(v["size"] for v in chain)
    digest = hashlib.sha256(b"".join(
        open(os.path.join(fw, f"{n}.img"), "rb").read()[:v["size"]] for n, v in zip(order, chain))).hexdigest()
    print(f"INFO  vbmeta digest over {'+'.join(order)} ({total} bytes): {digest}")
    if dev_size is not None:
        print(f"{'MATCH' if dev_size == total else 'DIFF '}  vbmeta size: firmware {total}, device {dev_size}")
    if dev_digest_file:
        dev = open(dev_digest_file).read().strip().lower()
        print(f"{'MATCH' if dev == digest else 'DIFF '}  vbmeta digest vs device ro.boot.vbmeta.digest (value not printed)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
