from typing import Iterable


IGNORE_INDEX = -100


def build_assistant_labels(
    input_ids: list[int],
    supervised_start: int,
) -> list[int]:
    if supervised_start < 0:
        raise ValueError("supervised_start must be non-negative")
    if supervised_start > len(input_ids):
        raise ValueError("supervised_start exceeds tokenized input length")

    labels = [IGNORE_INDEX] * supervised_start + list(input_ids[supervised_start:])
    supervised_count = sum(label != IGNORE_INDEX for label in labels)
    if supervised_count == 0:
        raise ValueError("training record has no supervised target tokens")
    return labels


def validate_labels(
    input_ids: Iterable[int],
    labels: Iterable[int],
    pad_token_id: int | None = None,
) -> dict:
    input_values = list(input_ids)
    label_values = list(labels)
    if len(input_values) != len(label_values):
        raise ValueError("input_ids and labels must have equal length")

    supervised = sum(label != IGNORE_INDEX for label in label_values)
    if supervised == 0:
        raise ValueError("training batch has no supervised target tokens")
    if pad_token_id is not None:
        padded_supervised = sum(
            label != IGNORE_INDEX and token == pad_token_id
            for token, label in zip(input_values, label_values)
        )
        if padded_supervised:
            raise ValueError("padding tokens must not be supervised")

    return {
        "input_tokens": len(input_values),
        "supervised_tokens": supervised,
        "masked_tokens": len(label_values) - supervised,
    }
