"""Tests for spec_open_lines.py: the "פתוח" lines written from the open issues."""

import pytest
import spec_open_lines

SPEC = """# Pipeline

## Stage one

### S-1.1 · New part
The text.

### S-1.2 · Open part
**מצב:** פתוח (#5)

The text.

### S-1.3 · Done part
**מצב:** Done (#12)

### S-1.4 · Out of scope
**מצב:** מחוץ להיקף

```markdown
### S-1.9 · an example inside a code block is no part
```
"""


def test_part_without_a_line_gets_one():
    new = spec_open_lines.write(SPEC, {"S-1.1": [30]})
    assert "### S-1.1 · New part\n**מצב:** פתוח (#30)\nThe text." in new


def test_line_of_a_closed_issue_is_replaced():
    new = spec_open_lines.write(SPEC, {"S-1.2": [31]})
    assert "### S-1.2 · Open part\n**מצב:** פתוח (#31)\n\nThe text." in new
    assert "#5" not in new


def test_several_issues_in_rising_order():
    new = spec_open_lines.write(SPEC, {"S-1.1": [33, 30, 33]})
    assert "**מצב:** פתוח (#30, #33)" in new


@pytest.mark.parametrize("part_id", ["S-1.3", "S-1.4", "S-1.9"])
def test_done_out_and_example_untouched(part_id):
    assert spec_open_lines.write(SPEC, {part_id: [40]}) == SPEC


@pytest.mark.parametrize("pointed", [{}, {"S-1.1": []}, {"S-1.2": []}])
def test_part_without_an_open_issue_untouched(pointed):
    assert spec_open_lines.write(SPEC, pointed) == SPEC


def test_every_part_at_once_keeps_the_rest():
    new = spec_open_lines.write(SPEC, {"S-1.1": [30], "S-1.2": [31]})
    assert new.count("**מצב:** פתוח") == 2
    assert new.endswith(SPEC.split("### S-1.3", 1)[1])
