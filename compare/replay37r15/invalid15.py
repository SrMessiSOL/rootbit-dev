import random
s=974604902002758
rng=random.Random(s)
with open(f'{s}/bad.csv','w') as f:
    for idx in range(140000):
        d=rng.randrange(1,2**42)
        a=rng.randrange(1,d+1)
        y,z=rng.getrandbits(63),rng.getrandbits(63)
        p,q=a*y//d,a*z//d
        row=([2,a,d,d+1,y,0,0,0,0,0],
             [6,a,y,z,d,p+1,q,0,0,0],
             [6,a,y,z,d,p,q+1,0,0,0],
             [10,d,a,d-a,1,y,0,0,0,0],
             [10,y,0,0,0,d,a,d-a,1,0])[idx%5]
        print(idx,*row,sep=',',file=f)
