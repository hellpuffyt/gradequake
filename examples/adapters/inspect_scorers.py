"""Built-in scorers of inspect-ai (MIT), called without running an evaluation."""

from collections.abc import Callable
from typing import Any

from inspect_ai.model import ChatMessageUser, ModelName, ModelOutput
from inspect_ai.scorer import Scorer, Target, answer, includes, match, math
from inspect_ai.solver import TaskState


def adapt(scorer: Scorer) -> Callable[[str, str], Any]:
    async def score(completion: str, target: str) -> Any:
        state = TaskState(
            model=ModelName("mockllm/model"),
            sample_id=1,
            epoch=1,
            input="question",
            messages=[ChatMessageUser(content="question")],
            output=ModelOutput.from_content("mockllm/model", completion),
        )
        return await scorer(state, Target(target))

    return score


answer_letter = adapt(answer("letter"))
answer_word = adapt(answer("word"))
answer_line = adapt(answer("line"))
math_expression = adapt(math())
match_numeric = adapt(match(numeric=True))
match_text = adapt(match())
includes_text = adapt(includes())
