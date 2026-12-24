"""Machine-check independent credit and stock arithmetic lemmas, not protocol proof."""
import hashlib
import json
import sys
from check_arithmetic import Z3,lemma,bound

U=2**128-1
R=10**12
S=10**6


def lemmas():
    yield lemma("sequential_saturating_claim_subtraction",["claim","p","v"],
                [bound(x,0,U) for x in ("claim","p","v")],
                "(= sequential simultaneous)",definitions=[
                    "(define-fun first () Int (ite (>= claim p) (- claim p) 0))",
                    "(define-fun sequential () Int (ite (>= first v) (- first v) 0))",
                    "(define-fun simultaneous () Int (ite (>= claim (+ p v)) (- claim p v) 0))"])
    yield lemma("available_backing_nonnegative",["fresh","pledged","insurance","valid","impaired"],
                [bound(x,0,U) for x in ("fresh","pledged","insurance","valid","impaired")]+
                ["(<= pledged fresh)","(<= (+ valid impaired) insurance)"],
                "(and (>= available 0) (= (+ available pledged valid impaired) (+ fresh insurance)))",
                definitions=["(define-fun available () Int (+ (- fresh pledged) (- insurance valid impaired)))"])
    yield lemma("credit_scaled_product_fits_wide",["free"],
                [bound("free",0,U)],bound(f"(* free {R})",0,2**168-1))
    yield lemma("credit_rate_floor_conservative",["free","claim","q","rem"],
                ["(> claim 0)","(<= 0 free)","(< free claim)","(>= q 0)","(<= 0 rem)","(< rem claim)",
                 f"(= (* free {R}) (+ (* q claim) rem))"],
                f"(and (< q {R}) (<= (* q claim) (* free {R})))","QF_NIA")
    yield lemma("soft_credit_floor_is_bounded",["positive","factor","local","rem"],
                [bound("positive",0,U),bound("factor",0,S),"(>= local 0)",bound("rem",0,S-1),
                 f"(= (* positive factor) (+ (* local {S}) rem))"],
                "(<= local positive)","QF_NIA")
    yield lemma("soft_credit_second_floor_is_bounded",["local","rate","credit","rem"],
                [bound("local",0,U),bound("rate",0,R),"(>= credit 0)",bound("rem",0,R-1),
                 f"(= (* local rate) (+ (* credit {R}) rem))"],
                "(<= credit local)","QF_NIA")
    classes=[f"x{i}" for i in range(12)]
    terms=" ".join(classes)
    yield lemma("stock_subtractions_equal_residual",["vault"]+classes,
                [bound(x,0,U) for x in ["vault"]+classes]+[f"(<= (+ {terms}) vault)"],
                f"(and (>= final 0) (= (+ final {terms}) vault))",
                definitions=[f"(define-fun final () Int (- vault {terms}))"])
    yield lemma("stock_reclassification_preserves_total",["a","b","amount"],
                [bound("a",0,U),bound("b",0,U),bound("amount",0,U),
                 "(<= amount a)",f"(<= (+ b amount) {U})"],
                "(and (= (+ (- a amount) (+ b amount)) (+ a b)) (>= (- a amount) 0))")


def main():
    z=Z3();report={"z3_version":z.version(),"scope":"arithmetic lemmas only, not compiler, credit provenance or protocol equivalence","lemmas":{}}
    for name,a,q in lemmas():
        sat=z.run(a);neg=z.run(q)
        report["lemmas"][name]={"assumptions":sat,"negated_conclusion":neg,
            "smt_sha256":hashlib.sha256(q.encode()).hexdigest(),"proved":sat=="sat" and neg=="unsat"}
        print(name,sat,neg,file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))
    if not all(x["proved"] for x in report["lemmas"].values()):sys.exit(1)

if __name__=="__main__":main()
