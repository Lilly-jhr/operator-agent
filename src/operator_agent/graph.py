"""The LangGraph graph. One thread per event.

State holds ids and fixed values only. Mail text, message text and prices stay in the database, so a checkpoint can neither
carry an injection forward nor go out of date, and forgetting a person does not mean editing checkpoints.
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt


class State(TypedDict, total=False):
    event: str
    kind: str
    route: str
    key: str
    outcome: str


def build(op, saver):
    """op is the Operator. Each node is one step of work; the checkpoint after it is the resume point."""
    g = StateGraph(State)

    def start(s):
        return {"route": {"team.new": "research", "week.start": "plan", "outreach.due": "compose", "promise.due": "compose", "reply.received": "read",
                          "message.redraft": "compose", "order.poll": "poll", "order.note": "tell_customer"}[s["kind"]]}

    def read(s):
        return {"route": op.read_reply(s["event"])}

    def research(s):
        op.research(s["event"])
        return {"outcome": "done"}

    def plan(s):
        op.plan(s["event"])
        return {"outcome": "done"}

    def poll(s):
        op.poll_order(s["event"])
        return {"outcome": "done"}

    def tell_customer(s):
        return op.tell_customer(s["event"])

    def order(s):
        return op.place_order(s["event"])

    def compose(s):
        return op.compose(s["event"])

    def gate(s):
        return op.gate(s["event"])

    def await_owner(s):
        # The value the graph is resumed with is ignored on purpose. Whether the owner approved is read from the approvals table.
        interrupt({"waiting_for": "owner", "key": s["key"]})
        return {}

    def commit(s):
        return {"outcome": op.gateway.commit(s["key"])}

    for f in (start, read, research, plan, poll, tell_customer, order, compose, gate, await_owner, commit):
        g.add_node(f.__name__, f)
    g.add_edge(START, "start")
    g.add_conditional_edges("start", lambda s: s["route"], ["research", "plan", "compose", "read", "poll", "tell_customer"])
    g.add_conditional_edges("read", lambda s: s["route"], {"compose": "compose", "order": "order", "stop": END})
    g.add_edge("compose", "gate")
    after = lambda s: {"held": "await_owner", "ready": "commit", "sending": "commit"}.get(s.get("outcome"), "stop")
    for n in ("gate", "order", "tell_customer"):
        g.add_conditional_edges(n, after, {"await_owner": "await_owner", "commit": "commit", "stop": END})
    g.add_edge("await_owner", "commit")
    for n in ("research", "plan", "poll", "commit"):
        g.add_edge(n, END)
    return g.compile(checkpointer=saver)
