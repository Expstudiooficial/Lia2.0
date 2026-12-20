"""Measure shipping defaults separately from the no-wait algorithm benchmark."""

import os, time, sys, resource, statistics as stats, platform, json


def mark(event, **extra):
    print(
        json.dumps(
            dict(
                event=event,
                wall=time.perf_counter() - start,
                cpu=time.process_time() - cpu,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                **extra,
            )
        ),
        flush=True,
    )


start = time.perf_counter()
cpu = time.process_time()
from lia import LiaEngine

engine = LiaEngine(defer_packs=True, low_memory=True)
cid = engine.memory.create_conversation("Synthetic timing")
mark(
    "ready",
    python=platform.python_version(),
    platform=platform.platform(),
    templates=len(engine.templates),
    wait=os.getenv("LIA_MIN_THINK", "default"),
)
query = "What's the capital of Germany?"
a = engine.respond(query, conversation_id=cid)
mark("first", query=query, answer=a.text)
engine.finish_loading()
mark("indexed", templates=len(engine.templates))
for q in (
    "hi there",
    "Is a penguin a bird?",
    "What is 23 times 7?",
    "If all dars are wugs and all wugs are pels, are all dars pels?",
    "A tram travels 98 km in 2 hours. What is its average speed?",
    "Write Python code to count words in a string",
):
    st = time.perf_counter()
    a = engine.respond(q, conversation_id=cid)
    mark(
        "turn",
        latency=time.perf_counter() - st,
        query=q,
        answer=a.text[:350],
        intent=a.intent,
        effort=a.effort.value,
    )
engine.close()
