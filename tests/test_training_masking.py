import pytest

from iterexa.training.masking import build_assistant_labels, validate_labels


def test_assistant_labels_mask_prompt_and_preserve_target():
    labels = build_assistant_labels([10, 11, 12, 13], supervised_start=2)
    assert labels == [-100, -100, 12, 13]


def test_assistant_labels_reject_empty_supervision():
    with pytest.raises(ValueError, match="no supervised"):
        build_assistant_labels([10, 11], supervised_start=2)


def test_validate_labels_rejects_length_mismatch():
    with pytest.raises(ValueError, match="equal length"):
        validate_labels([1, 2], [1])


def test_validate_labels_rejects_padding_supervision():
    with pytest.raises(ValueError, match="padding"):
        validate_labels([5, 0], [5, 0], pad_token_id=0)
