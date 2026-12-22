"""Offline experiment. Compare checked aggregation with chained subtraction."""
from hashlib import sha256
from pathlib import Path
from struct import pack_into,unpack_from
import sys


def aggregate(image):
    if sha256(image).hexdigest()!='cabe6534142f7912e505b28b8afcb37e331412b02bace5c89748c53ed5b4f4b4':
        raise ValueError('requires pinned compact37')
    result=bytearray(image)
    fail=30+unpack_from('<h',image,120+29*8+2)[0]
    def emit(i,opcode,d,s):
        pack_into('<BBhi',result,120+8*i,opcode,d+16*s,fail-i-1 if opcode==173 else 0,0)
    def add(i,d,s):
        emit(i,15,d,s)
        emit(i+1,173,d,s)
    def deduct(i,d,s):
        emit(i,173,d,s)
        emit(i+1,31,d,s)
    add(29,0,8)
    add(31,0,6)
    deduct(33,9,0)
    # Reorder the two loads so each addition checks its own carry.
    result[120+36*8:120+37*8]=image[120+38*8:120+39*8]
    result[120+39*8:120+40*8]=image[120+41*8:120+42*8]
    add(37,5,3)
    add(40,5,3)
    deduct(42,7,5)
    return bytes(result)


if __name__=='__main__':
    Path(sys.argv[2]).write_bytes(aggregate(Path(sys.argv[1]).read_bytes()))
