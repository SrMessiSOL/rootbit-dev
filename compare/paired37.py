"""Arithmetic cut points for Receipt Claim and Remove Liquidity (unsigned u64)."""
import z3 as z

MAX=2**64-1
B=2**21

def prove():
    count=0
    def exclude(label,*bad):
        nonlocal count
        s=z.Solver()
        s.set(timeout=15000)
        s.add(*bad)
        result=s.check()
        if result!=z.unsat:
            raise ValueError((label,result,s.model() if result==z.sat else s.reason_unknown()))
        count+=1
        print(label,flush=True)
    a,d,x,y,k,h,l,t,f,u,r,v,w,p,q=z.Ints('a d x y k h l t f u r v w p q')
    # For each reserve x = td+f. Decompose a into hB+l.
    # hf = ud+r and rB+lf = vd+w yield the exact Euclidean witness.
    # Polynomial certificate. The right hand side is a linear combination
    # of the four witness residuals, all zero on the arithmetic path.
    residual=a*(x-t*d-f)+f*(a-h*B-l)+B*(h*f-u*d-r)+(r*B+l*f-v*d-w)
    exclude('digit identity',z.simplify(a*x-(a*t+u*B+v)*d-w-residual,som=True)!=0)
    exclude('digit widths',d>=1,d<B*B,0<=h,h<B,0<=l,l<B,
            0<=r,r<d,0<=f,f<d,z.Or(h*f>MAX,r*B+l*f>MAX))
    exclude('bounded quotient',d>=1,0<=a,a<=d,0<=x,x<=MAX,
            0<=w,w<d,a*x==p*d+w,z.Or(p<0,p>MAX))
    exclude('partial sums',0<=a,0<=t,0<=u,0<=v,a*t+u*B+v<=MAX,
            z.Or(a*t>MAX,u*B>MAX,u*B+v>MAX))
    exclude('claim complement',d>=1,d<=MAX,0<=y,y<=d,z.Or(d-y<0,d-y>MAX))
    exclude('normalization bounds',d>=1,d<=MAX,0<=a,a<=d,k*d<=MAX,(k+1)*d>MAX,
            z.Or(k<1,k*a>MAX,k*d<=MAX//2))
    exclude('scaled identity',z.simplify(k*a*x-p*(k*d)-k*w-k*(a*x-p*d-w),som=True)!=0)
    exclude('scaled remainder',k>=1,w>=0,w<d,z.Or(k*w<0,k*w>=k*d))
    # The new wide divider doubles a two-limb dividend when k is 2 or 3.
    exclude('double divisor',2<=k,k<=3,d>0,k*d<=MAX,(k+1)*d>MAX,
            z.Or(2*d>MAX,2*d<2**63))
    exclude('double carry',0<=h,h<d,d<2**63,0<=l,l<=MAX,
            0<=t,t<=1,r==2*l-t*2**64,r>=0,r<=MAX,
            z.Or(2*h+t>=2*d,(2*h+t)*2**64+r!=2*(h*2**64+l)))
    # Establish acceptance and reported outputs for both selectors given
    # their two Euclidean witnesses. Withdrawal has independent minima.
    for selector,second in [(2,d-y),(6,y)]:
        domain=[0<=a,a<=d,1<=d,d<=MAX,x>=0,x<=MAX,y>=0,y<=MAX]
        domain += [y<=d] if selector==2 else [a>0]
        for reserve,result in [(x,p),(second,q)]:
            exclude((selector,str(result)),*domain,result*d<=a*reserve,
                    a*reserve<(result+1)*d,result!=a*reserve/d)
    return count

if __name__=='__main__':
    print('Proved arithmetic obligations',prove())
