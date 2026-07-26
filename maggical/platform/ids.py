from collections import defaultdict
import re


class IdFactory:
    def __init__(self) -> None:
        self._counters: defaultdict[str, int] = defaultdict(int)

    def next(self, prefix: str) -> str:
        self._counters[prefix] += 1
        return f"{prefix}_{self._counters[prefix]:04d}"

    def observe(self, item_id: str) -> None:
        match = re.fullmatch(r"(?P<prefix>[a-z]+)_(?P<number>\d+)", item_id)
        if not match:
            return
        prefix = match.group("prefix")
        number = int(match.group("number"))
        self._counters[prefix] = max(self._counters[prefix], number)
