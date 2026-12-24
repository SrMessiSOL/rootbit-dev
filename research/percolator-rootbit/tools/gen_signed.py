"""Generate checked I256 kernels with little-endian two's-complement ABI.

The numeric specification is mathematical. Status 110 rejects values not
representable as I256; status 100 rejects zero denominators. No protocol ABI.
"""
from gen_limbs import B, ROOT, make, words, store, cmp, full_div_body, word_or

S = B // 2


def mutable_digits(source, dest, n=4):
    return [row for i in range(n) for row in (
        f"var {dest}{2*i} = {source}{i} % {B}",
        f"var {dest}{2*i+1} = {source}{i} / {B}",
    )]


def neg_mod(prefix, carry="nc", tmp="nt"):
    """Radix complement plus one, discarding carry at width 256."""
    body = [f"{carry} = 1"]
    for i in range(8):
        body += [f"{tmp} = {B-1} - {prefix}{i} + {carry}",
                 f"{prefix}{i} = {tmp} % {B}", f"{carry} = {tmp} / {B}"]
    return body


def magnitude(source, prefix, sign="negative"):
    body = mutable_digits(source, prefix)
    body += [f"let {sign} = {prefix}7 / {S}", "var nc = 0", "var nt = 0",
             f"if {sign} == 1"]
    return body + neg_mod(prefix) + ["end"]


def make_signed(name, inputs, outputs, body, note):
    return name, make(name, inputs, outputs, body, note).replace("tools/gen_limbs.py.", "tools/gen_signed.py.")


def add_sub(sub):
    name = "i256_sub" if sub else "i256_add"
    body = mutable_digits("a","ad")+mutable_digits("b","bd")
    body += [f"let asgn = ad7 / {S}",f"let bsgn = bd7 / {S}", "var carry = 0", "var t = 0"]
    for i in range(8):
        if sub:
            body += [f"var q{i} = 0",f"t = bd{i} + carry",f"if ad{i} >= t",
                     f"q{i} = ad{i} - t", "carry = 0", "else",
                     f"q{i} = {B} + ad{i} - t","carry = 1","end"]
        else:
            body += [f"t = ad{i} + bd{i} + carry",f"let q{i} = t % {B}",f"carry = t / {B}"]
    body += [f"let qsgn = q7 / {S}",f"if asgn {'!=' if sub else '=='} bsgn",
             "require qsgn == asgn else 110","end"]+store("q",4)
    return make_signed(name,words("a",4)+words("b",4),words("limb",4),body,
                       "Checked signed subtraction." if sub else "Checked signed addition.")


def compare():
    body = ["var relation = 1"]+cmp("a","b",4,"relation")
    body += ["let asgn = a3 / 9223372036854775808","let bsgn = b3 / 9223372036854775808",
             "if asgn != bsgn","if asgn == 1","relation = 0","else","relation = 2","end","end",
             "result.relation = relation"]
    return make_signed("i256_cmp",words("a",4)+words("b",4),["relation"],body,
                       "Signed comparison, 0=less, 1=equal, 2=greater.")


def absolute(negate=False):
    if negate:
        body=mutable_digits("a","q")
        body += ["if a3 == 9223372036854775808","require (a0 | a1 | a2) != 0 else 110","end",
                 "var nc = 0","var nt = 0"]+neg_mod("q")
    else:
        body=magnitude("a","q")
    name="i256_neg" if negate else "i256_abs_u256"
    return make_signed(name,words("a",4),words("limb",4),body+store("q",4),
                       "Checked signed negation." if negate else "Exact unsigned magnitude, including MIN.")


def finish_floor():
    # Magnitude q and unsigned rem from exact product/division.
    # A negative fraction rounds away from zero iff rem != 0.
    body = ["if negative == 1", "if (rem0 | rem1 | rem2 | rem3) != 0","carry = 1"]
    for i in range(8):
        body += [f"t = qo{i} + carry",f"qo{i} = t % {B}",f"carry = t / {B}"]
    body += ["require carry == 0 else 110","end",f"require qo7 <= {S} else 110",
             f"if qo7 == {S}",f"require {word_or('qo',range(7))} == 0 else 110","end"]
    body += neg_mod("qo")+["else",f"require qo7 < {S} else 110","end"]
    return body + store("qo",4,"q")


def divide(multiply=False):
    name = "wide_signed_mul_div_floor" if multiply else "floor_div_signed_conservative"
    if multiply:
        body = mutable_digits("a","ad")+magnitude("b","bd")
        body += [f"var nd{i} = 0" for i in range(16)]
        body += ["var mulcarry = 0","var multmp = 0"]
        for i in range(8):
            body += ["mulcarry = 0"]
            for j in range(8):
                body += [f"multmp = ad{i} * bd{j} + nd{i+j} + mulcarry",
                         f"nd{i+j} = multmp % {B}",f"mulcarry = multmp / {B}"]
            body += [f"nd{i+8} = mulcarry"]
        inputs=words("a",4)+words("b",4)+words("d",4)
    else:
        body = magnitude("a","nd")+[f"var nd{i} = 0" for i in range(8,16)]
        inputs=words("a",4)+words("d",4)
    # Only the public signed-width error changes; internal consistency
    # checks are retained. Zero divisor is still checked before division.
    body += [s.replace("else 108","else 110") for s in full_div_body()]
    body += finish_floor()
    return make_signed(name,inputs,words("q",4),body,
                       "Exact floor of U256 * I256 / U256 with checked I256 result."
                       if multiply else "Exact floor of I256 / nonzero U256, including MIN.")


def generated():
    return dict([add_sub(False),add_sub(True),compare(),absolute(),absolute(True),divide(),divide(True)])


if __name__ == "__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    for name,content in generated().items():
        dest=ROOT/(name+".root")
        if args.check:
            assert dest.read_text()==content, f"generated source mismatch: {dest}"
        else: dest.write_text(content)
