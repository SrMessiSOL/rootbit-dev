"""Declarations, expressions and structured statements for Rootbit 0.5."""
import ast
import keyword
from dataclasses import dataclass, field
from .codec import decode, TOKENS

SPL22 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SPL = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SIZES = {"u32": 4, "u8": 1, "u64": 8, "pubkey": 32}
META = {"key": (8, "pubkey"), "owner": (40, "pubkey"), "lamports": (72, "u64"),
        "size": (80, "u64"), "is_signer": (1, "u8"), "is_writable": (2, "u8")}
TOKEN_FIELDS = {"mint": (88, "pubkey"), "authority": (120, "pubkey"),
                "balance": (152, "u64"), "status": (196, "u8"),
                "delegate_option": (160, "u32"), "close_authority_option": (217, "u32")}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def ident(word):
    check(word.isidentifier() and not keyword.iskeyword(word) and word not in TOKENS,
          f"invalid or reserved name '{word}'")
    return word


def address(value):
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    check(isinstance(value, str) and 32 <= len(value) <= 44, "expected quoted base58 address")
    n = 0
    for ch in value:
        check(ch in alphabet, "invalid base58 address")
        n = n * 58 + alphabet.index(ch)
    raw = bytes(len(value) - len(value.lstrip("1"))) + n.to_bytes((n.bit_length()+7)//8, "big")
    check(len(raw) == 32, "expected a 32-byte address")
    return raw


def expression(words):
    if len(words)==1 and isinstance(words[0],ast.expr):return words[0]
    try:
        node = ast.parse(" ".join(words), mode="eval").body
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("malformed expression") from exc
    check(sum(1 for _ in ast.walk(node)) <= 256, "expression too complex")
    return node


def fields(tokens, base):
    result, pos = {}, base
    check(len(tokens) % 3 == 0, "expected fields such as amount:u64")
    for i in range(0, len(tokens), 3):
        name, sep, kind = tokens[i:i+3]
        check(sep == ":" and kind in SIZES and kind != "u32", "expected field type u8, u64 or pubkey")
        check(name.isidentifier() and not keyword.iskeyword(name) and name not in result,
              f"invalid or duplicate field '{name}'")
        result[name] = (pos, kind)
        pos += SIZES[kind]
    check(pos <= 32767, "layout too large")
    return result, pos - base


@dataclass
class Account:
    name: str
    flags: set = field(default_factory=set)
    fields: dict = field(default_factory=dict)
    size: int | None = None
    target: bytes | None = None
    reg: int | None = None
    slot: int | None = None

    def lookup(self, key):
        check(key in self.fields or key in META, f"unknown field '{self.name}.{key}'")
        return self.fields.get(key, META.get(key))


class Program:
    def __init__(self, blob):
        self.name = None
        self.inputs, self.accounts, self.functions = {}, {}, {}
        self.input_size = 0
        self.pdas, self.body = [], []
        self.contracts = []
        self.names = set()
        self.has_input = False
        self.binary_ir = blob.startswith(b"RB\x06\x01")
        for line, words in enumerate(decode(blob), 1):
            if not words:
                continue
            try:
                self.parse_row(line, words)
            except (ValueError, IndexError, SyntaxError) as exc:
                raise ValueError(f"line {line}: {exc or 'malformed declaration'}") from exc
        check(self.name and self.body and self.body[-1][1] == ["accept"], "missing final accept")
        check(len(self.accounts) <= 32, "at most 32 accounts")

    def declare(self, word):
        check(ident(word) not in self.names, f"duplicate name '{word}'")
        self.names.add(word)
        return word

    def parse_row(self, line, words):
        head, tail = words[0], words[1:]
        if self.name is None:
            check(head == "program" and len(tail) == 1, "start with program NAME")
            self.name = ident(tail[0])
            return
        if head in ("invariant","ensures"):
            check(not self.body and self.binary_ir,"place contracts before executable statements in binary IR")
            self.contracts.append((line,head,expression(tail)))
            return
        if head not in ("program", "input", "account", "callee", "pda", "fn"):
            self.body.append((line, words))
            return
        check(not self.body, "declarations must precede statements")
        if head == "input":
            check(not self.has_input, "duplicate input")
            self.has_input = True
            self.inputs, self.input_size = fields(tail, 0)
            for name in self.inputs:
                self.declare(name)
        elif head == "account":
            check(tail, "expected an account name")
            a = Account(self.declare(tail.pop(0)))
            while tail and tail[0] in {"signer", "mut", "owned", "token", "token2022", "mint2022", "clockvar"} and tail[1:2] != [":"]:
                flag = tail.pop(0)
                check(flag not in a.flags, f"duplicate modifier {flag}")
                a.flags.add(flag)
            if "clockvar" in a.flags:
                check(not tail and a.flags=={"clockvar"},"clockvar is read only")
                a.fields={"slot":(88,"u64"),"unix_timestamp":(120,"u64")}
                a.size=40
            elif "mint2022" in a.flags:
                check(not tail and a.flags<={"mint2022","mut"},"invalid mint layout")
                a.fields={"supply":(124,"u64"),"decimals":(132,"u8")}
            elif "token2022" in a.flags:
                check(not tail and not a.flags.intersection({"owned","token"}), "invalid token2022 layout")
                a.fields=TOKEN_FIELDS
            elif "token" in a.flags:
                check(not tail and "owned" not in a.flags, "token accounts have a fixed layout and owner")
                a.fields, a.size = TOKEN_FIELDS, 165
            elif tail:
                a.fields, a.size = fields(tail, 88)
                check(not (a.fields.keys() & META.keys()), "field shadows account metadata")
            self.accounts[a.name] = a
        elif head == "callee":
            check(len(tail) == 2 and tail[1].startswith('"'), 'expected callee NAME "base58"')
            name = self.declare(tail[0])
            self.accounts[name] = Account(name, target=address(ast.literal_eval(tail[1])))
        elif head == "pda":
            check(len(tail) >= 3 and tail[1] == "=", 'expected pda NAME = ["prefix", signerAccount.key]')
            seeds = expression(tail[2:])
            check(isinstance(seeds, ast.List) and 1 <= len(seeds.elts) <= 15, "expected 1 to 15 PDA seeds")
            self.pdas.append((line, tail[0], seeds.elts))
        elif head == "fn":
            check("=" in tail, "expected fn f(a, b) = expression")
            sep = tail.index("=")
            decl = expression(tail[:sep])
            check(isinstance(decl, ast.Call) and isinstance(decl.func, ast.Name) and not decl.keywords
                  and all(isinstance(p, ast.Name) for p in decl.args), "expected fn NAME(parameters)")
            name = self.declare(decl.func.id)
            params = [ident(p.id) for p in decl.args]
            check(len(params) == len(set(params)), "duplicate parameter")
            body = expression(tail[sep+1:])
            for node in ast.walk(body):
                if isinstance(node, ast.Name):
                    check(node.id in params or node.id in self.functions, "functions use only parameters and earlier functions")
                check(isinstance(node, (ast.Name, ast.Constant, ast.Call, ast.BinOp, ast.operator, ast.Load)),
                      "expected a numeric function")
            self.functions[name] = (params, body)
        else:
            raise ValueError("duplicate program declaration")

