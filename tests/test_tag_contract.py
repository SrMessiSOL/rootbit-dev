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


class Tags(unittest.TestCase):
    def test_tag_reads(self):
        for token in ('token', 'token2022'):
            for field, offset in [('delegate_option',72), ('close_authority_option',129)]:
                for opt in (False, True):
                    for value in [0, 1, 256, 2**31, 2**32-1]:
                        image = build(token, f's.{field} == {value}', opt)
                        data = bytearray(165)
                        data[108] = 1
                        struct.pack_into('<I', data, offset, value)
                        self.assertEqual(execute(image, data, token), 0)
                        for i in range(32):
                            changed = data.copy()
                            changed[offset+i//8] ^= 1 << (i%8)
                            self.assertEqual(execute(image, changed, token), 6009)
                        for size in (offset,offset+1,offset+2,offset+3,164):
                            self.assertNotEqual(execute(image, data[:size], token), 0)
