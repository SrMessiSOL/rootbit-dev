"""Generate pure, offline Percolator credit and quote-stock math projections.

All amounts are supplied mathematical terms, not authenticated engine
records. No liens, custody, health approval, or token movement.
"""
from gen_limbs import ROOT, B, make, words, cmp, split, store
from gen_compact128 import division_body
from gen_state import product

RATE_SCALE=10**12
SUPPORT_SCALE=10**6
STOCK_CLASSES=("capital","insurance","backing_principal","provider_earnings",
               "cancel_escrow","obligation_escrow","close_staged","resolved_escrow",
               "explicit_loss_reserve","rounding_residue","fee_payable","surplus")


def kernel(name,inputs,outputs,body,note):
    return name,make(name,inputs,outputs,body,note).replace("tools/gen_limbs.py.","tools/gen_credit.py.")


def subtract(lhs,rhs,out,*,saturate=False,code=140,declare=True):
    # Four radix-2^32 digits, final borrow detects underflow.
    body=["borrowc = 0"]
    for i in range(4):
        if declare:body += [f"var {out}{i} = 0"]
        body += [f"tmpc = {rhs}{i} + borrowc",f"if {lhs}{i} >= tmpc",
                 f"{out}{i} = {lhs}{i} - tmpc","borrowc = 0","else",
                 f"{out}{i} = {B} + {lhs}{i} - tmpc","borrowc = 1","end"]
    if saturate:
        body += ["if borrowc == 1"]+[f"{out}{i} = 0" for i in range(4)]+["end"]
    else:body += [f"require borrowc == 0 else {code}"]
    return body


def add(lhs,rhs,out):
    body=["borrowc = 0"]
    for i in range(4):
        body += [f"tmpc = {lhs}{i} + {rhs}{i} + borrowc",
                 f"let {out}{i} = tmpc % {B}",f"borrowc = tmpc / {B}"]
    return body+["require borrowc == 0 else 141"]


def credit_rate():
    # §2 formula, fresh and valid aggregates are fixtures, not certificates.
    fields=("claim","exact","fresh","pledged","insurance","valid","impaired")
    inputs=sum((words(p,2) for p in fields),[])+["zero_claim_proven"]
    outputs=words("available",2)+words("unliened",2)+["rate"]
    body=["require zero_claim_proven <= 1 else 103","var relationc = 1"]
    body+=cmp("exact","claim",2,"relationc")+["require relationc != 2 else 142"]
    body+=sum((split(p,2) for p in fields),[])+["var tmpc = 0","var borrowc = 0"]
    body+=subtract("freshd","pledgedd","backing")
    body+=subtract("insuranced","validd","insleft")
    body+=subtract("insleft","impairedd","insfree")
    body+=add("backing","insfree","free")
    body+=subtract("claimd","pledgedd","unliened0_",saturate=True)
    body+=subtract("unliened0_","validd","ub",saturate=True)
    body+=["var rate = 0","if (claim0 | claim1) == 0",
           "if zero_claim_proven == 1",f"rate = {RATE_SCALE}","end","else",
           "if (free0 | free1 | free2 | free3) != 0","relationc = 1"]
    body+=cmp("free","ub",4,"relationc")
    body+=["if relationc != 0",f"rate = {RATE_SCALE}","else",
           f"let scale0 = {RATE_SCALE%B}",f"let scale1 = {RATE_SCALE//B}"]
    body+=product("free","scale","n",4,2,"tmpc","borrowc")+["var n6 = 0","var n7 = 0",
           f"let d0 = ub0 + ub1 * {B}",f"let d1 = ub2 + ub3 * {B}"]
    body+=division_body()+["require (qo2 | qo3) == 0 else 141",f"rate = qo0 + qo1 * {B}",
                          f"require rate <= {RATE_SCALE} else 143","end","end","end"]
    body+=store("free",2,"available")+store("ub",2,"unliened")+["result.rate = rate"]
    return kernel("source_credit_rate_math",inputs,outputs,body,
                  "Pure source-domain credit-rate math; no provenance or authorization.")


def scale_down(raw, factor, denom, dest):
    # U128 * u64 widened to 192 bits (zero-padded to U256); constant-denominator
    # long division in radix 2^32 using native U128 transient division per digit.
    body=[f"let {dest}f0 = {factor} % {B}",f"let {dest}f1 = {factor} / {B}",
          f"var {dest}tmp = 0",f"var {dest}carry = 0"]
    body+=product(raw,dest+"f",dest+"n",4,2,dest+"tmp",dest+"carry")
    body += [f"var {dest}rem = 0"]
    for i in reversed(range(6)):
        body += [f"let {dest}num{i}:u128 = {dest}rem * {B} + {dest}n{i}",
                 f"let {dest}{i} = narrow({dest}num{i} / {denom})",
                 f"{dest}rem = narrow({dest}num{i} % {denom})"]
    return body+[f"require ({dest}4 | {dest}5) == 0 else 141"]


def soft_credit():
    # §6 two-stage conservative flooring, independent supplied factors.
    factors=("maturity","oracle","dual_price","thin_market","lock_factor",
             "pending_loss","recovery","leg_cap")
    body=[f"require rate <= {RATE_SCALE} else 143",f"var factor = {SUPPORT_SCALE}"]
    for f in factors:
        body += [f"require {f} <= {SUPPORT_SCALE} else 144",f"if {f} < factor",f"factor = {f}","end"]
    body+=split("positive",2)+scale_down("positived","factor",SUPPORT_SCALE,"localv")
    body+=scale_down("localv","rate",RATE_SCALE,"creditv")
    body+=["result.factor = factor"]+store("localv",2,"local_value")+store("creditv",2,"soft_value")
    return kernel("soft_credit_math",words("positive",2)+list(factors)+["rate"],
                  ["factor"]+words("local_value",2)+words("soft_value",2),body,
                  "Two conservative floors using supplied mathematical factors; no claim creation or approval.")


def stock_reconcile():
    # §5.1.1 static quote-stock equality, with transit classes assumed zero.
    # Repeated checked subtraction computes exactly V - sum(configured classes)
    # without overflowing even if supplied class total exceeds U128.
    inputs=words("vault",2)+sum((words(p,2) for p in STOCK_CLASSES),[])
    body=split("vault",2)+[f"var residue{i} = vaultd{i}" for i in range(4)]
    body+=["var tmpc = 0","var borrowc = 0"]
    # Reusable mutable digit buffer limits live variables.
    body+=[f"var classv{i} = 0" for i in range(4)]
    for p in STOCK_CLASSES:
        for i in range(2):
            body += [f"classv{2*i} = {p}{i} % {B}",f"classv{2*i+1} = {p}{i} / {B}"]
        body += subtract("residue","classv","residue",declare=False,code=145)
    body+=store("residue",2,"junior")
    return kernel("quote_stock_reconcile_math",inputs,words("junior",2),body,
                  "Static quote-stock residual; no encumbrance counters or token operations.")


def generated():return dict([credit_rate(),soft_credit(),stock_reconcile()])


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");args=p.parse_args()
    for name,source in generated().items():
        path=ROOT/(name+".root")
        if args.check:assert path.read_text()==source,name
        else:path.write_text(source)
