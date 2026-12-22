"""Check the allocated stack slot and preserved value in a fee computation."""
from types import SimpleNamespace
import unittest
import z3 as z
from rb.localopt import optimize
from rb.sbpf import LOAD, STORE, ALU


def program(slot, keep):
    # r6 contains the selected amount. r1 points to output data.
    return [
        (STORE[8], 10, 6, slot, 0, 'save amount'),
        (0xbf, 2, 6, 0, 0, 'copy amount'),
        (ALU['/'], 2, 0, 0, 20, 'fee'),
        (STORE[8], 1, 2, 0, 0, 'store fee'),
        *([] if keep else [(0xb7, 6, 0, 0, 99, 'overwrite source'),
                           (STORE[8], 1, 6, 16, 0, 'record clobber')]),
        (LOAD[8], 3, 10, slot, 0, 'recover amount'),
        (STORE[8], 1, 3, 8, 0, 'store amount'),
    ]


def interpret(code, amount):
    regs = {6: amount}
    data, stack = {}, {}
    for op, dst, src, off, imm, _ in code:
        if op == STORE[8]:
            assert dst in (1,10)
            (stack if dst == 10 else data)[off] = regs[src]
        elif op == LOAD[8]:
            assert src == 10
            regs[dst] = stack[off]
        elif op == 0xbf:
            regs[dst] = regs[src]
        elif op == 0xb7:
            regs[dst] = z.BitVecVal(imm,64)
        elif op == ALU['/']:
            assert imm != 0
            regs[dst] = z.UDiv(regs[dst],imm)
        else:
            raise ValueError(op)
    return data


class SpillProof(unittest.TestCase):
    def test_selected_amount(self):
        x,y = z.BitVecs('x y',64)
        selected = z.If(z.Bool('left'),x,y)
        for slot in (-8,-128,-4096):
            for keep in (True,False):
                for boundary in (True,False):
                    with self.subTest(slot=slot,keep=keep,boundary=boundary):
                        original = program(slot,keep)
                        labels = {'join':len(original)-2} if boundary else {}
                        c = SimpleNamespace(fixed=True,repeat_bounds={},insns=list(original),
                                            labels=labels,sections=[])
                        optimize(c)
                        expected = {0:z.UDiv(selected,20),8:selected}
                        if not keep:
                            expected[16] = z.BitVecVal(99,64)
                        for code in (original,c.insns):
                            result = interpret(code,selected)
                            self.assertEqual(set(result),set(expected))
                            solver = z.Solver()
                            solver.set(timeout=5000)
                            solver.add(z.Or([result[k]!=expected[k] for k in expected]))
                            self.assertEqual(solver.check(),z.unsat)
                        reloads = [r for r in c.insns if r[0]==LOAD[8] and r[2]==10]
                        self.assertEqual(bool(reloads),boundary or not keep)
