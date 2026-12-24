"""Canonical *research* account records, all little-endian U64 words.

No actual Percolator/Solana account discriminator, custody or authorization.
The names and layouts intentionally distinguish these records from production.
"""
import struct

VERSION=1
WORD_MAX=(1<<64)-1
U128_MAX=(1<<128)-1
I128_MAX=(1<<127)-1
I128_MIN=-(1<<127)

ASSET_FUNDING=("version","last_slot","price","a_long","a_short","f_long0","f_long1","f_short0","f_short1")
LOSS_CARRY=("version","weight0","weight1","b_snap0","b_snap1","b_rem0","b_rem1","cumulative0","cumulative1")
FUNDING_LEG=("version","basis","a_basis","f_snap0","f_snap1","cumulative0","cumulative1")
K_LEG=("version","basis","a_basis","k_snap0","k_snap1","cumulative0","cumulative1")
MARKET=("version","sequence","lag_penalty")+tuple(
    f"m{i}_{k}" for i in range(4) for k in ("price","a_long","a_short","maint_bps","initial_bps"))
PORTFOLIO=("version","capital","fee_debt","equity_penalty")+tuple(
    f"l{i}_{k}" for i in range(4) for k in ("basis","short","a_basis","loss"))+(
    "observed_sequence","gross_notional0","gross_notional1","gross_maint0","gross_maint1",
    "gross_initial0","gross_initial1","deductions0","deductions1")


def encode(layout,record):
    if set(record)!=set(layout) or len(layout)!=len(set(layout)):
        raise ValueError("record keys must exactly match layout")
    if any(type(record[k]) is not int or not 0<=record[k]<=WORD_MAX for k in layout):
        raise ValueError("record word out of range")
    return struct.pack("<"+"Q"*len(layout),*(record[k] for k in layout))


def decode(layout,data):
    if len(data)!=8*len(layout):raise ValueError("record byte length mismatch")
    return dict(zip(layout,struct.unpack("<"+"Q"*len(layout),data)))


def words(prefix,value,signed=False):
    if signed:
        if not I128_MIN<=value<=I128_MAX:raise ValueError("I128 value out of range")
        value &= U128_MAX
    elif not 0<=value<=U128_MAX:raise ValueError("U128 value out of range")
    return {prefix+"0":value&WORD_MAX,prefix+"1":value>>64}


def value(record,prefix,signed=False):
    r=record[prefix+"0"]|(record[prefix+"1"]<<64)
    return r-(1<<128) if signed and r>>127 else r


def layout_manifest():
    return {name:{"bytes":8*len(fields),"offsets":{f:8*i for i,f in enumerate(fields)}}
        for name,fields in (("asset_funding",ASSET_FUNDING),("loss_carry",LOSS_CARRY),
                           ("funding_leg",FUNDING_LEG),("k_leg",K_LEG),("market_valuation4",MARKET),("portfolio_valuation4",PORTFOLIO))}
