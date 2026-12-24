"""Z3 linear lemmas for the synthetic reservation-state arithmetic."""
import hashlib
import json
import sys
from check_arithmetic import Z3,lemma,bound

W=(1<<64)-1


def lemmas():
    base=[bound(x,0,W) for x in ("r","v","m","budget","other","stock","a")]+[
        "(<= (+ v m) r)","(<= r budget)","(<= (+ r other) stock)","(> a 0)"]
    for name,assumptions,nr,nv,nm in (
        ("allocate",["(<= (+ r a) budget)","(<= (+ r other a) stock)"],"(+ r a)","v","m"),
        ("release_free",["(<= a (- r v m))"],"(- r a)","v","m"),
        ("encumber",["(<= a (- r v m))"],"r","(+ v a)","m"),
        ("unencumber",["(<= a v)"],"r","(- v a)","m"),
        ("impair",["(<= a v)"],"r","(- v a)","(+ m a)"),
        ("reconcile_impaired_release",["(<= a m)"],"(- r a)","v","(- m a)"),
    ):
        yield lemma("reservation_"+name+"_preserves_bounds",["r","v","m","budget","other","stock","a"],
                    base+assumptions,
                    "(and (>= nr 0) (>= nv 0) (>= nm 0) (<= (+ nv nm) nr) (<= nr budget) (<= (+ nr other) stock))",
                    definitions=[f"(define-fun nr () Int {nr})",f"(define-fun nv () Int {nv})",f"(define-fun nm () Int {nm})"])
    yield lemma("impairment_preserves_encumbrance_total",["v","m","a"],
                [bound(x,0,W) for x in ("v","m","a")]+["(<= a v)","(<= (+ v m) "+str(W)+")"],
                "(= (+ (- v a) (+ m a)) (+ v m))")
    yield lemma("four_signed_i128_aggregate_fits_i192",["a","b","c","d"],
                [bound(x,-(1<<127)+1,(1<<127)-1) for x in ("a","b","c","d")],
                bound("(+ a b c d)",-(1<<191),(1<<191)-1))
    yield lemma("four_unsigned_u128_aggregate_fits_u192",["a","b","c","d"],
                [bound(x,0,(1<<128)-1) for x in ("a","b","c","d")],bound("(+ a b c d)",0,(1<<192)-1))


def main():
    z=Z3();report={"z3_version":z.version(),"scope":"synthetic mathematical invariants; not production protocol proofs","lemmas":{}}
    for name,a,q in lemmas():
        sat=z.run(a);neg=z.run(q)
        report["lemmas"][name]={"assumptions":sat,"negated_conclusion":neg,
          "smt_sha256":hashlib.sha256(q.encode()).hexdigest(),"proved":sat=="sat" and neg=="unsat"}
        print(name,sat,neg,file=sys.stderr,flush=True)
    print(json.dumps(report,indent=2))
    if not all(x["proved"] for x in report["lemmas"].values()):sys.exit(1)

if __name__=="__main__":main()
