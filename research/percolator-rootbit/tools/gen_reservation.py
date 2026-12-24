"""Bounded four-domain reserve/encumbrance state for offline research.

This is a synthetic atom ledger, NOT Percolator lien creation or redemption.
No token flow or financial authorization; global stock is immutable.
"""
from gen_limbs import ROOT
from gen_state import make_state

DOMAINS=4
FIELDS=("version","instance","sequence","insurance_stock")+tuple(
    f"d{i}_{f}" for i in range(DOMAINS) for f in ("budget","reserved","valid","impaired"))
MAX_WORD=(1<<64)-1


def invariant():
    # Valid+impaired <= reserved, calculated without overflowing U64.
    out=[]
    for i in range(DOMAINS):
        p=f"book.d{i}_"
        out += [f"require {p}reserved <= {p}budget else 155",
                f"require {p}valid <= {p}reserved else 156",
                f"require {p}impaired <= {p}reserved - {p}valid else 156"]
    return out


def generated():
    body=["require book.version == 1 else 130","require book.instance > 0 else 150",
          "require instance == book.instance else 150","require expected_sequence == book.sequence else 152",
          f"require book.sequence < {MAX_WORD} else 152","require domain < 4 else 151",
          "require operation <= 5 else 153","require amount > 0 else 154"]+invariant()
    body+=["let total:u128 = "+" + ".join(f"book.d{i}_reserved" for i in range(DOMAINS)),
           "let total_high = narrow(total / 18446744073709551616)","require total_high == 0 else 157","let total64 = narrow(total % 18446744073709551616)","require total64 <= book.insurance_stock else 157"]
    # Only one branch can execute; stock, budget and other domains stay fixed.
    for i in range(DOMAINS):
        p=f"book.d{i}_"
        body += [f"if domain == {i}",
                 f"let free = {p}reserved - {p}valid - {p}impaired",
                 "if operation == 0",f"require amount <= {p}budget - {p}reserved else 155",
                 "require amount <= book.insurance_stock - total64 else 157",
                 f"{p}reserved = {p}reserved + amount","end",
                 "if operation == 1","require amount <= free else 158",f"{p}reserved = {p}reserved - amount","end",
                 "if operation == 2","require amount <= free else 158",f"{p}valid = {p}valid + amount","end",
                 "if operation == 3",f"require amount <= {p}valid else 158",f"{p}valid = {p}valid - amount","end",
                 "if operation == 4",f"require amount <= {p}valid else 158",
                 f"{p}valid = {p}valid - amount",f"{p}impaired = {p}impaired + amount","end",
                 "if operation == 5",f"require amount <= {p}impaired else 158",
                 f"{p}impaired = {p}impaired - amount",f"{p}reserved = {p}reserved - amount","end",
                 "end"]
    body+=invariant()+["let next_total:u128 = "+" + ".join(f"book.d{i}_reserved" for i in range(DOMAINS)),
                       "let next_high = narrow(next_total / 18446744073709551616)","require next_high == 0 else 157","let next_low = narrow(next_total % 18446744073709551616)","require next_low <= book.insurance_stock else 157","book.sequence = book.sequence + 1"]
    name,source=make_state("state_reservation_book4",["instance","expected_sequence","domain","operation","amount"],
                           [("book","signer mut owned",FIELDS)],body,
                           "Synthetic reserve/encumbrance relabeling; immutable quote stock and budgets; no token flow.")
    return {name:source.replace("tools/gen_state.py","tools/gen_reservation.py")}


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");a=p.parse_args()
    for name,source in generated().items():
        path=ROOT/(name+".root")
        if a.check:assert path.read_text()==source
        else:path.write_text(source)
