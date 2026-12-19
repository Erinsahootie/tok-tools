#!/usr/bin/env python3
"""Seed-and-replay example: deterministic differential check."""
import random, sys
def gen(seed):
    r=random.Random(seed); return [r.randrange(100) for _ in range(20)]
def impl_a(xs): return sorted(xs)
def impl_b(xs):
    ys=list(xs)
    for i in range(len(ys)):
        for j in range(i+1,len(ys)):
            if ys[j]<ys[i]: ys[i],ys[j]=ys[j],ys[i]
    return ys
if __name__=="__main__":
    seed=int(sys.argv[1]) if len(sys.argv)>1 else 1218
    xs=gen(seed); a,b=impl_a(xs),impl_b(xs)
    print(f"seed={seed} input={xs}")
    print("match" if a==b else f"DIVERGE a={a} b={b}")
    sys.exit(0 if a==b else 1)
