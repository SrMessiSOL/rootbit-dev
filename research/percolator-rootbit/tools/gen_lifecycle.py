"""Synthetic lifecycle integration, no order execution or financial settlement.

The control record sequences synthetic position observations independently
of the market epoch. Existing index accumulators are never reset.
"""
from gen_limbs import ROOT
from gen_risk import MAX_Q,MAX_PRICE,MIN_A,ADL_ONE,POS_SCALE,MAX_BPS,W
from gen_state import make_state
from engine_layouts import INDEX_SNAPSHOT,LEG_STATE

CONTROL=("version","instance","asset_index","side","revision")
MAX_WORD=(1<<64)-1


def generated():
    body=["require control.version == 1 else 130","require market.version == 1 else 130",
          "require book.version == 1 else 130","require book.instance > 0 else 150",
          "require control.instance == book.instance else 150","require market.instance == book.instance else 150",
          "require book.asset_index < 4 else 151","require control.asset_index == book.asset_index else 151",
          "require market.asset_index == book.asset_index else 151","require book.side <= 1 else 103",
          "require market.side == book.side else 151","require control.side == book.side else 151",
          "require control.revision == expected_revision else 152",f"require control.revision < {MAX_WORD} else 152",
          "require book.sequence == expected_sequence else 152","require market.sequence >= book.sequence else 152",
          "require operation <= 3 else 153","require market.price > 0 else 121",f"require market.price <= {MAX_PRICE} else 121",
          f"require market.a_current >= {MIN_A} else 122",f"require market.a_current <= {ADL_ONE} else 122",
          f"require market.initial_bps <= {MAX_BPS} else 123","require market.maint_bps <= market.initial_bps else 123",
          f"require new_basis <= {MAX_Q} else 120",f"require book.basis <= {MAX_Q} else 120",
          "require book.weight1 == 0 else 159","require book.weight0 == book.basis else 159"]
    # Persistent signed fields and incoming target fields must be canonical.
    for f in ("f_snap","f_cumulative","k_snap","k_cumulative"):
        body += [f"if book.{f}1 == {1<<63}",f"require book.{f}0 != 0 else 110","end"]
    for f in ("f_target","k_target"):
        body += [f"if market.{f}1 == {1<<63}",f"require market.{f}0 != 0 else 110","end"]
    body += ["require (book.b_rem0 | book.b_rem1) == 0 else 160",
             "if book.basis == 0"]
    for f in ("quantity","notional","maintenance","initial"):
        body += [f"require (book.{f}0 | book.{f}1) == 0 else 159"]
    body += ["if operation == 0","require new_basis > 0 else 120","else",
             "require operation == 3 else 161","require new_basis == 0 else 120",
             "require market.sequence > book.sequence else 152","end","else",
             "require market.sequence == book.sequence else 152",
             "if operation == 1","require new_basis > 0 else 120","require new_basis != book.basis else 161",
             "else","require operation == 2 else 161","require new_basis == 0 else 120","end"]
    # Changing fixed synthetic basis is allowed only at exact refresh
    # boundaries; no sub-atom carry is discarded and existing accumulators
    # remain as historical math records, not withdrawable PnL.
    for f in ("f","k","b"):
        for i in range(2):
            body += [f"require book.{f}_snap{i} == market.{f}_target{i} else 160"]
    body += ["end",
             "book.basis = new_basis","book.a_basis = market.a_current",
             "book.weight0 = new_basis","book.weight1 = 0"]
    for f in ("f","k","b"):
        for i in range(2):body += [f"book.{f}_snap{i} = market.{f}_target{i}"]
    body += ["book.sequence = market.sequence","book.quantity0 = new_basis","book.quantity1 = 0",
             "let raw:u128 = new_basis * market.price",f"let notional:u128 = (raw + {POS_SCALE-1}) / {POS_SCALE}",
             f"let maintenance:u128 = (notional * market.maint_bps + {MAX_BPS-1}) / {MAX_BPS}",
             f"let initial:u128 = (notional * market.initial_bps + {MAX_BPS-1}) / {MAX_BPS}"]
    for f in ("notional","maintenance","initial"):
        body += [f"book.{f}0 = narrow({f} % {W})",f"book.{f}1 = narrow({f} / {W})"]
    body += ["control.revision = control.revision + 1"]
    name,source=make_state("state_synthetic_position_lifecycle",
        ["expected_revision","expected_sequence","operation","new_basis"],
        [("market","owned",INDEX_SNAPSHOT),("book","signer mut owned",LEG_STATE),("control","mut owned",CONTROL)],
        body,"Synthetic attach/resize/detach and idle observation; preserve all historical index totals.")
    return {name:source.replace("tools/gen_state.py","tools/gen_lifecycle.py")}


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");a=p.parse_args()
    for name,s in generated().items():
        path=ROOT/(name+".root")
        if a.check:assert path.read_text()==s,name
        else:path.write_text(s)
