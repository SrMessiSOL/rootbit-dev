"""Z3 checks of mathematical state-carry lemmas (not compiler/runtime proofs)."""
import hashlib
import json
import sys
from check_arithmetic import Z3,lemma,bound

M=2**128
H=M//2
W=2**64
X=2**192
D=10**21


def lemmas():
    # A U128 raw word sign-extended into 192-bit storage has the same
    # decoded value, and final width checks accept exactly a signed I128.
    yield lemma("sign_extension_128_to_192",["raw"],[bound("raw",0,M-1)],
        "(= decode128 decode192)",definitions=[
            f"(define-fun decode128 () Int (ite (>= raw {H}) (- raw {M}) raw))",
            f"(define-fun extended () Int (ite (>= raw {H}) (+ raw {X-M}) raw))",
            f"(define-fun decode192 () Int (ite (>= extended {X//2}) (- extended {X}) extended))"])
    yield lemma("sign_extension_final_width",["lo","hi"],[bound("lo",0,M-1),bound("hi",0,W-1)],
        f"(= (= hi (ite (>= lo {H}) {W-1} 0)) {bound('decoded',-H,H-1)})",
        definitions=[f"(define-fun raw () Int (+ lo (* hi {M})))",
                     f"(define-fun decoded () Int (ite (>= raw {X//2}) (- raw {X}) raw))"])
    yield lemma("funding_base_fits_u128",["dt","rateprice"],
        [bound("dt",0,W-1),bound("rateprice",0,10**16)],bound("(* dt rateprice)",0,M-1),"QF_NIA")
    yield lemma("funding_update_fits_signed192",["f","q"],
        [bound("f",-H+1,H-1),bound("q",-(10**4*(W-1)*10**12*10**15//10**9+1),
          10**4*(W-1)*10**12*10**15//10**9+1)],
        bound("(+ f q)",-X//2,X//2-1))
    yield lemma("loss_numerator_fits_u256",["w","delta","r"],
        [bound("w",0,M-1),bound("delta",0,M-1),bound("r",0,D-1)],
        bound("(+ (* w delta) r)",0,M*M-1),"QF_NIA")
    yield lemma("loss_remainder_partition_identity",["w","d1","d2","r0","r1","r2","q1","q2"],
        ["(>= w 0)","(>= d1 0)","(>= d2 0)"]+[bound(r,0,D-1) for r in ("r0","r1","r2")]+[
         "(>= q1 0)","(>= q2 0)",f"(= (+ (* w d1) r0) (+ (* q1 {D}) r1))",
         f"(= (+ (* w d2) r1) (+ (* q2 {D}) r2))"],
        f"(= (+ (* w (+ d1 d2)) r0) (+ (* (+ q1 q2) {D}) r2))","QF_NIA")
    # Mathematical F carry: prior payment rounding residue r and snapshot
    # ceil rounding residue e. Their difference is a multiple of basis;
    # with e < basis, a negative difference is impossible.
    yield lemma("funding_residual_nonnegative",["r","e","basis","k","den"],
        ["(> basis 0)","(> den 0)","(<= 0 r)","(< r den)","(<= 0 e)","(< e basis)",
         "(= (- r e) (* k basis))"],
        "(and (<= 0 (* k basis)) (< (* k basis) den))","QF_NIA")
    # If denominator divisible by basis, snapshot advance is exact and
    # per-segment quotient/remainder composition telescopes.
    yield lemma("funding_exact_divisible_partition",["q1","q2","r1","r2","unit","d1","d2"],
        ["(> unit 0)","(<= 0 r1)","(< r1 unit)","(<= 0 r2)","(< r2 unit)",
         "(= d1 (+ (* q1 unit) r1))","(= (+ r1 d2) (+ (* q2 unit) r2))"],
        "(= (+ d1 d2) (+ (* (+ q1 q2) unit) r2))","QF_NIA")
    yield lemma("effective_quantity_narrow_bound",["n","a","q"],
        [bound("n",0,10**29),bound("a",10**14,10**15),"(>= (* q a) n)","(< (* (- q 1) a) n)"],
        bound("q",0,10**15),"QF_NIA")


def main():
    z=Z3();report={"z3_version":z.version(),"scope":"mathematical state-carry lemmas; not IR/ELF/state-machine proof","lemmas":{}}
    for name,assumptions,query in lemmas():
        sat=z.run(assumptions);proof=z.run(query)
        report["lemmas"][name]={"assumptions":sat,"negated_conclusion":proof,
           "smt_sha256":hashlib.sha256(query.encode()).hexdigest(),"proved":sat=="sat" and proof=="unsat"}
        print(f"{name}: assumptions={sat}; negated conclusion={proof}",file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))
    if not all(x["proved"] for x in report["lemmas"].values()):sys.exit(1)


if __name__=="__main__":main()
