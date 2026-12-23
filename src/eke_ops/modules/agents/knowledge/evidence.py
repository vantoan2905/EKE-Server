from eke_ops.modules.retrieval.ports import SearchHit

MAX_EVIDENCE = 40


class EvidenceLedger:
    """Evidence returned by tools in this run, labelled S1, S2, ... in arrival order.

    An answer may cite only these labels, so a planner cannot invent a citation.
    """

    def __init__(self) -> None:
        self.hits: dict[str, SearchHit] = {}
        self.refs: dict[str, str] = {}

    def add(self, hits: list[SearchHit]) -> list[str]:
        refs = []
        for hit in hits:
            if hit.chunk_id not in self.refs:
                if len(self.hits) >= MAX_EVIDENCE:
                    continue
                ref = f"S{len(self.hits) + 1}"
                self.refs[hit.chunk_id] = ref
                self.hits[ref] = hit
            refs.append(self.refs[hit.chunk_id])
        return refs

    def chunk_ids(self) -> list[str]:
        return [hit.chunk_id for hit in self.hits.values()]
