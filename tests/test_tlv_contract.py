"""Single-token, read-only ABI checks on the emitted sBPF instruction stream."""
import struct
import unittest
from rb import ir
from rb.compiler import Compiler
from rb.language import Program, address, SPL, SPL22


def build(token, expression, optimize):
    text = f'program query\naccount s {token}\nrequire {expression} else 6009\naccept\n'
    return Compiler(Program(ir.encode(text)), optimize).build()[0]


def execute(binary, payload, token='token2022'):
    data = bytearray(8 + 10336 + ((len(payload)+7)//8) * 8 + 40 + 4096)
    data[0], data[8] = 1, 255
    data[48:80] = address(SPL if token == 'token' else SPL22)
    data[88:96] = len(payload).to_bytes(8, 'little')
    data[96:96+len(payload)] = payload
    mask = (1 << 64) - 1
    r = [0]*11
    r[10] = len(data)
    pc = 120
    for _ in range(4096):
        if pc < 120 or pc + 8 > len(binary):
            raise AssertionError('bad jump')
        op, pair, off, imm = struct.unpack_from('<BBhi', binary, pc)
        pc += 8
        dst, src = pair % 16, pair // 16
        x, y = r[dst], r[src] if op & 8 else imm & mask
        if op == 0x95:
            return r[0]
        if op == 0x18:
            r[dst] = (imm & 0xffffffff) | (struct.unpack_from('<I',binary,pc+4)[0] << 32)
            pc += 8
        elif op in (0x71, 0x69, 0x61, 0x79):
            width = {0x71:1, 0x69:2, 0x61:4, 0x79:8}[op]
            at = r[src]+off
            if not 0 <= at <= len(data)-width:
                raise AssertionError('bad load')
            r[dst] = int.from_bytes(data[at:at+width], 'little')
        elif op == 0x7b:
            at = r[dst]+off
            if not len(data)-4096 <= at <= len(data)-8:
                raise AssertionError('unexpected store')
            struct.pack_into('<Q', data, at, r[src])
        elif op == 5:
            pc += 8*off
        elif op & 7 == 5:
            if {1:x==y, 2:x>y, 3:x>=y, 5:x!=y, 10:x<y, 11:x<=y}[op>>4]:
                pc += 8*off
        elif op & 7 == 7:
            r[dst] = {0:x+y, 1:x-y, 4:x|y, 5:x&y, 10:x^y, 11:y}[op>>4] & mask
        else:
            raise AssertionError(hex(op))
    raise AssertionError('step limit')


class Tlv(unittest.TestCase):
    def test_records(self):
        base = bytearray(166)
        base[108], base[165] = 1, 2
        target = struct.pack('<HHQ', 2, 8, 257)
        unknown = struct.pack('<HH', 65535, 2) + b'XX'
        empty = struct.pack('<HH', 65535, 0)
        for opt in (False, True):
            for suffix in ('', '_compat'):
                for name, args, want in [('has_extension','',1), ('extension_u8',', 0',1),
                                         ('extension_u64',', 0',257)]:
                    expr = f'{name}{suffix}(s, TransferFeeAmount{args}) == {want}'
                    image = build('token2022', expr, opt)
                    self.assertEqual(execute(image, base+target), 0)
                    for prefix in (empty, unknown, empty*4 + unknown):
                        self.assertEqual(execute(image, base+prefix+target), 0 if suffix else 7)
                    for n in range(1,len(unknown)):
                        self.assertEqual(execute(image, base+unknown[:n]), 7)
                    for n in range(1,len(target)):
                        self.assertEqual(execute(image, base+target[:n]), 7)
                    self.assertEqual(execute(image, base+b'\xff'*5), 7)
                    if not args:
                        self.assertEqual(execute(image, base+empty), 6009 if suffix else 7)
