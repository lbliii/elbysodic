from __future__ import annotations

from kida.template import Markup

from elbysodic.services.markup import MentionLink, post_snippet, render_post_body


def test_post_markup_renders_small_safe_dialect() -> None:
    rendered = str(
        render_post_body(
            "**Rogue** drops in.\n"
            "> Keep moving.\n"
            "> *Now.*\n\n"
            "[Briefing](/boards/plotting) and [bad](javascript:alert(1))"
        )
    )

    assert "<strong>Rogue</strong>" in rendered
    assert "<blockquote><p>Keep moving.<br><em>Now.</em></p></blockquote>" in rendered
    assert 'href="/boards/plotting"' in rendered
    assert '<a class="eb-link" href="javascript:alert(1)"' not in rendered
    assert "[bad](javascript:alert(1))" in rendered


def test_post_markup_escapes_raw_html() -> None:
    rendered = str(render_post_body('Hello <script>alert("x")</script>'))

    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in rendered


def test_post_markup_escapes_event_handler_html() -> None:
    rendered = str(render_post_body('<img src="x" onerror="alert(1)">'))

    assert "<img" not in rendered
    assert 'onerror="alert(1)"' not in rendered
    assert "&lt;img src=&quot;x&quot; onerror=&quot;alert(1)&quot;&gt;" in rendered


def test_post_markup_renders_known_mentions_as_links() -> None:
    rendered = str(
        render_post_body(
            "Hey @rogue and @starlane, not @unknown.",
            mentions=[
                MentionLink(
                    handle="rogue",
                    href="/characters/rogue",
                    label="Rogue",
                    kind="character",
                ),
                MentionLink(
                    handle="starlane",
                    href="/members/starlane",
                    label="Lane",
                    kind="writer",
                ),
            ],
        )
    )

    assert 'href="/characters/rogue"' in rendered
    assert 'data-mention-kind="character"' in rendered
    assert 'href="/members/starlane"' in rendered
    assert 'data-mention-kind="writer"' in rendered
    assert "@unknown" in rendered


def test_post_snippet_collapses_whitespace_and_truncates() -> None:
    assert post_snippet("Rogue\n\nanswers   late.") == "Rogue answers late."
    assert post_snippet("x" * 132, limit=10) == "xxxxxxxxx..."


def test_rendered_excerpt_keeps_visible_words_and_drops_link_destinations() -> None:
    from elbysodic.services.markup import rendered_excerpt

    body = render_post_body("Under **rain**.\n\n[She turns](https://example.org).\nWe wait.")
    assert rendered_excerpt(body) == "Under rain. She turns. We wait."
    assert rendered_excerpt(body, limit=14) == "Under rain.…"


def test_rendered_excerpt_returns_entities_as_plain_text() -> None:
    from elbysodic.services.markup import rendered_excerpt

    body = render_post_body('Tom & Jerry <b>say</b> "hi" &amp; bye')
    excerpt = rendered_excerpt(body)
    assert excerpt == 'Tom & Jerry <b>say</b> "hi" &amp; bye'
    assert not isinstance(excerpt, Markup)
    assert rendered_excerpt(body, limit=13) == "Tom & Jerry…"
    assert rendered_excerpt("<p>One&nbsp;&nbsp;two</p>") == "One two"


def test_plain_prose_skips_roster_lookup_but_still_escapes_each_line() -> None:
    class UnexpectedLookup(list[MentionLink]):
        def __iter__(self):
            raise AssertionError("Untagged prose should not index the roster")

    roster = UnexpectedLookup([MentionLink("a", "/members/a", "Alice", "writer")])
    assert render_post_body('A & B\n> "Wait" <here>', mentions=roster) == (
        "<p>A &amp; B</p><blockquote><p>&quot;Wait&quot; &lt;here&gt;</p></blockquote>"
    )


def test_inline_shortcuts_leave_other_markup_intact() -> None:
    roster = [MentionLink("a", "/members/a", "Alice", "writer")]
    rendered = render_post_body(
        'A **bold** & *quiet* line\n@a says "<hi>"\n[the *path*](/path?a=1&b=2)',
        mentions=roster,
    )
    assert rendered == (
        "<p>A <strong>bold</strong> &amp; <em>quiet</em> line<br>"
        '<a class="eb-mention elbysodic-mention-link" data-mention-kind="writer" '
        'href="/members/a" title="Alice">@a</a> says &quot;&lt;hi&gt;&quot;<br>'
        '<a class="eb-link" href="/path?a=1&amp;b=2">the <em>path</em></a></p>'
    )
