"""Versioned, synthetic integrated-engine records. No production ABI."""
def limbs(prefix,n=2):return tuple(prefix+str(i) for i in range(n))

INDEX_SNAPSHOT=("version","instance","asset_index","side","sequence","price","a_current",
                "maint_bps","initial_bps")+limbs("f_target")+limbs("k_target")+limbs("b_target")
LEG_STATE=("version","instance","asset_index","side","sequence","basis","a_basis")+limbs("weight")+(
    limbs("f_snap")+limbs("f_cumulative")+limbs("k_snap")+limbs("k_cumulative")+
    limbs("b_snap")+limbs("b_rem")+limbs("b_cumulative")+limbs("quantity")+
    limbs("notional")+limbs("maintenance")+limbs("initial"))
PORTFOLIO_STATE=("version","instance","sequence")+limbs("notional")+limbs("maintenance")+limbs("initial")+(
    limbs("f_cumulative",3)+limbs("k_cumulative",3)+limbs("b_cumulative",3))


def manifest():
    return {k:{"bytes":len(v)*8,"offsets":{f:i*8 for i,f in enumerate(v)}} for k,v in
            (("index_snapshot",INDEX_SNAPSHOT),("leg_state",LEG_STATE),("portfolio_state",PORTFOLIO_STATE))}
