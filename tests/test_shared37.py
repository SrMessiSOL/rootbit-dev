import unittest
from compare.trim36_check import build
from rb import dev
from rb.digits37 import lower
from rb.goals37 import choose


class Shared(unittest.TestCase):
    def test_constraints(self):
        for goal in ("mean","worst"):
            self.assertEqual(choose(goal).name,"standard")
            self.assertEqual(choose(goal,6900).name,"shared")
        self.assertEqual(choose("balanced").name,"shared")
        with self.assertRaises(ValueError):
            choose("size",6900,646)
        with self.assertRaises(ValueError):
            choose("size").validate(bytes(6888))

    def test_boundaries(self):
        compiler, base = build(True, True)
        compiler.suffix37 = compiler.shared37 = True
        image = lower(compiler,base)[0]
        choose("size").validate(image)
        limit = 2**64-1
        fields = ('status', *'pqrst')

        def run(args, expected=None):
            data = dict.fromkeys(('op', *'abcdefghi'),0)
            data.update(zip(data,args))
            case = dict(inputs=data, accounts={'out':dict.fromkeys(fields,limit)},
                        status=int(expected is None))
            state = dev.simulate(compiler,image,case)['state']
            if expected:
                self.assertEqual([state['out.'+k] for k in fields],[1,*expected,0,0,0])

        run([2,0,0])
        run([6,0,1,1,1])
        for d in (1,2**21-1,2**21,2**42-1,2**42,2**42+1,limit):
            for a in (1,d,max(1,d-1)):
                p = a*limit//d
                q = a*(d-1)//d
                run([2,a,d,1,limit],(p,q))
                run([6,a,limit,d-1,d,p,q],(p,q))
                run([6,a,limit,d-1,d,p,q+1])
                if p < limit:
                    run([6,a,limit,d-1,d,p+1,q])
