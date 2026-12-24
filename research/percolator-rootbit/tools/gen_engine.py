"""Atomic mathematical state integration using the existing generated contracts.

No trade, collateral, payout, liquidation, actual Oracle or token API.
The records are synthetic and carry explicit instance/asset/side/sequence labels.
"""
import re
from gen_limbs import ROOT,B
from gen_risk import MAX_PRICE,MAX_Q,MIN_A,ADL_ONE,POS_SCALE,MAX_BPS,W
from gen_state import funding_leg,k_leg,loss_carry,make_state
from engine_layouts import INDEX_SNAPSHOT,LEG_STATE,PORTFOLIO_STATE

KEYWORDS={"let","var","require","else","if","end","narrow","u128"}


def body_of(generator):
    lines=generator()[1].splitlines()
    return [v for v in lines if v and not v.startswith(("#","program ","input ","account ")) and v!="accept"]


def transplant(generator,letter):
    """Rename record fields and namespace all generated local identifiers."""
    def token(m):
        t=m.group()
        if t.startswith("book."):
            field=t[5:]
            if field.startswith("cumulative"):field=letter+"_cumulative"+field[len("cumulative"):]
            return "book."+field
        if t in ("target0","target1"):return "market."+letter+"_"+t
        if t in KEYWORDS:return t
        return letter+"_"+t
    return [re.sub(r"book\.[a-zA-Z_][a-zA-Z_0-9]*|\b[a-zA-Z_][a-zA-Z_0-9]*\b",token,line)
            for line in body_of(generator)]


def leg_refresh():
    body=["require market.version == 1 else 130","require book.version == 1 else 130",
          "require book.instance > 0 else 150","require market.instance == book.instance else 150",
          "require book.asset_index < 4 else 151","require market.asset_index == book.asset_index else 151",
          "require book.side <= 1 else 103","require market.side == book.side else 151",
          "require expected_sequence == book.sequence else 152",
          "require market.sequence > book.sequence else 152",
          "require market.price > 0 else 121",f"require market.price <= {MAX_PRICE} else 121",
          f"require market.a_current >= {MIN_A} else 122",f"require market.a_current <= {ADL_ONE} else 122",
          f"require market.initial_bps <= {MAX_BPS} else 123","require market.maint_bps <= market.initial_bps else 123",
          "require book.basis > 0 else 120",f"require book.basis <= {MAX_Q} else 120",
          f"require book.a_basis >= {MIN_A} else 122",f"require book.a_basis <= {ADL_ONE} else 122",
          "let qraw:u128 = book.basis * market.a_current",
          "let effective:u128 = (qraw + (book.a_basis - 1)) / book.a_basis",
          "let quantity = narrow(effective)",f"require quantity <= {MAX_Q} else 120",
          "let nraw:u128 = quantity * market.price",f"let notional:u128 = (nraw + {POS_SCALE-1}) / {POS_SCALE}",
          f"let maintenance:u128 = (notional * market.maint_bps + {MAX_BPS-1}) / {MAX_BPS}",
          f"let initial:u128 = (notional * market.initial_bps + {MAX_BPS-1}) / {MAX_BPS}"]
    # Lexical blocks reuse stack slots. The condition was already checked,
    # so each block is executed on every accepted refresh.
    for compiler_unit,p in ((funding_leg,"f"),(k_leg,"k"),(loss_carry,"b")):
        body+=["if market.sequence > book.sequence"]+transplant(compiler_unit,p)+["end"]
    for field in ("quantity","notional","maintenance","initial"):
        body += [f"book.{field}0 = narrow({field} % {W})",f"book.{field}1 = narrow({field} / {W})"] if field!="quantity" else [
            "book.quantity0 = quantity","book.quantity1 = 0"]
    body+=["book.sequence = market.sequence"]
    name,source=make_state("state_integrated_leg_refresh",["expected_sequence"],
                            [("market","owned",INDEX_SNAPSHOT),("book","signer mut owned",LEG_STATE)],
                            body,"F/K/B and risk valuation in one instruction; research snapshots only.")
    return name,source.replace("tools/gen_state.py","tools/gen_engine.py")


def aggregate():
    # Aggregate one record per canonical asset. Risk amounts have a checked
    # U128 total; signed F/K and unsigned B are exact widened 192-bit totals.
    body=["require book.version == 1 else 130","require book.instance > 0 else 150",
          "require book.sequence == expected_sequence else 152","require target_sequence > book.sequence else 152"]
    for i in range(4):
        leg=f"leg{i}"
        body += [f"require {leg}.version == 1 else 130",f"require {leg}.instance == book.instance else 150",
                 f"require {leg}.asset_index == {i} else 151",f"require {leg}.side <= 1 else 103",
                 f"require {leg}.sequence == target_sequence else 152",
                 f"require {leg}.basis <= {MAX_Q} else 120",
                 f"require {leg}.quantity1 == 0 else 120",f"require {leg}.quantity0 <= {MAX_Q} else 120"]
        body += [f"if {leg}.basis == 0"]
        for k in ("weight","quantity","notional","maintenance","initial","b_rem"):
            body += [f"require ({leg}.{k}0 | {leg}.{k}1) == 0 else 159"]
        body += ["end"]
        for k in ("f_cumulative","k_cumulative"):
            body += [f"if {leg}.{k}1 == {1<<63}",f"require {leg}.{k}0 != 0 else 110","end"]
    # Sum each quantity into six radix-2^32 words. Risk sums must fit U128.
    # Signed words are sign-extended; total of four signed I128s fits I192.
    for f,signed,nout in (("notional",False,2),("maintenance",False,2),("initial",False,2),
                          ("f_cumulative",True,3),("k_cumulative",True,3),("b_cumulative",False,3)):
        body+=["if target_sequence > book.sequence"]+[f"var sum{i} = 0" for i in range(6)]+["var tmp = 0","var carry = 0"]
        for i in range(4):
            leg=f"leg{i}"
            # Use a per-leg lexical block to reuse space.
            body += ["if target_sequence > book.sequence"]
            for w in range(2):
                body += [f"let part{2*w} = {leg}.{f}{w} % {B}",f"let part{2*w+1} = {leg}.{f}{w} / {B}"]
            body += [f"let part4 = (part3 / {B//2}) * {B-1}" if signed else "let part4 = 0","let part5 = part4","carry = 0"]
            for d in range(6):
                body += [f"tmp = sum{d} + part{d} + carry",f"sum{d} = tmp % {B}",f"carry = tmp / {B}"]
            if not signed:body+=["require carry == 0 else 141"]
            body+=["end"]
        if nout==2:body+=["require (sum4 | sum5) == 0 else 141"]
        for w in range(nout):body += [f"book.{f}{w} = sum{2*w} + sum{2*w+1} * {B}"]
        body+=["end"]
    body+=["book.sequence = target_sequence"]
    name,source=make_state("state_integrated_portfolio4",["expected_sequence","target_sequence"],
                           [(f"leg{i}","owned",LEG_STATE) for i in range(4)]+[("book","signer mut owned",PORTFOLIO_STATE)],
                           body,"Canonical four-leg aggregation of synchronized research records; no credit approval.")
    return name,source.replace("tools/gen_state.py","tools/gen_engine.py")


def generated():return dict([leg_refresh(),aggregate()])


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");a=p.parse_args()
    for name,source in generated().items():
        path=ROOT/(name+".root")
        if a.check:assert path.read_text()==source,name
        else:path.write_text(source)
