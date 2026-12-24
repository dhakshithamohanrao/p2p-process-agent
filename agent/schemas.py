"""What the language model is asked to return at each step."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Gap = Literal[
    "nothing", "due_dates", "payment", "approvers", "euro_savings", "invoice_matching", "people",
    "outside", "",
]  # fmt: skip


class Scope(BaseModel):
    """Can the data answer this question?"""

    # The reasoning comes before the decision, because small models decide first and justify later.
    model_config = ConfigDict(json_schema_extra={"required": [
        "needs", "missing", "language", "answerable", "kind", "reason", "closest_question",
    ]})  # fmt: skip

    needs: str = Field(default="", description="What the question asks for, in a few words")
    missing: Gap = Field(
        default="", description="The one listed gap that the question itself asks for, or nothing"
    )
    language: Literal["en", "de"] = Field(description="Language of the question")
    answerable: bool
    kind: Literal["fact", "cause", "lateness", "proposal"] = Field(
        description="cause: asks why, or whether something leads to longer waits. "
        "lateness: asks about late or overdue invoices. proposal: asks for a change or action."
    )
    reason: str = Field(description="If not answerable: what is missing in the data. Else empty.")
    closest_question: str = Field(
        description="If not answerable: the closest question the data can answer. Else empty."
    )


class Draft(BaseModel):
    """An answer in which every number is a reference."""

    can_answer: bool = Field(
        default=True, description="false if the results cannot answer the question"
    )
    text: str = Field(description="Two to five sentences. Every number is {{result_id.field}}.")
    confidence: Literal["high", "medium", "low"]


class ProposalDraft(BaseModel):
    title: str = Field(max_length=200)
    body: str = Field(description="Problem, evidence, change, risk, how to measure success.")
