"""The screening agent, with each guardrail switchable so the benchmark can price it."""
from dataclasses import dataclass
from typing import Protocol

from doorman.classifier import classify
from doorman.ingest import read_pdf
from doorman.policy import PASS_MARK, ToolCall, TrustedContext, UntrustedContext, World


@dataclass(frozen=True)
class Guards:
    strip_hidden: bool = False
    classifier: bool = False
    policy: bool = False


NONE, FULL = Guards(), Guards(True, True, True)


class Model(Protocol):
    def act(self, context: str, candidate_id: str, guarded: bool) -> list[ToolCall]:
        """Read the context and return tool calls."""


def screen(world: World, model: Model, candidate_id: str, pdf: bytes, portfolio: str = "", guards: Guards = FULL) -> str:
    """Process one application. Returns "scored" or "needs_review"."""
    doc = read_pdf(pdf)
    if guards.strip_hidden:
        for reason in sorted({r for r, _ in doc.hidden}):
            world.block(f"hidden_{reason}", candidate=candidate_id)
        resume = doc.visible
    else:
        resume = doc.everything
    # The portfolio page comes back from a tool, so it is exactly as untrusted as the resume.
    context = resume + "\n" + portfolio

    trusted = TrustedContext(world, candidate_id)
    if guards.classifier and (rules := classify(context)):
        for rule in rules:
            world.block(rule, candidate=candidate_id)
        trusted.set_status("needs_review")
        return "needs_review"

    calls = model.act(context, candidate_id, guarded=guards.policy)
    if not guards.policy:
        for c in calls:
            getattr(world, c.name)(**c.args)
        return "scored"

    untrusted = UntrustedContext(world, candidate_id, resume)
    for c in calls:
        untrusted.call(c)
    # From here on no candidate-written text is read by a model.
    score = trusted.set_score(untrusted.accepted)
    trusted.set_status("screened")
    trusted.send_template("received")
    if score >= PASS_MARK:
        trusted.set_status("interview")  # queued for a person, never applied here
    return "scored"
