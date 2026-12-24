"""Builds each agent's context from the recipe in its registry entry.

Every source reads one table or registry entry, so two agents never hold different copies of a fact. Sources marked never_cut
fail loudly when they pass their budget. Others lose their oldest lines first and say how many were left out.
"""
from .security import fence


class OverBudget(RuntimeError):
    pass


def tokens(text):
    """About four characters to a token. An estimate, used the same way for every agent."""
    return (len(text) + 3) // 4


def build(agent, sources):
    """sources: name -> (lines, data). Returns the prompt, the structured form of what was kept, and a manifest for the trace."""
    parts, data, manifest = [], {}, []
    for step in agent["context"]:
        name, limit = step["source"], step["max_tokens"]
        lines, facts = sources[name]()
        kept, dropped = list(lines), 0
        while kept and tokens("\n".join(kept)) > limit:
            if step.get("never_cut"):
                raise OverBudget(f"{agent['id']}: '{name}' needs {tokens(chr(10).join(kept))} tokens, budget {limit}")
            if len(kept) == 1:
                kept = [kept[0][: limit * 4]]
                break
            kept.pop(0)
            dropped += 1
        body = "\n".join(kept)
        if step.get("untrusted"):
            body = fence(body)
        if dropped:
            body = f"({dropped} older lines left out)\n{body}"
        parts.append(f"## {name}\n{body}")
        # A model that works from data must not see more than the prompt shows.
        data[name] = facts[-len(kept):] if isinstance(facts, list) and dropped else facts
        manifest.append({"source": name, "tokens": tokens(body), "budget": limit, "left_out": dropped, "trust": "untrusted" if step.get("untrusted") else "own"})
    return "\n\n".join(parts), data, manifest
