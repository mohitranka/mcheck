"""A bounded queue shared by several producers and one consumer.

Each producer puts one item into a fixed-size buffer. Putting is three
steps: read ``count`` into a local, write the item into slot ``count``,
then store ``count + 1``. The consumer takes items from the front until it
has received one item from every producer.

variant="racy":   the three steps are not protected. Two producers can read
                  the same count and write into the same slot, so one item
                  is overwritten and lost. The consumer then waits forever
                  for it while the producers have finished: a deadlock.
variant="locked": producers take a lock around the three steps. Every item
                  arrives.
"""

from mcheck import Model


def build(n: int = 2, capacity: int = 2, variant: str = "racy") -> Model:
    if variant not in ("racy", "locked"):
        raise ValueError("variant must be 'racy' or 'locked'")
    m = Model("bounded queue", f"{n} producers, capacity {capacity}, {variant}")
    m.var("buf", (None,) * capacity)
    m.var("count", 0)
    m.var("lock", None)

    for i in range(n):
        start = "start" if variant == "locked" else "ready"
        p = m.process(f"prod{i}", start=start, final=["done"], locals={"slot": 0})
        if variant == "locked":
            p.action("start", "ready", "lock",
                     guard=lambda g, l: g["lock"] is None,
                     update=lambda g, l, i=i: g.__setitem__("lock", i))
        p.action("ready", "write", "read_count",
                 guard=lambda g, l: g["count"] < capacity,
                 update=lambda g, l: l.__setitem__("slot", g["count"]))

        def write(g, l, i=i):
            buf = list(g["buf"])
            buf[l["slot"]] = f"item{i}"
            g["buf"] = tuple(buf)

        p.action("write", "bump", "write_slot", update=write)
        p.action("bump", "unlock" if variant == "locked" else "done", "store_count",
                 update=lambda g, l: g.__setitem__("count", l["slot"] + 1))
        if variant == "locked":
            p.action("unlock", "done", "unlock", update=lambda g, l: g.__setitem__("lock", None))

    c = m.process("consumer", start="waiting", final=["done"], locals={"got": ()})

    def take(g, l):
        buf = g["buf"]
        l["got"] = l["got"] + (buf[0],)
        g["buf"] = buf[1:] + (None,)
        g["count"] -= 1

    c.action("waiting", "waiting", "take",
             guard=lambda g, l: g["count"] > 0 and len(l["got"]) < n, update=take)
    c.action("waiting", "done", "finish", guard=lambda g, l: len(l["got"]) == n)

    m.invariant("count_in_range", lambda s: 0 <= s.g["count"] <= capacity)
    m.invariant("no_duplicates", lambda s: len(set(s.l["consumer"]["got"])) == len(s.l["consumer"]["got"]))
    return m
