from examples.workbench.outline import Heading, application, headings
from tubame import Size


def test_markdown_headings() -> None:
    source = "# A\n~~~py\n# not a title\n~~~~\n   ## B ###\n    # ignored\n\n```\n# ignored\n```"
    assert headings(tuple(source.splitlines())) == (Heading(1, "A"), Heading(5, "B"))
    assert "No matching headings" in "".join(application("none").start().lines(Size(46, 15)))
