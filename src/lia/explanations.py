"""Small concept lessons with scoped follow-ups for examples and causes."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Lesson:
    topic: str
    overview: str
    example: str
    followup: str


_LESSONS = {
    'iteration': Lesson(
        'iteration',
        'An iterable can supply an iterator. An iterator has a position and yields one item at a time through `next()`. '
        'A generator is one way to create an iterator: a function with `yield` pauses at each value and resumes on the next request.',
        '```python\nvalues = iter([10, 20])\nprint(next(values))  # 10\n\ndef odds():\n    yield 1\n    yield 3\n\nitems = odds()\nprint(next(items))  # 1\n```',
        'Use a generator when values can be produced one at a time. Use an iterator class when you need explicit iterator state or additional methods. Once an iterator runs out, create a new iterator to start again.',
    ),
    'async generators': Lesson(
        'async generators',
        'A regular generator yields values to `for` one at a time. An async generator uses `async def` with `yield`, '
        'can `await` between values, and is consumed with `async for` inside async code.',
        '```python\nimport asyncio\n\nasync def delayed_numbers():\n    for value in range(3):\n        await asyncio.sleep(0.01)\n        yield value\n\nasync def main():\n    async for value in delayed_numbers():\n        print(value)\n\nasyncio.run(main())\n```',
        'Use a regular generator when each value is ready synchronously, such as a calculation or rows already in memory. '
        'Use an async generator when getting the next value may involve waiting for a network response or async event.',
    ),
    'tides': Lesson(
        'tides',
        'Tides are the ocean rising and falling near the shore. The Moon pulls on Earth and its water. '
        'That pull is a little stronger on the side closest to the Moon and a little weaker on the far side. '
        'The Sun also affects tides, and each coast’s shape affects the timing and height.',
        'Picture two broad regions of higher water on opposite sides of Earth. A coast can rotate through both regions in a lunar day. '
        'The real ocean has continents, shallow areas and currents that change this pattern.',
        'Many coasts pass two regions of higher water during a lunar day of about 24 hours and 50 minutes, '
        'which is why those coasts often see two high tides. Some places have one high tide or an uneven mix because their ocean basins respond differently.',
    ),
}


TIDES = _LESSONS["tides"]


def explain_turn(q, previous):
    if (re.match(r"^why\b", q)
            and re.search(r"\b(?:two|2)\b", q)
            and (re.search(r"\bhigh tides\b", q) or previous == TIDES)
            and re.search(r"\b(day|daily|tides)\b", q)):
        return TIDES.followup, TIDES
    if previous == TIDES and re.fullmatch(
            r"why (?:twice|two times|2 times)(?: (?:a|per|each) day)?", q):
        return TIDES.followup, TIDES
    if (previous == _LESSONS["iteration"] and re.fullmatch(
            r"(?:how (?:is|are) (?:that|it|they) different from|what about|and) (?:an? )?(?:iterator|iterators|generator|generators)", q)):
        return previous.overview, previous
    if isinstance(previous, Lesson):
        if re.fullmatch(r'(?:(?:can you |could you |please )?(?:show|give)(?: me)?(?: a| an)?(?: tiny| small| simple| another)? examples?|example)', q):
            return previous.example, previous
        if re.fullmatch(r'(?:when (?:should|would) i use (?:them|it|each one)|why (?:does that happen|are there (?:usually )?2 each day|are there (?:usually )?two each day))', q):
            return previous.followup, previous
    if isinstance(previous, Lesson) and previous.topic == 'iteration' and re.fullmatch(r'(?:and |what about |how about )?(?:a |the )?generators?', q):
        return previous.overview, previous
    if not re.search(r'\b(explain|difference|differs?|compare|what|how|meaning)\b', q):
        return None
    lesson = None
    if re.search(r'\b(?:python|async|asynchronous)\b', q) and re.search(r'\b(?:generators?|iterators?)\b', q):
        lesson = _LESSONS['async generators' if re.search(r'\b(?:async|asynchronous)\b', q) else 'iteration']
    elif re.search(r'\btides?\b', q) and not re.search(r'\b(today|tomorrow|forecast|time at|high tide at)\b', q):
        lesson = _LESSONS['tides']
    if lesson:
        return lesson.overview, lesson
    return None
