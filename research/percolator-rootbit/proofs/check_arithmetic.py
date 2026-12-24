"""Machine-check selected mathematical lemmas with system libz3.

The SMT statements are manually mapped to source arithmetic, not generated
from Rootbit IR or sBPF. These are lemma proofs, not compiler or protocol proofs.
For each lemma we check satisfiability of its assumptions and unsatisfiability
of their conjunction with the negated conclusion. No solver timeout is a pass.
"""
import ctypes
import ctypes.util
import hashlib
import json
import sys

B=2**32
M=2**256
H=M//2


def bound(x,lo,hi):
    return f"(and (<= {lo} {x}) (<= {x} {hi}))"


def lemma(name, variables, assumptions, conclusion, logic="QF_LIA", definitions=()):
    decls="\n".join(f"(declare-const {x} Int)" for x in variables)
    defs="\n".join(definitions)
    prefix=f"(set-logic {logic})\n(set-option :timeout 10000)\n{decls}\n{defs}\n"
    prefix+="\n".join(f"(assert {a})" for a in assumptions)+"\n"
    return name,prefix+"(check-sat)\n",prefix+f"(assert (not {conclusion}))\n(check-sat)\n"


def signed(op):
    sub=op=="-"
    name="checked_signed_subtraction" if sub else "checked_signed_addition"
    overflow="(and (distinct sa sb) (distinct sr sa))" if sub else "(and (= sa sb) (distinct sr sa))"
    return lemma(name,["a","b"],[bound("a",0,M-1),bound("b",0,M-1)],
        f"(and (= {overflow} (not {bound('exact',-H,H-1)})) (=> (not {overflow}) (= decoded exact)))",
        definitions=[
           f"(define-fun raw () Int (mod ({op} a b) {M}))",
           f"(define-fun sa () Bool (>= a {H}))",
           f"(define-fun sb () Bool (>= b {H}))",
           f"(define-fun sr () Bool (>= raw {H}))",
           f"(define-fun exact () Int ({op} (ite sa (- a {M}) a) (ite sb (- b {M}) b)))",
           f"(define-fun decoded () Int (ite sr (- raw {M}) raw))"])


def lemmas():
    yield signed("+")
    yield signed("-")
    yield lemma("signed_comparison",["a","b"],[bound("a",0,M-1),bound("b",0,M-1)],
          "(= (ite (distinct sa sb) sa (< a b)) (< da db))",
          definitions=[f"(define-fun sa () Bool (>= a {H}))",f"(define-fun sb () Bool (>= b {H}))",
                       f"(define-fun da () Int (ite sa (- a {M}) a))",
                       f"(define-fun db () Int (ite sb (- b {M}) b))"])
    yield lemma("signed_abs_including_min",["a"],[bound("a",0,M-1)],
          f"(and {bound('mag',0,H)} (= mag (ite (< decoded 0) (- decoded) decoded)))",
          definitions=[f"(define-fun decoded () Int (ite (>= a {H}) (- a {M}) a))",
                       f"(define-fun mag () Int (ite (>= a {H}) (- {M} a) a))"])
    yield lemma("checked_negation_except_min",["a"],[bound("a",0,M-1)],
          f"(and (= (= a {H}) (not {bound('(- decoded)',-H,H-1)})) (=> (distinct a {H}) (= result (- decoded))))",
          definitions=[f"(define-fun decoded () Int (ite (>= a {H}) (- a {M}) a))",
                       f"(define-fun raw () Int (ite (= a 0) 0 (- {M} a)))",
                       f"(define-fun result () Int (ite (>= raw {H}) (- raw {M}) raw))"])
    yield lemma("radix32_add_carry",["a","b","c"],[bound("a",0,B-1),bound("b",0,B-1),bound("c",0,1)],
          f"(and {bound('digit',0,B-1)} {bound('carry',0,1)} (= (+ digit (* carry {B})) t))",
          definitions=[f"(define-fun t () Int (+ a b c))",f"(define-fun digit () Int (mod t {B}))",
                       f"(define-fun carry () Int (div t {B}))"])
    yield lemma("radix32_subtract_borrow",["a","b","c"],[bound("a",0,B-1),bound("b",0,B-1),bound("c",0,1)],
          f"(and {bound('digit',0,B-1)} {bound('borrow',0,1)} (= (- digit (* borrow {B})) (- a b c)))",
          definitions=["(define-fun borrow () Int (ite (>= a (+ b c)) 0 1))",
                       f"(define-fun digit () Int (+ (- a b c) (* borrow {B})))"])
    yield lemma("radix32_negation_digit",["a","c"],[bound("a",0,B-1),bound("c",0,1)],
          f"(and {bound('digit',0,B-1)} {bound('carry',0,1)} (= (+ digit (* carry {B})) (- (+ {B-1} c) a)))",
          definitions=[f"(define-fun t () Int (+ (- {B-1} a) c))",
                       f"(define-fun digit () Int (mod t {B}))",f"(define-fun carry () Int (div t {B}))"])
    yield lemma("radix32_product_fits_u64",["a","b","r","c"],
          [bound(x,0,B-1) for x in ("a","b","r","c")],bound("(+ (* a b) r c)",0,B*B-1),"QF_NIA")
    yield lemma("radix32_product_split",["t"],[bound("t",0,B*B-1)],
          f"(and {bound('digit',0,B-1)} {bound('carry',0,B-1)} (= (+ digit (* carry {B})) t))",
          definitions=[f"(define-fun digit () Int (mod t {B}))",f"(define-fun carry () Int (div t {B}))"])
    # Quotient q from positive-magnitude division N=q*d+r. The remainder
    # of -N after conservative floor correction is 0 or d-r. Its range
    # proves q_signed is the mathematical floor, for all q.
    yield lemma("negative_floor_remainder",["r","d"],["(> d 0)","(>= r 0)","(< r d)"],
          "(and (<= 0 rem) (< rem d))",
          definitions=["(define-fun rem () Int (ite (= r 0) 0 (- d r)))"])
    yield lemma("negative_floor_width",["q","r","d"],["(>= q 0)","(> d 0)","(>= r 0)","(< r d)"],
          f"(= {bound('(- rounded)',-H,H-1)} (<= rounded {H}))",
          definitions=["(define-fun rounded () Int (+ q (ite (= r 0) 0 1)))"])
    yield lemma("positive_floor_width",["q"],["(>= q 0)"],
          f"(= {bound('q',-H,H-1)} (< q {H}))")
    # Bounded valuation and funding intermediates, using independent
    # maximum-product bounds as explicit assumptions instead of a compiler model.
    yield lemma("risk_notional_rounding",["n"],
          [bound("n",0,10**26)],f"(and {bound('q',0,10**20)} (>= (* q 1000000) n) (< (* (- q 1) 1000000) n))",
          definitions=["(define-fun q () Int (div (+ n 999999) 1000000))"])
    yield lemma("funding_digit_division_fits",["r","a"],
          [bound("r",0,10**9-1),bound("a",0,B-1)],
          f"(and {bound('t',0,2**64-1)} {bound('(div t 1000000000)',0,B-1)} {bound('(mod t 1000000000)',0,10**9-1)})",
          definitions=[f"(define-fun t () Int (+ (* r {B}) a))"])
    yield lemma("funding_index_width",["product"],
          [bound("product",0,10000*(2**64-1)*10**12*10**15)],
          f"(and {bound('q',0,H-1)} {bound('(- q)',-H,H-1)})",
          definitions=["(define-fun q () Int (div (+ product 999999999) 1000000000))"])


class Z3:
    def __init__(self):
        path=ctypes.util.find_library("z3")
        if not path:
            raise RuntimeError("system libz3 not found")
        self.z=ctypes.CDLL(path)
        self.z.Z3_get_full_version.restype=ctypes.c_char_p
        self.z.Z3_mk_config.restype=ctypes.c_void_p
        self.z.Z3_mk_context.argtypes=[ctypes.c_void_p]
        self.z.Z3_mk_context.restype=ctypes.c_void_p
        self.z.Z3_eval_smtlib2_string.argtypes=[ctypes.c_void_p,ctypes.c_char_p]
        self.z.Z3_eval_smtlib2_string.restype=ctypes.c_char_p
        self.z.Z3_del_context.argtypes=[ctypes.c_void_p]
        self.z.Z3_del_config.argtypes=[ctypes.c_void_p]

    def run(self,s):
        cfg=self.z.Z3_mk_config()
        ctx=self.z.Z3_mk_context(cfg)
        try:
            return self.z.Z3_eval_smtlib2_string(ctx,s.encode()).decode().strip()
        finally:
            self.z.Z3_del_context(ctx)
            self.z.Z3_del_config(cfg)

    def version(self):
        return self.z.Z3_get_full_version().decode()


def main():
    z=Z3()
    report={"z3_version":z.version(),"scope":"SMT mathematical lemmas, not Rootbit IR/ELF or protocol proof","lemmas":{}}
    for name,assumptions,query in lemmas():
        sat=z.run(assumptions)
        proof=z.run(query)
        report["lemmas"][name]={"assumptions":sat,"negated_conclusion":proof,
           "smt_sha256":hashlib.sha256(query.encode()).hexdigest(),"proved":sat=="sat" and proof=="unsat"}
        print(f"{name}: assumptions={sat}; negated conclusion={proof}",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))
    if not all(x["proved"] for x in report["lemmas"].values()):sys.exit(1)


if __name__=="__main__":
    main()
