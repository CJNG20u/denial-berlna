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
import re
import struct
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

HDR_FMT = ">4sLLQQL" + "Q" * 10 + "QLL"


def parse_vbmeta(blob):
    if len(blob) < 256 or blob[:4] != b"AVB0":
        raise ValueError("missing or truncated AVB0 header")
    (_, _maj, _min, auth_sz, aux_sz, alg, hash_off, hash_sz, sig_off, sig_sz,
     pk_off, pk_sz, _pkm_off, _pkm_sz, desc_off, desc_sz, rb_idx, flags,
     rb_loc) = struct.unpack(HDR_FMT, blob[:struct.calcsize(HDR_FMT)])
    if 256 + auth_sz + aux_sz > len(blob):
        raise ValueError("truncated vbmeta auth or auxiliary block")
    for offset, size, extent in (
        (hash_off, hash_sz, auth_sz), (sig_off, sig_sz, auth_sz),
        (pk_off, pk_sz, aux_sz), (desc_off, desc_sz, aux_sz),
    ):
        if offset + size > extent:
            raise ValueError("vbmeta field extends beyond its block")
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
    key_bits = {1: 2048, 2: 4096, 3: 8192}.get(v["alg"])
    if key_bits is None:
        raise ValueError("unsupported vbmeta signature algorithm")
    if (len(v["pk"]) != 8 + key_bits // 4 or len(v["sig"]) != key_bits // 8
            or len(v["hash"]) != 32):
        raise ValueError("unexpected vbmeta key, signature, or digest size")
    nbits, = struct.unpack(">L", v["pk"][:4])
    if nbits != key_bits:
        raise ValueError("vbmeta key size does not match signature algorithm")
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


def partition_name(value):
    name = value.decode("ascii")
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError("invalid AVB partition name")
    return name


def descriptors(d):
    offset = 0
    while offset < len(d):
        if len(d) - offset < 16:
            raise ValueError("truncated AVB descriptor header")
        tag, size = struct.unpack_from(">QQ", d, offset)
        end = offset + 16 + size
        if end > len(d) or size % 8:
            raise ValueError("invalid AVB descriptor extent")
        body = d[offset + 16:end]
        if tag == 2:  # hash
            if len(body) < 116:
                raise ValueError("short AVB hash descriptor")
            image_size, algorithm, plen, slen, dlen, _flags = struct.unpack_from(">Q32sLLLL", body)
            if algorithm.rstrip(b"\0") != b"sha256" or dlen != 32 or not image_size:
                raise ValueError("unsupported AVB hash descriptor")
            start = 116 + plen
            if start + slen + dlen > len(body):
                raise ValueError("truncated AVB hash descriptor data")
            yield ("hash", partition_name(body[116:start]), image_size,
                   body[start:start + slen], body[start + slen:start + slen + dlen])
        elif tag == 4:  # chain partition
            if len(body) < 76:
                raise ValueError("short AVB chain descriptor")
            location, plen, klen, _flags = struct.unpack_from(">LLLL", body)
            start = 76 + plen
            if start + klen > len(body) or not klen or not location:
                raise ValueError("invalid AVB chained key or rollback location")
            yield ("chain", partition_name(body[76:start]), location, None, body[start:start + klen])
        offset = end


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
    locations = {top["rollback_location"]}
    for kind, name, location, _, delegated_key in descriptors(top["desc"]):
        if kind == "chain":
            if name in order or location in locations:
                raise ValueError("duplicate AVB partition name or rollback location")
            child = parse_vbmeta(open(os.path.join(fw, f"{name}.img"), "rb").read())
            if child["pk"] != delegated_key:
                raise ValueError("child vbmeta key does not match the parent chain descriptor")
            if any(desc[0] == "chain" for desc in descriptors(child["desc"])):
                raise ValueError("nested AVB chains are unsupported by this verifier")
            chain.append(child)
            order.append(name)
            locations.add(location)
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
    print(f"INFO  vbmeta digest over {'+'.join(order)} ({total} bytes)")
    if dev_size is not None:
        print(f"{'MATCH' if dev_size == total else 'DIFF '}  vbmeta size: firmware {total}, device {dev_size}")
    if dev_digest_file:
        dev = open(dev_digest_file).read().strip().lower()
        print(f"{'MATCH' if dev == digest else 'DIFF '}  vbmeta digest vs device ro.boot.vbmeta.digest (value not printed)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, struct.error) as error:
        sys.exit(f"AVB verification error: {error}")
