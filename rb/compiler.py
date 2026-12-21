"""Lower Rootbit's checked, loop-free statements to direct Solana sBPF."""
import ast
from . import opt, schedule, tlv, terminal
from .language import Program, SPL, SPL22, SIZES, address, check, expression
from .sbpf import Assembler, FP, FIND_PDA, INVOKE, elf, SHA256, CURVE_POINT

OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Mod: "%",
       ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}
FALSE = {ast.Eq: "!=", ast.NotEq: "==", ast.Lt: ">=", ast.LtE: ">",
         ast.Gt: "<=", ast.GtE: "<"}


class Compiler(Assembler):
    def __init__(self, program, optimize=True):
        super().__init__()
        self.p = program
        self.ratios = set()
        self.compact_errors = False
        self.short_power = optimize
        self.fast_returns = optimize
        self.specialize = optimize
        self.live_alloc = False
        self.paired = False
        self.adaptive = False
        self.global_alloc = False
        self.tuned = False
        self.precision = False
        self.compact_wide=False
        self.fused=False
        self.optimize = optimize
        self.late = optimize
        self.relative = {}
        self.ready_descriptors = set()
        self.reg_input = False
        self.sections = []
        self.cached_key = None
        self.locals, self.signed = {}, {}
        self.blocks = []
        self.in_data = self.reserve(8)
        self.pid = self.reserve(8)
        self.fixed = None
        self.visits = 0
        self.modern = optimize and program.binary_ir
        self.facts = {}
        self.proof_facts = {k: (0,255 if t=="u8" else opt.MAX)
                            for k,(_,t) in program.inputs.items() if t!="pubkey"}
        self.pinned = {}
        self.free = list(range(6+len(program.accounts),10)) if self.modern and not any(w[0]=="invoke" for _,w in program.body) else []
        self.uses = set()
        if self.modern:
            for _,row in program.body:
                for t in row:
                    if isinstance(t,ast.expr):
                        self.uses.update(x.id for x in ast.walk(t) if isinstance(x,ast.Name))

    record_bias=0

    def error(self, code):
        return super().error(1 if self.compact_errors and code < 16 else code)

    def load(self,dst,base,off=0,size=8):
        super().load(dst,base,off+(self.record_bias if base==1 else 0),size)

    def store(self,base,off,src,size=8):
        super().store(base,off+(self.record_bias if base==1 else 0),src,size)

    def account(self, name):
        check(name in self.p.accounts, f"unknown account '{name}'")
        return self.p.accounts[name]

    def base(self, a, scratch=5):
        if a.reg is not None:
            return a.reg
        self.load(scratch, FP, a.slot)
        return scratch

    def key_constant(self, base, offset, data, status):
        # During record parsing r1 is the cursor, r2 the only scratch.
        # Keep four words live until another literal key replaces them.
        keep = self.optimize and base == 1
        for word, reg in zip(range(0, 32, 8), (0, 3, 4, 5) if keep else (3,)*4):
            self.load(2, base, offset + word)
            if not keep or data != self.cached_key:
                self.const(reg, int.from_bytes(data[word:word+8], "little"))
            self.check("!=", 2, reg, status, reg=True)
        self.cached_key = data if keep else None

    def compare_keys(self, first, second, fail, equal=True):
        # Two base registers must remain valid while r2 and r3 hold the words.
        done = self.label()
        for word in range(0, 32, 8):
            self.load(2, first[0], first[1] + word)
            self.load(3, second[0], second[1] + word)
            self.branch("!=", 2, 3, fail if equal else done, reg=True)
        if not equal:
            self.jump(fail)
            self.mark(done)

    def parse_input(self):
        self.load(2, 1)
        self.check("!=", 2, len(self.p.accounts), 1)
        self.alu("+", 1, 8)
        for i, a in enumerate(self.p.accounts.values()):
            # The account record starts at its duplicate marker. Every account
            # must be distinct, so the shortened duplicate layout is forbidden.
            # The first ABI record cannot refer back to another account.
            if i or not (self.late and self.modern):
                self.load(2, 1, 0, 1)
                self.check("!=", 2, 255, 2)
            if i < 4:
                a.reg = 6 + i
                self.mov(a.reg, 1)
            else:
                a.slot = self.reserve(8)
                self.store(FP, a.slot, 1)
            for flag, offset in (("signer", 1), ("mut", 2)):
                if flag in a.flags:
                    self.load(2, 1, offset, 1)
                    self.check("!=", 2, 1, 2 + offset)
            if "clockvar" in a.flags:
                self.key_constant(1,8,address("SysvarC1ock11111111111111111111111111111111"),5)
            if a.target:
                self.key_constant(1, 8, a.target, 5)
                self.load(2, 1, 3, 1)
                self.check("!=", 2, 1, 5)
            self.load(2, 1, 80)
            if a.size is not None:
                self.check("!=", 2, a.size, 6)
                if "token" in a.flags:
                    self.key_constant(1, 40, address(SPL), 7)
                    self.load(2, 1, 88 + 108, 1)
                    self.check("!=", 2, 1, 7)
                self.alu("+", 1, 10336 + ((a.size + 7) & ~7))
            else:
                if "mint2022" in a.flags:
                    self.check("<",2,82,7)
                    self.check("==",2,355,7)
                    self.key_constant(1,40,address(SPL22),7)
                    self.load(2,1,133,1)
                    self.check("!=",2,1,7)
                    self.load(2,1,80)
                    plain=self.label()
                    self.branch("==",2,82,plain)
                    self.check("<",2,166,7)
                    self.load(2,1,253,1)
                    self.check("!=",2,1,7)
                    self.load(2,1,80)
                    self.mark(plain)
                if "token2022" in a.flags:
                    self.check("<",2,165,7)
                    self.check("==",2,355,7)
                    self.key_constant(1,40,address(SPL22),7)
                    self.load(2,1,196,1)
                    self.check("!=",2,1,7)
                    base_only=self.label()
                    self.load(2,1,80)
                    self.branch("==",2,165,base_only)
                    self.load(2,1,253,1)
                    self.check("!=",2,2,7)
                    self.load(2,1,80)
                    self.mark(base_only)
                # Aligned ABI. Header 88 + 10 KiB realloc padding + 8 rent.
                self.alu("+", 2, 10336 + 7)
                self.alu("&", 2, -8)
                self.alu("+", 1, 2, reg=True)
        self.load(2, 1)
        self.check("!=", 2, self.p.input_size, 8)
        self.alu("+", 1, 8)
        self.store(FP, self.in_data, 1)
        if self.p.input_size:
            self.alu("+", 1, self.p.input_size)
        self.store(FP, self.pid, 1)
        for a in self.p.accounts.values():
            if "owned" in a.flags:
                self.compare_keys((self.base(a), 40), (1, 0), self.error(9))

    def field(self, node):
        check(isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name),
              "expected account.field")
        a = self.account(node.value.id)
        off, kind = a.lookup(node.attr)
        return a, off, kind

    def relative_base(self,a,off,scratch=5):
        if a.name in self.relative:
            reg,delta=self.relative[a.name]
            if delta<=32767-80 and off+delta<=32767-31:return reg,off+delta
        return self.base(a,scratch),off

    def key(self, node, scratch):
        if isinstance(node, ast.Attribute):
            a, off, kind = self.field(node)
            if kind == "pubkey":
                return self.relative_base(a,off,scratch)
        if isinstance(node, ast.Name) and node.id in self.p.inputs:
            off, kind = self.p.inputs[node.id]
            if kind == "pubkey":
                self.load(scratch, FP, self.in_data)
                return scratch, off
        return None

    def frame_const(self, offset, value):
        if self.optimize and -(1 << 31) <= value < (1 << 31):
            self.emit(0x7a, FP, off=offset, imm=value, text=f"st64 [r10{offset:+d}], {value}")
        else:
            self.const(2, value)
            self.store(FP, offset, 2)

    def frame_ptr(self, offset, base, delta):
        self.pointer(2, base, delta)
        self.store(FP, offset, 2)

    def derive(self, name, seeds):
        a = self.account(name)
        check(name not in self.signed and not a.target, "duplicate PDA or executable target")
        fast = self.modern and self.frame < 3000
        descriptors = self.reserve(16 * (len(seeds) + (3 if fast else 1)))
        bump = self.reserve(8)
        self.signed[name] = (descriptors, len(seeds) + 1, bump)
        for i, seed in enumerate(seeds):
            desc = descriptors + i * 16
            if isinstance(seed, ast.Constant) and isinstance(seed.value, str):
                data = seed.value.encode()
                size = len(data)
                check(1 <= size <= 32, "PDA string seed must be 1..32 bytes")
                address_slot = self.reserve(size)
                for j in range(0, size, 8):
                    self.frame_const(address_slot + j, int.from_bytes(data[j:j+8], "little"))
                self.frame_ptr(desc, FP, address_slot)
            else:
                ref = self.key(seed, 5)
                check(ref is not None, "PDA seed must be a string or pubkey")
                # Copy writable data so later writes cannot change signer seeds.
                if isinstance(seed, ast.Attribute) and seed.attr != "key":
                    slot = self.reserve(32)
                    for j in range(0, 32, 8):
                        self.load(2, ref[0], ref[1] + j)
                        self.store(FP, slot + j, 2)
                    ref = (FP, slot)
                self.frame_ptr(desc, *ref)
                size = 32
            self.frame_const(desc + 8, size)
        temp = self.frame
        found = self.reserve(32)
        if fast:
            # Standard PDA preimage. Try high bumps in descending order and
            # fall back to the canonical syscall if none passes.
            done=self.label()
            tail=descriptors+16*len(seeds)
            marker=b"ProgramDerivedAddress"
            slot=self.reserve(24)
            for j in range(0,len(marker),8):
                self.frame_const(slot+j,int.from_bytes(marker[j:j+8],"little"))
            self.frame_ptr(tail,FP,bump)
            self.frame_const(tail+8,1)
            self.ready_descriptors.add(descriptors)
            self.load(2,FP,self.pid)
            self.store(FP,tail+16,2)
            self.frame_const(tail+24,32)
            self.frame_ptr(tail+32,FP,slot)
            self.frame_const(tail+40,len(marker))
            # Keep two likely hits straight-line, then continue with a
            # bounded byte counter rather than restarting the search.
            retry=self.label()
            for candidate in (255,254,253):
                self.frame_const(bump,candidate)
                if candidate==253:self.mark(retry)
                self.pointer(1,FP,descriptors)
                self.const(2,len(seeds)+3)
                self.pointer(3,FP,found)
                self.syscall(SHA256)
                self.check("!=",0,0,10)
                self.const(1,0)
                self.pointer(2,FP,found)
                self.pointer(3,FP,bump+1)
                self.syscall(CURVE_POINT)
                self.branch("==",0,1,done)
                self.check("!=",0,0,10)
            self.load(2,FP,bump,1)
            self.alu("-",2,1)
            self.store(FP,bump,2,1)
            self.repeat_bounds[len(self.insns)]=252
            self.branch("!=",2,0,retry)
        self.pointer(1, FP, descriptors)
        self.const(2, len(seeds))
        self.load(3, FP, self.pid)
        self.pointer(4, FP, found)
        self.pointer(5, FP, bump)
        self.syscall(FIND_PDA)
        self.check("!=", 0, 0, 10)
        if fast:self.mark(done)
        self.compare_keys((self.base(a), 8), (FP, found), self.error(10))
        self.frame = temp

    def reduce_remainder(self, node):
        """A bounded unsigned input below a positive literal is its own remainder."""
        if (self.modern and isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod)
                and isinstance(node.left, ast.Name) and node.left.id in self.p.inputs
                and isinstance(node.right, ast.Constant) and type(node.right.value) is int
                and 0 < node.right.value < 2**64):
            interval = self.facts.get(node.left.id)
            if interval and interval[1] < node.right.value:
                return node.left
        return node

    def value(self, node, env=None, depth=0):
        """Evaluate an unsigned expression into r2. Temporaries are stack-local."""
        self.visits += 1
        check(depth < 64 and self.visits < 50000, "expression expansion limit")
        env = env or {}
        if not env:
            node = self.reduce_remainder(node)
        if not env and schedule.schedulable(self,node):
            schedule.schedule(self,node,[2,3,4],OPS)
            return
        if isinstance(node, ast.Constant) and type(node.value) is int:
            check(0 <= node.value < 1 << 64, "constant outside u64")
            self.const(2, node.value)
        elif isinstance(node, ast.Name):
            if node.id in env:
                self.load(2, FP, env[node.id])
            elif node.id in self.pinned:
                self.mov(2,self.pinned[node.id])
            elif node.id in self.locals:
                self.load(2, FP, self.locals[node.id][0])
            else:
                check(node.id in self.p.inputs, f"unknown variable '{node.id}'")
                off, kind = self.p.inputs[node.id]
                check(kind != "pubkey", "expected integer, got pubkey")
                if not self.reg_input:
                    self.load(5, FP, self.in_data)
                self.load(2, 1 if self.fixed else (0 if self.reg_input else 5), off+(self.fixed or 0), SIZES[kind])
        elif isinstance(node, ast.Attribute):
            a, off, kind = self.field(node)
            check(kind != "pubkey", "expected integer, got pubkey")
            self.load(2, *self.relative_base(a,off), SIZES[kind])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            if name not in self.p.functions and name in ("muldiv","muldiv_up","muldiv_strict","pow_scaled"):
                from .ratio import invoke
                invoke(self,node,env,depth)
                return
            if name in ("__rb17quot","__rb17remlo","__rb17remhi"):
                from .division import emit
                emit(self,node,env,depth)
                return
            if name.removesuffix("_compat") in ("has_extension","extension_u8","extension_u64"):
                tlv.emit(self,node)
                return
            check(name in self.p.functions, f"unknown function '{name}'")
            params, body = self.p.functions[name]
            check(not node.keywords and len(params) == len(node.args), f"wrong argument count for {name}")
            # Substitute only when parameters are evaluated once in source order.
            if (self.optimize and isinstance(body, ast.BinOp)
                    and isinstance(body.left, ast.Name) and isinstance(body.right, ast.Name)
                    and [body.left.id, body.right.id] == params):
                self.value(ast.BinOp(node.args[0], body.op, node.args[1]), env, depth+1)
                return
            saved, args = self.frame, {}
            for param, arg in zip(params, node.args):
                self.value(arg, env, depth+1)
                args[param] = self.reserve(8)
                self.store(FP, args[param], 2)
            self.value(body, args, depth+1)
            self.frame = saved
        elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
            op = OPS[type(node.op)]
            saved = self.frame
            self.value(node.left, env, depth+1)
            safe = self.modern and not env and opt.bounds(node,self.facts) is not None
            if safe and isinstance(node.right,ast.Constant) and 0<=node.right.value<2**31:
                self.alu(op,2,node.right.value)
                return
            if self.modern and ast.dump(node.left)==ast.dump(node.right):
                self.mov(3,2)
            elif self.optimize and isinstance(node.right, (ast.Name, ast.Attribute)):
                # A leaf is a single load, possibly preceded by a base load in r5.
                self.value(node.right, env, depth+1)
                opcode, _, src, off, imm, text = self.insns.pop()
                self.emit(opcode, 3, src, off, imm, text.replace(" r2,", " r3,"))
            elif self.optimize and isinstance(node.right, ast.Constant) and type(node.right.value) is int:
                self.const(3, node.right.value)
            else:
                scratch = self.reserve(8)
                self.store(FP, scratch, 2)
                self.value(node.right, env, depth+1)
                self.mov(3, 2)
                self.load(2, FP, scratch)
            self.frame = saved
            if safe:
                self.alu(op,2,3,reg=True)
                return
            if op == "-":
                self.check("<", 2, 3, 11, reg=True)
            elif op in ("/", "%"):
                self.check("==", 3, 0, 11)
            elif op == "*":
                ok = self.label()
                self.branch("==", 3, 0, ok)
                if self.fixed and 4 in self.pinned.values():
                    spill=self.reserve(8)
                    self.store(FP,spill,4)
                self.const(4, -1)
                self.alu("/", 4, 3, reg=True)
                self.check(">", 2, 4, 11, reg=True)
                if self.fixed and 4 in self.pinned.values():
                    self.load(4,FP,spill)
                    self.frame=saved
                self.mark(ok)
            self.alu(op, 2, 3, reg=True)
            if op == "+":
                self.check("<", 2, 3, 11, reg=True)
        else:
            raise ValueError("expected an unsigned expression")

    def condition(self, node, fail):
        check(isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in FALSE,
              "expected a single comparison")
        op = FALSE[type(node.ops[0])]
        left, right = node.left, node.comparators[0]
        first, second = self.key(left, 4), self.key(right, 5)
        if first or second:
            check(first and second and op in ("==", "!="), "compare two pubkeys with == or !=")
            self.compare_keys(first, second, fail, equal=op == "!=")
            return
        # Checked addition either traps or is at least either unsigned operand.
        if (self.modern and isinstance(node.ops[0],ast.GtE) and isinstance(left,ast.BinOp)
                and isinstance(left.op,ast.Add) and isinstance(right,ast.Name)
                and any(ast.dump(right)==ast.dump(x) for x in (left.left,left.right))):
            self.value(left)
            return
        lr=schedule.register(self,left) if self.fixed else None
        rr=schedule.register(self,right) if self.fixed else None
        if lr is None:
            start=len(self.insns)
            self.value(left)
            # A conditional jump leaves the compared value live on fallthrough.
            if self.modern and not self.fixed and start>=2 and len(self.insns)==start+1:
                from .sbpf import LOAD,JUMPS
                prev,branch,current=self.insns[-3:]
                if (current==prev and current[0] in LOAD.values() and current[1]!=current[2]
                    and branch[0] in JUMPS.values() and branch[1]==2
                    and not {start-1,start}.intersection(self.labels.values())):
                    self.insns.pop()
            lr=2
        if rr is not None:
            self.branch(op,lr,rr,fail,reg=True)
            return
        if isinstance(right, ast.Constant) and type(right.value) is int and 0 <= right.value < 1 << 31:
            self.branch(op, lr, right.value, fail)
        elif (self.fixed and self.late and schedule.schedulable(self,right)
              and lr!=3 and schedule.cost(right)<=2 and 4 not in self.pinned.values()):
            schedule.schedule(self,right,[3,4],OPS)
            self.branch(op,lr,3,fail,reg=True)
        elif self.modern and not self.fixed and isinstance(right,ast.Name):
            self.value(right)
            opcode,_,src,off,imm,text=self.insns.pop()
            self.emit(opcode,3,src,off,imm,text.replace(" r2,", " r3,"))
            self.branch(op,lr,3,fail,reg=True)
        else:
            slot = self.reserve(8)
            self.store(FP, slot, lr)
            self.value(right)
            self.load(3, FP, slot)
            self.frame -= 8
            self.branch(op, 3, 2, fail, reg=True)


    def invoke(self, node):
        """Build SolInstruction, SolAccountMeta and SolAccountInfo on the VM stack."""
        check(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id == "invoke" and len(node.args) == 3 and not node.keywords,
              "expected invoke(target, [permissions], [data])")
        target, args, data = node.args
        check(isinstance(target, ast.Name) and isinstance(args, ast.List)
              and isinstance(data, ast.List), "expected a named target and two lists")
        callee = self.account(target.id)
        check(callee.target is not None, "CPI requires a pinned callee")
        metas, used, signers = [], set(), []
        for entry in args.elts:
            check(isinstance(entry, ast.Call) and isinstance(entry.func, ast.Name)
                  and entry.func.id in {"read", "write", "sign", "write_sign"}
                  and not entry.keywords and len(entry.args) == 1
                  and isinstance(entry.args[0], ast.Name), "invalid CPI account permission")
            mode = entry.func.id
            a = self.account(entry.args[0].id)
            check(a.name not in used and a != callee, "duplicate CPI account or target")
            used.add(a.name)
            writable = mode in ("write", "write_sign")
            signer = mode in ("sign", "write_sign")
            check(not writable or "mut" in a.flags, f"cannot forward {a.name} as writable")
            if signer and a.name in self.signed:
                signers.append(self.signed[a.name])
            elif signer:
                check("signer" in a.flags, f"{a.name} has no signer privilege or PDA")
            metas.append((a, writable, signer))
        check(len(signers) <= 16, "too many PDA signers")
        payload = []
        for arg in data.elts:
            check(isinstance(arg, ast.Call) and isinstance(arg.func, ast.Name)
                  and arg.func.id in SIZES and arg.func.id != "u32" and len(arg.args) == 1 and not arg.keywords,
                  "encode data with u8, u64 or pubkey")
            payload.append((SIZES[arg.func.id], arg.args[0]))

        saved = self.frame
        ix = self.reserve(40)
        meta = self.reserve(max(1, len(metas)) * 16)
        infos = self.reserve(max(1, len(metas)) * 56)
        size = sum(width for width, _ in payload)
        raw = self.reserve(max(1, size))
        seeds = self.reserve(max(1, len(signers)) * 16)
        # Adjacent classic transfers share the immutable instruction header,
        # metadata flags and fixed token lengths. Rebuild all account pointers.
        reuse = self.modern and self.payment_pending and self.classic_payment(node)
        for i, (a, writable, signer) in enumerate(metas):
            base,delta = self.relative_base(a,0)
            m, info = meta + 16*i, infos + 56*i
            self.pointer(2, base, delta+8)
            self.store(FP, m, 2)
            self.store(FP, info, 2)
            if not reuse:self.frame_const(m+8, int(writable) + (int(signer) << 8))
            if self.optimize:
                # r2 already points at the key, 64 bytes before lamports.
                self.alu("+", 2, 64)
                self.store(FP, info+8, 2)
            else:
                self.frame_ptr(info+8, base, 72)
            if self.optimize and a.size is not None:
                if not reuse or i==2:self.frame_const(info+16, a.size)
            else:
                self.load(3, base, delta+80)
                self.store(FP, info+16, 3)
            # The immediate length store preserved the lamports pointer.
            if self.optimize and (a.size is None or 0 <= a.size < 2**31):
                self.alu("+",2,16)
                self.store(FP,info+24,2)
            else:
                self.frame_ptr(info+24, base, 88)
            if self.optimize:
                self.alu("-", 2, 48)
                self.store(FP, info+32, 2)
            else:
                self.frame_ptr(info+32, base, 40)
            if not reuse:self.frame_const(info+40, -1)     # unused rent epoch
            self.load(2, base, delta+1, 4)
            if self.modern and self.late:
                # The fourth byte and the remaining tail are C ABI padding.
                self.store(FP, info+48, 2, 4)
            else:
                self.alu("&", 2, 0xffffff)
                self.store(FP, info+48, 2)
        off = raw
        for width, expr in payload:
            if reuse and width==1:
                # Both legs are pinned classic transfers with the same tag.
                off += 1
                continue
            if (self.optimize and width == 1 and isinstance(expr, ast.Constant)
                    and type(expr.value) is int and 0 <= expr.value <= 255):
                self.emit(0x72, FP, off=off, imm=expr.value, text=f"st8 [r10{off:+d}], {expr.value}")
            elif width == 32:
                if (isinstance(expr,ast.Call) and isinstance(expr.func,ast.Name)
                        and expr.func.id=="program_id" and not expr.args and not expr.keywords):
                    self.load(5,FP,self.pid)
                    ref=(5,0)
                else:ref = self.key(expr, 5)
                check(ref, "expected pubkey in CPI")
                for word in range(0, 32, 8):
                    self.load(2, ref[0], ref[1]+word)
                    self.store(FP, off+word, 2)
            else:
                self.value(expr)
                if width == 1:
                    self.check(">", 2, 255, 11)
                self.store(FP, off, 2, width)
            off += width
        for i, (descriptor, count, bump) in enumerate(signers):
            if not self.late or descriptor not in self.ready_descriptors:
                self.frame_ptr(descriptor + (count-1)*16, FP, bump)
                self.frame_const(descriptor + (count-1)*16 + 8, 1)
            self.frame_ptr(seeds+16*i, FP, descriptor)
            self.frame_const(seeds+16*i+8, count)
        if not reuse:
            self.frame_ptr(ix, *self.relative_base(callee,8))
            self.frame_ptr(ix+8, FP, meta)
            self.frame_const(ix+16, len(metas))
            if self.optimize:
                self.alu("+",2,raw-meta)
                self.store(FP,ix+24,2)
            else:
                self.frame_ptr(ix+24, FP, raw)
            self.frame_const(ix+32, size)
        self.pointer(1, FP, ix)
        if self.optimize and not reuse:
            self.alu("+",2,infos-raw)
        elif self.late and reuse and signers:
            # Last seed descriptor address remains live in r2.
            self.alu("+",2,infos-signers[-1][0])
        else:
            self.pointer(2, FP, infos)
        self.const(3, len(metas))
        if self.modern and self.late and not signers:
            self.mov(4,2)  # aligned, valid stack address for an empty slice
        else:
            self.pointer(4, FP, seeds)
        self.const(5, len(signers))
        self.syscall(INVOKE)
        self.check("!=", 0, 0, 12)
        self.frame = saved

    def assign(self, target, expr):
        if isinstance(target, ast.Name):
            check(target.id in self.locals and self.locals[target.id][1],
                  "assignment requires a mutable var")
            self.value(expr)
            self.store(FP, self.locals[target.id][0], 2)
            return
        a, off, kind = self.field(target)
        check(target.attr in a.fields and {"mut", "owned"} <= a.flags,
              "field assignment requires a writable, program-owned data field")
        if kind == "pubkey":
            ref = self.key(expr, 4)
            check(ref, "assignment requires a pubkey")
            base = self.base(a)
            for word in range(0, 32, 8):
                self.load(2, ref[0], ref[1]+word)
                self.store(base, off+word, 2)
        else:
            if self.fixed and self.late and kind=="u64":
                expr = self.reduce_remainder(expr)
                r=terminal.guarded_sub(self,expr)
                if r is None:r=terminal.emit(self,expr,OPS)
                if r is not None:
                    self.store(*self.relative_base(a,off),r)
                    return
            self.value(expr)
            if kind == "u8":
                self.check(">", 2, 255, 11)
            self.store(self.base(a), off, 2, SIZES[kind])

    def classic_payment(self,node):
        """Only classic SPL Transfer preserves both account layouts across a leg."""
        if not (isinstance(node,ast.Call) and len(node.args)==3):return False
        prog,metas,data=node.args
        if not isinstance(prog,ast.Name) or self.account(prog.id).target!=address(SPL):return False
        if not isinstance(metas,ast.List) or not isinstance(data,ast.List):return False
        if len(metas.elts)!=3 or len(data.elts)!=2:return False
        for i,(item,mode) in enumerate(zip(metas.elts,("write","write","sign"))):
            if not (isinstance(item,ast.Call) and isinstance(item.func,ast.Name) and item.func.id==mode
                    and len(item.args)==1 and isinstance(item.args[0],ast.Name)):return False
            if i<2 and "token" not in self.account(item.args[0].id).flags:return False
        tag,amount=data.elts
        return (ast.dump(tag)==ast.dump(ast.parse("u8(3)",mode="eval").body)
                and isinstance(amount,ast.Call) and isinstance(amount.func,ast.Name) and amount.func.id=="u64")

    def statement(self, words):
        head = words[0]
        # Never rely on a field layout or owner after a CPI can change them.
        if head not in ("else", "end"):
            check(not self.called, "invoke must be the final operation on a path")
        if head in ("var", "let"):
            check(len(words) >= 4 and words[2] == "=", "expected var/let NAME = expression")
            name = self.p.declare(words[1])
            expr = expression(words[3:])
            start=len(self.insns)
            self.value(expr)
            if self.modern and head=="let" and isinstance(expr,(ast.Name,ast.Constant,ast.Attribute)) and name not in self.uses:
                del self.insns[start:]
                return
            if self.modern and (self.fixed or not self.blocks) and head=="let":
                b=opt.bounds(expr,self.facts)
                if isinstance(expr,ast.Attribute):b=self.facts.get(ast.dump(expr))
                if b:self.facts[name]=b
            if self.fixed and head=="let" and not self.free:
                for old,r in list(self.pinned.items()):
                    if old not in self.successors:
                        del self.pinned[old]
                        self.free.append(r)
                        break
            if head=="let" and self.free and (self.fixed or not self.blocks):
                r=self.free.pop()
                self.pinned[name]=r
                if self.fixed and isinstance(expr,ast.Attribute):
                    op,_,src,off,imm,text=self.insns.pop()
                    self.emit(op,r,src,off,imm,text.replace(" r2,",f" r{r},"))
                else:self.mov(r,2)
                return
            slot = self.reserve(8)
            self.locals[name] = (slot, head == "var")
            self.store(FP, slot, 2)
        elif head == "prove":
            if self.verify_all:return  # verified path-by-path before build returns
            check(not self.blocks and opt.prove(expression(words[1:]),self.proof_facts),
                  "cannot prove this comparison from top-level integer input guards")
        elif head == "require":
            code = 13
            if "else" in words:
                check(len(words) >= 4 and words[-2] == "else" and words[-1].isdigit()
                      and 16 <= int(words[-1]) <= 0x7fffffff, "expected else ERROR (16..2147483647)")
                code = int(words[-1])
                words = words[:-2]
            test=expression(words[1:])
            self.condition(test, self.error(code))
            if not self.blocks:
                opt.learn(test,set(self.proof_facts),self.proof_facts)
            if self.modern and (not self.blocks or self.fixed):
                immutable=set(self.p.inputs)
                if self.fixed or not self.blocks:
                    immutable.update(self.pinned)
                    immutable.update(k for k,(_,mutable) in self.locals.items() if not mutable)
                opt.learn(test,immutable,self.facts)
                if self.fixed and isinstance(test.left,ast.Attribute):
                    key=ast.dump(test.left)
                    opt.learn(ast.Compare(ast.Name(key,ast.Load()),test.ops,test.comparators),{key},self.facts)
        elif head == "if":
            check(len(self.blocks) < 64, "too many nested branches")
            otherwise = self.label()
            self.condition(expression(words[1:]), otherwise)
            self.blocks.append((otherwise, self.frame, self.locals.copy(), self.p.names.copy(), None))
        elif head in ("else", "end"):
            check(self.blocks and len(words) == 1, f"unexpected {head}")
            label, self.frame, self.locals, self.p.names, then_called = self.blocks.pop()
            if head == "else":
                check(then_called is None, "duplicate else")
                end = self.label()
                self.jump(end)
                self.blocks.append((end, self.frame, self.locals.copy(), self.p.names.copy(), self.called))
                self.called = False
            else:
                self.called = self.called or bool(then_called)
            self.mark(label)
        elif head == "close":
            check(len(words)==2 and isinstance(words[1],ast.Call),"expected close(state, recipient)")
            call=words[1]
            check(not call.keywords and len(call.args)==2 and all(isinstance(x,ast.Name) for x in call.args),"expected two accounts")
            src,dst=(self.account(n.id) for n in call.args)
            check(src!=dst and {"owned","mut"}<=src.flags and "mut" in dst.flags,"close requires distinct writable accounts and owned source")
            check("signer" in src.flags,"close requires the state signature")
            check(src.size is not None and src.size<=4096,"close requires fixed layout up to 4096 bytes")
            x,y=self.base(src,4),self.base(dst,5)
            self.load(2,x,72)
            self.load(3,y,72)
            self.alu("+",2,3,reg=True)
            self.check("<",2,3,11,reg=True)
            self.store(y,72,2)
            self.const(2,0)
            for off in range(0,src.size//8*8,8):self.store(x,88+off,2)
            for off in range(src.size//8*8,src.size):self.store(x,88+off,2,1)
            for off in (72,80,40,48,56,64):self.store(x,off,2)
            self.called=True
        elif head == "invoke":
            node=expression(words[1:] if len(words)==2 and isinstance(words[1],ast.expr) else words)
            self.invoke(node)
            if self.payment_pending:
                check(self.classic_payment(node),"second leg must be a classic SPL transfer")
                self.payment_pending=False
                self.called=True
            elif self.next_transfer and self.classic_payment(node):
                self.payment_pending=True
                if self.reg_input:
                    # Reload only if the next invocation reads instruction data.
                    nxt=self.p.body[self.body_index+1][1][1]
                    if not self.late or self.p.functions or not isinstance(nxt,ast.Call) or any(
                            isinstance(t,ast.Name) and t.id in self.p.inputs for t in ast.walk(nxt)):
                        self.load(0,FP,self.in_data)
            else:self.called=True
        elif "=" in words:
            pos = words.index("=")
            self.assign(expression(words[:pos]), expression(words[pos+1:]))
        else:
            raise ValueError(f"unknown statement '{head}'")

    def build(self, verify_all=False):
        self.verification = None
        self.verify_all = verify_all or bool(self.p.contracts)
        if self.verify_all:
            from copy import deepcopy
            original = deepcopy(self.p)
        self.sections.append(("account checks", 0))
        if not schedule.layout(self):self.parse_input()
        self.called = False
        line = 0
        saved_body=self.p.body
        try:
            for line, name, seeds in self.p.pdas:
                self.sections.append((f"line {line} PDA", len(self.insns)))
                self.derive(name, seeds)
            # All syscalls preceding the body have finished. Every CPI is
            # terminal, so r0 remains usable as an input pointer until then.
            if self.optimize and self.p.inputs and not self.fixed:
                self.sections.append(("input pointer", len(self.insns)))
                self.load(0, FP, self.in_data)
                self.reg_input = True
            if self.modern and self.late and not self.fixed:
                anchor=None
                for a in self.p.accounts.values():
                    if a.reg is not None:anchor,delta=a.reg,0
                    elif anchor is not None:self.relative[a.name]=(anchor,delta)
                    if a.size is None:anchor=None
                    elif anchor is not None:delta+=10336+((a.size+7)&~7)
            if self.fixed and self.late and self.compact_errors:
                self.p.body=schedule.peel_dispatch(self.p)
            scopes=[]
            uses=schedule.live_after(self.p.body) if self.fixed else {}
            self.payment_pending=False
            for idx,(line, words) in enumerate(self.p.body[:-1]):
                self.body_index=idx
                self.next_transfer=self.p.body[idx+1][1][0]=="invoke"
                if self.fixed and words[0] in ("else","end") and scopes:
                    facts,pinned,free=scopes[-1]
                    self.facts=facts.copy()
                    self.pinned=pinned.copy()
                    self.free=free.copy()
                    if words[0]=="end":scopes.pop()
                if self.fixed and (words[0]=="if" or "=" in words and words[0] not in ("let","var")):
                    self.facts={k:v for k,v in self.facts.items() if isinstance(k,tuple) or k.isidentifier()}
                self.sections.append((f"line {line} {words[0]}", len(self.insns)))
                if self.modern:
                    words=[opt.Fold().visit(t) if isinstance(t,ast.expr) else t for t in words]
                if self.fixed and words[0]=="if":scopes.append((self.facts.copy(),self.pinned.copy(),self.free.copy()))
                self.successors=uses.get(line,set())
                self.statement(words)
            check(not self.blocks, "missing end")
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"line {line}: {exc}") from exc
        finally:
            self.p.body=saved_body
        if self.ratios:
            from .localopt import optimize
            if self.modern and self.late:
                optimize(self)
                if self.fast_returns and self.fixed and not self.repeat_bounds:
                    schedule.inline_returns(self)
                    if self.specialize and self.compact_errors:
                        from .localopt import shorten_dispatch, reuse_zero
                        shorten_dispatch(self)
                        reuse_zero(self)
                        if self.live_alloc:
                            from .localopt import allocate
                            allocate(self)
                            if self.paired:
                                from .paired import optimize as pair_ratios
                                if self.adaptive:
                                    from .adaptive import optimize as adapt
                                    adapt(self)
                                pair_ratios(self)
                                if self.global_alloc:
                                    from .flow import optimize as flow
                                    flow(self)
                                    if getattr(self,"inline_power",False):
                                        from .dense import optimize as reduce_size
                                        reduce_size(self)
        elif self.fixed:
            if not self.repeat_bounds:schedule.coalesce(self)
            if self.late:
                terminal.forward(self)
                schedule.inline_returns(self)
                if not self.repeat_bounds:terminal.dead_copies(self)
                if self.compact_errors:terminal.tails(self)
        elif self.modern and self.late:
            schedule.dead_addresses(self)
            schedule.pair_keys(self)
            schedule.snapshots(self)
            schedule.forward_loads(self)
        self.sections.append(("returns", len(self.insns)))
        code, assembly = self.link()
        if self.verify_all:
            try:
                from .verify import verify
            except ImportError as exc:
                raise ValueError("contracts require z3-solver (install rootbit-solana[verify])") from exc
            self.verification = verify(original)
        if getattr(self,"finance_opt",False):
            from .finance36 import specialize
            result=specialize(self,elf(code))
            if getattr(self,"finance37",False):
                from .digits37 import lower
                return lower(self,result[0])
            return result
        return elf(code), assembly


def compile_program(blob, optimize=True):
    return Compiler(Program(blob), optimize).build()

