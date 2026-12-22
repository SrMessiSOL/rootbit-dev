import unittest
from compare.trim36_check import build
from rb import dev
from rb.digits37 import lower

# One successful oracle per operation, with nonzero prior account state.
CASES = [
    [1, 45632753509, 54610181736, 100, 262345027, 202079045, 0, 0, 0, 0, 1, 546101817, 283756790, 1, 0, 0],
    [2, 119285810433, 151106312266, 151106312266, 194008440653337, 0, 0, 0, 0, 0, 1, 153153456841942, 0, 0, 0, 0],
    [3, 45804677154965, 76477837030523, 35649501521234, 61721709928982, 6641571606444, 890000000, 10000, 0, 0, 1, 1228510626049, 51845186531025, 75249326404474, 0, 601062230384],
    [4, 48617334702234, 60532914225118, 28775183641735, 27367687241328, 6059296250076, 1000000, 10000, 0, 0, 1, 6375932885923, 54676630952310, 54153790181594, 0, 3191157601],
    [5, 9870108062386, 15724731438239, 97614331454802, 85181175064150, 62404476742602, 1, 0, 0, 0, 1, 6309923141883, 9870108062386, 8612950478009, 0, 0],
    [6, 16199332623844, 87346884735706, 8813627471923, 80927003653656, 0, 0, 0, 0, 0, 1, 17484414047329, 1764242794053, 0, 0, 0],
    [7, 11953483168, 7554972214, 0, 0, 0, 0, 0, 0, 0, 1, 203453329649130, 7554972214, 377748610, 7177223604, 4398510954],
    [8, 0, 66872385, 286, 3600, 0, 1800000000, 1800356400, 109289, 3008486, 1, 66872385, 359337, 67231722, 8223172, 0],
    [9, 1800000000, 86400, 6192303744491, 515073689260, 1, 1800126526, 0, 0, 0, 1, 6707377433751, 0, 0, 0, 0],
    [10, 90020868674251, 85181260336442, 1528339928095, 136232905141, 71307119466982, 64525260930111, 2759773765394, 2239464706130, 0, 1, 3175035504573, 1782620065347, 0, 0, 0],
    [11, 215261, 0, 0, 0, 2575, 1, 0, 0, 0, 1, 329600, 329600, 1, 0, 0],
    [12, 1, 357427, 36611631, 32768, 4750014, 12, 0, 0, 0, 1, 357427, 36611631, 4750014, 4810014, 0],
    [13, 4, 0, 1, 0, 18, 2562, 247227, 60110331, 4949020, 1, 277517, 17878191, 0, 0, 0],
    [14, 34491519, 28894303, 12586717, 352839, 0, 0, 0, 0, 0, 1, 1, 34844358, 28894303, 12939556, 0],
]


class SuffixProfile(unittest.TestCase):
    def test_dirty_outputs(self):
        compiler, base = build(True, True)
        compiler.suffix37 = True
        binary = lower(compiler, base)[0]
        self.assertLess(len(binary), 7000)
        fields = ('status', *'pqrst')
        for row in CASES:
            with self.subTest(op=row[0]):
                case = dict(inputs=dict(zip(('op', *'abcdefghi'), row[:10])),
                            accounts={'out':dict.fromkeys(fields, 2**64-1)}, status=0)
                state = dev.simulate(compiler,binary,case)['state']
                self.assertEqual([state['out.'+k] for k in fields],row[10:])
        for op in (0, 15, 2**64-1):
            case = dict(inputs=dict.fromkeys(('op', *'abcdefghi'),0),
                        accounts={'out':dict.fromkeys(fields, 123)},status=1)
            case['inputs']['op']=op
            dev.simulate(compiler,binary,case)

    def test_empty_reserves_and_checked_balances(self):
        compiler, base = build(True, True)
        compiler.suffix37 = True
        image = lower(compiler,base)[0]
        limit = 2**64-1
        fields = ('status', *'pqrst')

        def replay(args, status, expected=None):
            data = dict.fromkeys(('op', *'abcdefghi'),0)
            data.update(zip(data,args))
            case = dict(inputs=data, accounts={'out':dict.fromkeys(fields,limit)}, status=status)
            state = dev.simulate(compiler,image,case)['state']
            if expected is not None:
                self.assertEqual([state['out.'+k] for k in fields], expected)

        for e in (2**61-1,2**61,2**61+1,2**62-1,2**62,2**62+1):
            for c,d in ((0,e),(e,0),(e+1,0),(0,e+1),(e+1,e+1),(2*e,e)):
                a,b = e+2,e+3
                minted = min(x*e//y for x,y in ((a,c),(b,d)) if y)
                replay([5,a,b,c,d,e,minted],0,
                       [1,minted,(minted*c+e-1)//e,(minted*d+e-1)//e,0,0])
                replay([5,a,b,c,d,e,minted+1],1)
        replay([5,1,1,0,0,1],1)
        replay([10,limit,limit,0,0,limit,0,0,limit],0,[1,0,0,0,0,0])
        for index in (2,3,4,6,7,8):
            args=[10]+[0]*8
            args[index]=1
            replay(args,1)
