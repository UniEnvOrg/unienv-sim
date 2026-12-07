"""Cryptomatte 1.4 Blender object-name hashes, represented as raw float32 bits."""

_MASK = 0xffffffff


def _rot(x, n):
    return ((x << n) | (x >> (32-n))) & _MASK


def _block(k):
    return (_rot((k * 0xcc9e2d51) & _MASK, 15) * 0x1b873593) & _MASK


def object_hash(name):
    data = name.encode('utf-8')
    end = len(data) & ~3
    h = 0
    for i in range(0, end, 4):
        h ^= _block(int.from_bytes(data[i:i+4], 'little'))
        h = (_rot(h, 13) * 5 + 0xe6546b64) & _MASK
    h ^= _block(int.from_bytes(data[end:], 'little'))
    h ^= len(data)
    h = ((h ^ (h >> 16)) * 0x85ebca6b) & _MASK
    h = ((h ^ (h >> 13)) * 0xc2b2ae35) & _MASK
    h ^= h >> 16
    if ((h >> 23) & 255) in (0, 255):
        h ^= 1 << 23  # avoid denormals and Inf/NaN in the Cryptomatte float channel
    return h
