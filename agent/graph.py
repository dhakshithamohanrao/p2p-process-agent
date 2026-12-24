"""The fixed workflow: scope, plan, run, check, answer, propose.

The language model decides what to look up and how to say it. Code runs the tools, fills in the
numbers and blocks a draft without evidence.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agent import prompts
from agent.brain import Brain
from agent.complete import CAREFUL, complete, supported
from agent.coverage import left_out, named_in, with_filters
from agent.references import UnknownReference, fill, loose_numbers, offer, tie_numbers
from agent.schemas import Draft, ProposalDraft, Scope
from mcp_server.store import Store

MAX_CALLS = 6
MAX_QUESTION = 500
HIDDEN_TOOLS = {"save_proposal"}  # only code may call it, after a person has decided

FAILED = {
    "en": "I could not write an answer that is fully backed by the data, so I am not giving one. "
    "The results below are correct and can be checked.",
    "de": "Ich konnte keine Antwort schreiben, die vollständig durch die Daten belegt ist. Deshalb "
    "gebe ich keine. Die Ergebnisse unten sind richtig und können geprüft werden.",
}
NO_RESULT = {
    "en": "The tools could not produce a result for this question.",
    "de": "Die Werkzeuge konnten für diese Frage kein Ergebnis liefern.",
}
UNVERIFIED = {
    "en": "Unverified metric: this number comes from a free query without a tested definition.",
    "de": "Ungeprüfte Kennzahl: Diese Zahl stammt aus einer freien Abfrage ohne getestete "
    "Definition.",
}


class State(TypedDict, total=False):
    question: str
    scope: dict
    named: dict[str, str]
    replanned: bool
    plan: list[dict]
    results: dict[str, dict]
    errors: list[str]
    draft: dict
    problems: list[str]
    attempts: int
    status: str  # answered, refused, failed
    answer: str
    evidence: list[dict]
    assumptions: list[str]
    confidence: str
    proposal: dict


# "Blocks cause delays" is a claim. "It is not proven that blocks cause delays" is not.
CLAIM = re.compile(
    r"^(?!.*\b(?:not?|whether|if|nicht|kein\w*|ob)\b).*\b(?:causes?|caused|verursach\w*)\b",
    re.IGNORECASE,
)
TERM_GIVEN = re.compile(r"\b\d{1,3}[- ]?(?:days?\b|Tage|tägig)", re.IGNORECASE)


def find_problems(
    draft: str, question: str, kind: str, results: dict[str, dict], named: dict | None = None
) -> list[str]:
    """Everything that is wrong with a draft. An empty list means every claim has evidence."""
    try:
        text, evidence = fill(draft, results)
    except UnknownReference as error:
        return [f"Unknown reference: {error}."]
    problems = []
    if loose := loose_numbers(draft, question):
        problems.append(f"These numbers have no reference: {', '.join(loose)}.")
    if not evidence:
        problems.append("The answer refers to no result.")
    used = [(item.reference, item.arguments, item.filters) for item in evidence]
    if evidence and (gone := left_out(named or {}, used)):
        problems.append(f"The numbers are not for what the question names: {', '.join(gone)}.")
    fields = {item.reference.rsplit(".", 1)[-1] for item in evidence}
    if kind == "cause":
        compared = [r for r in results.values() if r["tool"] == "compare_groups"]
        needed = {"simple_gap"}
        if any(r["values"].get("like_for_like_gap") is not None for r in compared):
            needed |= {"like_for_like_gap", "low", "high"}
        if missing := needed - fields:
            problems.append(
                f"An answer about a cause must also show: {', '.join(sorted(missing))}."
            )
    if any(item.tool == "compare_groups" for item in evidence) and CLAIM.search(text):
        problems.append("The comparison shows a difference, not a cause. Do not write 'cause'.")
    shown = {item.reference.split(".", 1)[0] for item in evidence}
    weak = {
        r["values"]["verdict"]
        for name, r in results.items()
        if name in shown and r["values"].get("verdict") in ("uncertain", "no clear effect")
    }
    if weak and not CAREFUL.search(text):
        problems.append(f"The verdict is {' and '.join(sorted(weak))}. Say so in the answer.")
    if any(item.tool == "what_if" for item in evidence) and not {"from_days", "to_days"} <= fields:
        problems.append("A simulated change needs its range: from_days and to_days.")
    assumed = any(item.reference.endswith(("share_late", "n_late")) for item in evidence)
    if (kind == "lateness" or assumed) and "term_days" not in fields:
        problems.append("Name the assumed payment term with a reference to term_days.")
    if re.search(r"(€|\beuros?\b|\bEUR\b)", draft, re.IGNORECASE):
        problems.append("Money values are disguised, so euros must not appear.")
    return problems


def _data(value: Any) -> str:
    # A closing tag inside a vendor name must not end the data block early.
    text = json.dumps(value, ensure_ascii=False, default=str)
    return f"<data>{text.replace('</', '<\\/')}</data>"


def build(brain: Brain, tools: list, store: Store, checkpointer=None, checks: bool = True):
    """`checks=False` gives the 'tools only' system for the comparison in the evaluation."""
    by_name = {tool.name: tool for tool in tools}
    offered = [tool for tool in tools if tool.name not in HIDDEN_TOOLS]

    def ask(prompt: str, state: State, *extra: str) -> list:
        human = "\n\n".join([f"Question: {state['question']}", *extra])
        return [SystemMessage(f"{prompts.BASE}\n\n{prompt}"), HumanMessage(human)]

    def set_filters(step: dict, state: State) -> dict:
        accepted = set(by_name[step["name"]].args) if step["name"] in by_name else set()
        return with_filters(step["args"], accepted, state["named"])

    async def call(name: str, args: dict) -> tuple[dict | None, str]:
        if name not in by_name or name in HIDDEN_TOOLS:
            return None, f"there is no tool {name!r}"
        message = await by_name[name].ainvoke(
            {"name": name, "args": args, "id": "call", "type": "tool_call"}
        )
        if message.status == "error":
            return None, " ".join(part.get("text", "") for part in message.content)[:800]
        return dict(message.artifact["structured_content"]) | {"tool": name, "arguments": args}, ""

    async def scope(state: State) -> State:
        about, _ = await call("describe_data", {})
        gaps = about["values"]["cannot_answer"]
        listed = "\n".join(f"- {name}: {text}" for name, text in gaps.items())
        prompt = prompts.SCOPE.format(cannot_answer=listed)
        found = await brain.ask("scope", Scope, ask(prompt, state))
        named = named_in(state["question"], about["values"]["spend_areas"]) if checks else {}
        update: State = {
            "scope": found.model_dump(), "named": named, "replanned": False,
            "attempts": 0, "results": {}, "errors": [],
        }  # fmt: skip
        # "Not answerable, but nothing is missing" contradicts itself. Later steps can still refuse.
        # If the user states a payment term, missing due dates are no reason to refuse.
        term = found.missing == "due_dates" and TERM_GIVEN.search(state["question"])
        if checks and not found.answerable and found.missing != "nothing" and not term:
            text = " ".join(part for part in (found.reason, found.closest_question) if part)
            update |= {
                "status": "refused", "answer": text, "evidence": [], "assumptions": [],
                "confidence": "high",
            }  # fmt: skip
        return update

    async def plan(state: State) -> State:
        prompt = prompts.PLAN.format(max_calls=MAX_CALLS)
        calls = await brain.choose("plan", offered, ask(prompt, state))
        if checks:
            calls = [step | {"args": set_filters(step, state)} for step in calls]
        # describe_data takes no filters: it lists the groups themselves.
        plain = [step for step in calls if step["name"] != "describe_data"]
        if plain and (gone := left_out(state["named"], plain)):
            note = f"Your calls {json.dumps(calls)} left out: {', '.join(gone)}. Send them again."
            again = await brain.choose("replan", offered, ask(prompt, state, note))
            calls = [step | {"args": set_filters(step, state)} for step in again] or calls
        return {"plan": calls[:MAX_CALLS]}

    async def plan_again(state: State) -> State:
        """The results did not fit the question. One more try with other tools."""
        used = json.dumps(state["plan"], ensure_ascii=False)
        note = (
            f"These calls did not answer the question: {used}. {state['draft']['text']}\n"
            "Choose a different tool."
        )
        prompt = prompts.PLAN.format(max_calls=2)
        calls = await brain.choose("replan", offered, ask(prompt, state, note))
        calls = [step | {"args": set_filters(step, state)} for step in calls]
        return {"plan": calls[:2], "replanned": True, "attempts": 0, "problems": []}

    async def run(state: State) -> State:
        results, errors, left = {}, [], MAX_CALLS
        for step in state["plan"]:
            if left == 0:
                break
            left -= 1
            result, error = await call(step["name"], step["args"])
            if result is None and left:
                left -= 1
                note = f"The call {json.dumps(step)} failed: {error}. Send one corrected call."
                prompt = prompts.PLAN.format(max_calls=1)
                fixed = await brain.choose("repair", offered, ask(prompt, state, note))
                if fixed:
                    result, error = await call(fixed[0]["name"], fixed[0]["args"])
            if result is None:
                errors.append(error)
            else:
                results[result["result_id"]] = result
        return {"results": state["results"] | results, "errors": state["errors"] + errors}

    async def write(state: State) -> State:
        language = state["scope"]["language"]
        if not state["results"]:
            return {"draft": {"text": "", "confidence": "low", "can_answer": True}, "attempts": 2}
        extra = [
            f"Results:\n{_data(list(state['results'].values()))}",
            f"The only references you may write:\n{offer(state['results'], language)}",
        ]
        if state.get("problems"):
            extra.append(
                f"Your last draft was rejected: {' '.join(state['problems'])}\n"
                f"Draft: {state['draft']['text']}"
            )
        used = {result["tool"] for result in state["results"].values()}
        about = {result.get("metric") for result in state["results"].values()}
        prompt = prompts.answer(prompts.LANGUAGE[language], used | about)
        draft = await brain.ask("answer", Draft, ask(prompt, state, *extra))
        written = draft.model_dump()
        if checks and draft.can_answer:
            tied = tie_numbers(draft.text, state["question"], state["results"], language)
            written["text"] = complete(tied, state["results"], language)
        return {"draft": written, "attempts": state["attempts"] + 1}

    async def check(state: State) -> State:
        if not state["results"]:
            return {"problems": ["no result"]}
        if not checks:
            return {"problems": []}
        kind = state["scope"]["kind"]
        text = state["draft"]["text"]
        if not state["draft"]["can_answer"]:
            # A refusal needs no evidence, but it must not contain an invented number either.
            loose = loose_numbers(text, state["question"])
            return {"problems": [f"No reference: {', '.join(loose)}."] if loose else []}

        def wrong(draft: str) -> list[str]:
            return find_problems(draft, state["question"], kind, state["results"], state["named"])

        problems = wrong(text)
        if problems and state["attempts"] >= 2:
            # The last try: keep the sentences that have evidence, if they are enough alone.
            kept = complete(
                supported(text, state["question"], state["results"]),
                state["results"],
                state["scope"]["language"],
            )
            if not wrong(kept):
                return {"problems": [], "draft": state["draft"] | {"text": kept}}
        return {"problems": problems}

    async def answer(state: State) -> State:
        language, results = state["scope"]["language"], state["results"]
        notes = [a for result in results.values() for a in result["assumptions"]]
        if any(not result["verified"] for result in results.values()):
            notes.insert(0, UNVERIFIED[language])
        done: State = {"assumptions": list(dict.fromkeys(notes)), "evidence": []}
        if state["problems"]:
            text = (FAILED if results else NO_RESULT)[language]
            return done | {"status": "failed", "answer": text, "confidence": "low"}
        try:
            text, evidence = fill(state["draft"]["text"], results, language)
        except UnknownReference:  # only possible without the checks
            text, evidence = state["draft"]["text"], []
        return done | {
            "status": "answered" if state["draft"]["can_answer"] else "refused",
            "answer": text,
            "evidence": [asdict(item) for item in evidence],
            "confidence": state["draft"]["confidence"],
        }

    async def propose(state: State) -> State:
        language, results = state["scope"]["language"], state["results"]
        prompt = prompts.PROPOSE.format(language=prompts.LANGUAGE[language])
        extra = [f"Answer: {state['answer']}", f"Results:\n{_data(list(results.values()))}"]
        for _ in range(2):
            draft = await brain.ask("propose", ProposalDraft, ask(prompt, state, *extra))
            both = f"{draft.title}\n{draft.body}"
            problems = find_problems(both, state["question"], "proposal", results)
            if not problems:
                return {
                    "proposal": {
                        "title": fill(draft.title, results, language)[0],
                        "body": fill(draft.body, results, language)[0],
                        "status": "waiting",
                    }
                }
            extra.append(f"Your last draft was rejected: {' '.join(problems)}")
        return {"proposal": {"status": "failed"}}

    async def approve(state: State) -> State:
        """Pause until a person approves, edits or rejects. Code after this runs only then."""
        draft = state["proposal"]
        decision = interrupt({"title": draft["title"], "body": draft["body"]})
        title = decision.get("title") or draft["title"]
        body = decision.get("body") or draft["body"]
        approved = decision["approved"] is True
        approval_id = store.decide(
            title, body, decision["person"], approved, decision.get("comment", "")
        )
        final = {"title": title, "body": body, "person": decision["person"]}
        if not approved:
            return {"proposal": final | {"status": "rejected"}}
        saved = await by_name["save_proposal"].ainvoke(
            {
                "name": "save_proposal", "id": "save", "type": "tool_call",
                "args": {"title": title, "body": body, "approval_id": approval_id},
            }
        )  # fmt: skip
        if saved.status == "error":
            return {"proposal": final | {"status": "failed"}}
        number = saved.artifact["structured_content"]["proposal_id"]
        return {"proposal": final | {"status": "saved", "proposal_id": number}}

    graph = StateGraph(State)
    for node in (scope, plan, plan_again, run, write, check, answer, propose, approve):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "scope")
    graph.add_conditional_edges("scope", lambda s: END if s.get("status") == "refused" else "plan")
    graph.add_edge("plan", "run")
    graph.add_edge("run", "write")
    graph.add_edge("write", "check")
    graph.add_edge("plan_again", "run")

    def after_check(state: State) -> str:
        unfit = state["results"] and not state["draft"]["can_answer"]
        if checks and unfit and not state["replanned"]:
            return "plan_again"
        return "write" if state["problems"] and state["attempts"] < 2 else "answer"

    graph.add_conditional_edges("check", after_check)
    graph.add_conditional_edges(
        "answer",
        lambda s: (
            "propose" if s["scope"]["kind"] == "proposal" and s["status"] == "answered" else END
        ),
    )
    graph.add_conditional_edges(
        "propose", lambda s: "approve" if s["proposal"]["status"] == "waiting" else END
    )
    graph.add_edge("approve", END)
    return graph.compile(checkpointer=checkpointer)
