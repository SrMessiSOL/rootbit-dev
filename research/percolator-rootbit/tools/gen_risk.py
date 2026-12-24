"""Pure valuation kernels from Percolator v16.9.1 spec sections 1 and 8.

Synthetic domains; no stateful engine, live positions, custody or authorization.
Only integer mathematical quantities are returned.
"""
from gen_limbs import B, ROOT, make, words, store
from gen_signed import neg_mod

POS_SCALE=1_000_000
MAX_PRICE=1_000_000_000_000
MAX_Q=100_000_000_000_000
ADL_ONE=1_000_000_000_000_000
MIN_A=100_000_000_000_000
MAX_BPS=10_000
FUNDING_DEN=1_000_000_000
W=1<<64


def risk_make(name,inputs,outputs,body,note):
    return name,make(name,inputs,outputs,body,note).replace("tools/gen_limbs.py.","tools/gen_risk.py.")


def store128(var,prefix):
    return [f"result.{prefix}0 = narrow({var} % {W})",
            f"result.{prefix}1 = narrow({var} / {W})"]


def notional(ceil):
    name="risk_notional" if ceil else "trade_notional"
    body=[f"require quantity <= {MAX_Q} else 120",
          "require price > 0 else 121",f"require price <= {MAX_PRICE} else 121",
          "let raw:u128 = quantity * price",
          f"let value:u128 = (raw + {POS_SCALE-1 if ceil else 0}) / {POS_SCALE}"]
    return risk_make(name,["quantity","price"],words("notional",2),
                     body+store128("value","notional"),
                     "Absolute supplied quantity times price, conservative ceil." if ceil
                     else "Absolute supplied fill quantity times price, exact floor.")


def effective_quantity():
    # Applies only to non-reset, already-validated absolute basis and indices.
    # The caps are an explicit synthetic domain for this pure kernel.
    name="effective_quantity"
    body=[f"require basis <= {MAX_Q} else 120",f"require current_a >= {MIN_A} else 122",
          f"require current_a <= {ADL_ONE} else 122",f"require leg_a >= {MIN_A} else 122",
          f"require leg_a <= {ADL_ONE} else 122","let raw:u128 = basis * current_a",
          "let value:u128 = (raw + (leg_a - 1)) / leg_a"]
    return risk_make(name,["basis","current_a","leg_a"],words("quantity",2),
                     body+store128("value","quantity"),"Ceil absolute effective quantity for given non-reset indices.")


def margin():
    name="notional_margin"
    # Ceil risk notional first, then conservative ceil of that exact notional.
    body=[f"require quantity <= {MAX_Q} else 120",
          "require price > 0 else 121",f"require price <= {MAX_PRICE} else 121",
          f"require initial_bps <= {MAX_BPS} else 123","require maint_bps <= initial_bps else 123",
          "let raw:u128 = quantity * price",
          f"let notional:u128 = (raw + {POS_SCALE-1}) / {POS_SCALE}",
          f"let mm:u128 = (notional * maint_bps + {MAX_BPS-1}) / {MAX_BPS}",
          f"let im:u128 = (notional * initial_bps + {MAX_BPS-1}) / {MAX_BPS}"]
    return risk_make(name,["quantity","price","maint_bps","initial_bps"],
                     words("notional",2)+words("maint",2)+words("initial",2),
                     body+store128("notional","notional")+store128("mm","maint")+store128("im","initial"),
                     "Pure conservative notional and requirements; no approval decisions.")


def funding():
    name="funding_index_delta"
    # rate and explicit sign for one side, with dt in slots. U128 products
    # for rate*dt and price*A; exact product in U256, division by fixed rate scale.
    body=["require rate_abs <= 10000 else 124","require negative <= 1 else 103",
          "require price > 0 else 121",f"require price <= {MAX_PRICE} else 121",
          f"require side_a >= {MIN_A} else 122",f"require side_a <= {ADL_ONE} else 122",
          "let x:u128 = rate_abs * dt","let y:u128 = price * side_a"]
    for source,prefix in (("x","xd"),("y","yd")):
        body += [f"let {prefix}{i} = narrow(({source} / {B**i}) % {B})" for i in range(4)]
    body += [f"var p{i} = 0" for i in range(8)]+["var carry = 0","var t = 0"]
    for i in range(4):
        body += ["carry = 0"]
        for j in range(4):
            body += [f"t = xd{i} * yd{j} + p{i+j} + carry",
                     f"p{i+j} = t % {B}",f"carry = t / {B}"]
        body += [f"p{i+4} = carry"]
    body += ["var rem = 0"]
    for i in reversed(range(8)):
        body += [f"t = rem * {B} + p{i}",f"var q{i} = t / {FUNDING_DEN}",f"rem = t % {FUNDING_DEN}"]
    # Negative floor is ceil of magnitude, then two's-complement. Bounds
    # make the magnitude <2^255 even for dt = 2^64-1.
    body += ["if negative == 1","if rem != 0","carry = 1"]
    for i in range(8):
        body += [f"t = q{i} + carry",f"q{i} = t % {B}",f"carry = t / {B}"]
    body += ["require carry == 0 else 110","end","var nc = 0","var nt = 0"]+neg_mod("q")+["end"]
    return risk_make(name,["rate_abs","negative","dt","price","side_a"],words("delta",4),
                     body+store("q",4,"delta"),"Signed floor of rate * dt * price * side A / FUNDING_DEN.")


def portfolio():
    # Fixed four-leg arithmetic-only projection, no positive claims or
    # authorization. Inputs are supplied nonnegative amounts, not accounts.
    # Fees, penalties, and negative-leg PnL are explicit scalar deductions.
    name="portfolio_valuation4"
    inputs=["capital","fee_debt","equity_penalty","lag_penalty"]
    outputs=[]
    body=[]
    ns=[]; mms=[]; ims=[]; losses=[]
    for i in range(4):
        p=f"leg{i}_"
        inputs += [p+k for k in ("quantity","price","maint_bps","initial_bps","loss")]
        body += [f"require {p}quantity <= {MAX_Q} else 120",
                 f"require {p}price > 0 else 121",f"require {p}price <= {MAX_PRICE} else 121",
                 f"require {p}initial_bps <= {MAX_BPS} else 123",
                 f"require {p}maint_bps <= {p}initial_bps else 123",
                 f"let raw{i}:u128 = {p}quantity * {p}price",
                 f"let n{i}:u128 = (raw{i} + {POS_SCALE-1}) / {POS_SCALE}",
                 f"let m{i}:u128 = (n{i} * {p}maint_bps + {MAX_BPS-1}) / {MAX_BPS}",
                 f"let im{i}:u128 = (n{i} * {p}initial_bps + {MAX_BPS-1}) / {MAX_BPS}"]
        ns.append(f"n{i}");mms.append(f"m{i}");ims.append(f"im{i}");losses.append(p+"loss")
    for var,terms in (("gross_notional",ns),("gross_maint",mms+["lag_penalty"]),
                      ("gross_initial",ims+["lag_penalty"]),("deductions",losses+["fee_debt","equity_penalty"])):
        body += [f"let {var}:u128 = "+" + ".join(terms)]
        outputs += words(var,2)
        body += store128(var,var)
    # Output two separate sides of equity = capital - deductions.
    # No boolean trade/withdraw/liquidation decision.
    body += ["result.capital_copy = capital"]
    outputs += ["capital_copy"]
    return risk_make(name,inputs,outputs,body,"Four-leg pure gross valuation and separate equity operands; no decision or state update.")


def generated():
    return dict([notional(False),notional(True),effective_quantity(),margin(),funding(),portfolio()])


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    for name,content in generated().items():
        dest=ROOT/(name+".root")
        if args.check:
            assert dest.read_text()==content,f"generated source mismatch: {dest}"
        else:dest.write_text(content)
