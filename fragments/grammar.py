import re

from fragments.ast_nodes import (
    ASTChildrenSlot,
    ASTComponent,
    ASTComponentArgument,
    ASTComponentName,
    ASTControlNode,
    ASTCSSText,
    ASTDoctype,
    ASTFragment,
    ASTHTMLAttribute,
    ASTHTMLComment,
    ASTHTMLElement,
    ASTHTMLText,
    ASTInterpolation,
    ASTJSText,
    ASTModule,
    ASTPython,
    ASTHTMLChild,
    ASTScript,
    ASTStyle,
    ASTTemplate,
)
from fragments.exceptions import ParsingError
from fragments.source import Source

HTML_IDENTIFIER: re.Pattern[str] = re.compile(r"[a-zA-Z][a-zA-Z0-9_:.-]*")
HTML_ATTRIBUTE_NAME: re.Pattern[str] = re.compile(r"[a-zA-Z:-_][a-zA-Z0-9_:.-]*")
HTML_TEXT: re.Pattern[str] = re.compile(r"([\s\S]*?)(?=<|{{)")
HTML_COMMENT_CONTENT: re.Pattern[str] = re.compile(r"[\s\S]*?(?=-->)")
TEMPLATE_OPENING: re.Pattern[str] = re.compile(r"<Template(?![a-zA-Z0-9_])")
TEMPLATE_ATTRIBUTES: tuple[str, str] = ("if", "for")
COMPONENT_OPENING: re.Pattern[str] = re.compile(r"<[A-Z]")
COMPONENT_NAME: re.Pattern[str] = re.compile(r"[A-Z][a-zA-Z0-9_]*")
COMPONENT_ARGUMENT_NAME: re.Pattern[str] = re.compile(r"[a-zA-Z][a-zA-Z0-9_]*")
SCRIPT_OPENING: re.Pattern[str] = re.compile(r"<script(?![a-zA-Z0-9_:.-])")
SCRIPT_BODY: re.Pattern[str] = re.compile(r"[\s\S]*?(?=</script\s*>)")
SCRIPT_CLOSING: re.Pattern[str] = re.compile(r"</script\s*>")
STYLE_OPENING: re.Pattern[str] = re.compile(r"<style(?![a-zA-Z0-9_:.-])")
STYLE_BODY: re.Pattern[str] = re.compile(r"[\s\S]*?(?=</style\s*>)")
STYLE_CLOSING: re.Pattern[str] = re.compile(r"</style\s*>")
STRING_LITERAL_OPENING: re.Pattern[str] = re.compile("['\"]")
STRING_LITERAL: re.Pattern[str] = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')
INTERPOLATION_EXPRESSION: re.Pattern[str] = re.compile(r"([\s\S]*?)(?=\s*}})")
PYTHON: re.Pattern[str] = re.compile(r"([\s\S]*?)(?=<>|'''|\"\"\"|'|\"|#)|[\s\S]*$")
PYTHON_TRIPLE_DOUBLE_QUOTED_STRING: re.Pattern[str] = re.compile(r'"""([\s\S]*?)(?:"""|$)')
PYTHON_TRIPLE_SINGLE_QUOTED_STRING: re.Pattern[str] = re.compile(r"'''([\s\S]*?)(?:'''|$)")
PYTHON_SINGLE_QUOTED_STRING: re.Pattern[str] = re.compile(r"'(?:[^'\\]|\\.)*(?:'|$)")
PYTHON_DOUBLE_QUOTED_STRING: re.Pattern[str] = re.compile(r'"(?:[^"\\]|\\.)*(?:"|$)')
PYTHON_COMMENT: re.Pattern[str] = re.compile(r"#[^\n]*")


def expect_module(source: Source) -> tuple[Source, ASTModule]:
    """The top level of the recursive descent grammar."""
    children: list["ASTPython | ASTFragment"] = []
    source_start: int = source.offset
    while not source.at_end():
        if source.starts_with("<>"):
            source, fragment = expect_fragment(source)
            children.append(fragment)
        else:
            source, python = expect_python(source)
            children.append(python)
    return source, ASTModule(source_start, source.offset, children)


def expect_python(source: Source) -> tuple[Source, ASTPython]:
    """Vanilla Python code."""
    source_start: int = source.offset
    python: str = ""

    while not source.starts_with("<>") and not source.at_end():
        source, next_python = source.expect_regex(PYTHON, "python source")
        python += next_python
        if source.starts_with('"""'):
            source, next_python = source.expect_regex(PYTHON_TRIPLE_DOUBLE_QUOTED_STRING, "python source")
            python += next_python
        elif source.starts_with("'''"):
            source, next_python = source.expect_regex(PYTHON_TRIPLE_SINGLE_QUOTED_STRING, "python source")
            python += next_python
        elif source.starts_with("'"):
            source, next_python = source.expect_regex(PYTHON_SINGLE_QUOTED_STRING, "python source")
            python += next_python
        elif source.starts_with('"'):
            source, next_python = source.expect_regex(PYTHON_DOUBLE_QUOTED_STRING, "python source")
            python += next_python
        elif source.starts_with("#"):
            source, next_python = source.expect_regex(PYTHON_COMMENT, "python source")
            python += next_python

    return source, ASTPython(source_start, source.offset, python)


def expect_fragment(source: Source) -> tuple[Source, ASTFragment]:
    """A fragment - the top level of things created by this library."""
    source_start: int = source.offset
    source = source.expect_string("<>")

    children: list[ASTHTMLChild] = []
    while not source.starts_with("</>"):
        source_after_whitespace, _ = source.eat_whitespace()
        if source_after_whitespace.starts_with("<"):
            source = source_after_whitespace
        if source.starts_with("</>"):
            break
        source, child = expect_child(source)
        children.append(child)

    source, _ = source.eat_whitespace()
    source = source.expect_string("</>")
    source_end: int = source.offset

    return source, ASTFragment(source_start, source_end, children)


def expect_children_slot(source: Source) -> tuple[Source, ASTChildrenSlot]:
    source_start = source.offset
    source = source.expect_string("<Children... />")
    return source, ASTChildrenSlot(source_start, source.offset)


def expect_child(source: Source) -> tuple[Source, ASTHTMLChild]:
    """Any HTML / functional block that might appear as part of the fragment."""
    if source.starts_with("<!DOCTYPE html>"):
        source, doctype = expect_doctype(source)
        return source, doctype

    if source.starts_with("<!--"):
        source, html_comment = expect_html_comment(source)
        return source, html_comment

    if source.starts_with("<Children... />"):
        source, children_slot = expect_children_slot(source)
        return source, children_slot

    if source.start_matches(TEMPLATE_OPENING):
        source, template = expect_template(source)
        return source, template

    if source.start_matches(COMPONENT_OPENING):
        source, component = expect_component(source)
        return source, component

    if source.start_matches(SCRIPT_OPENING):
        source, script = expect_script(source)
        return source, script

    if source.start_matches(STYLE_OPENING):
        source, style = expect_style(source)
        return source, style

    if source.starts_with("<"):
        source, html_element = expect_html_element(source)
        return source, html_element

    if source.starts_with("{{"):
        source, interpolation = expect_interpolation(source)
        return source, interpolation

    source, html_text = expect_html_text(source)
    return source, html_text


def expect_template(source: Source) -> tuple[Source, ASTTemplate | ASTControlNode[ASTTemplate]]:
    """The `<Template>` meta element, which only exists to carry `if` and `for` without rendering a wrapping element."""
    source_start = source.offset
    source, _ = source.expect_regex(TEMPLATE_OPENING, "<Template")
    source, _ = source.eat_whitespace()

    attributes: dict[str, ASTInterpolation] = {}
    while not source.starts_with(">") and not source.starts_with("/>"):
        attribute_source_start = source.offset
        source, attribute_name = source.expect_regex(HTML_ATTRIBUTE_NAME, "attribute name")
        if attribute_name not in TEMPLATE_ATTRIBUTES:
            raise ParsingError(f"<Template> only accepts if and for attributes, found {attribute_name!r}", attribute_source_start)
        source = source.expect_string("=")
        if not source.starts_with("{{"):
            raise ParsingError(f"<Template> attribute {attribute_name!r} must be an interpolation", source.offset)
        source, interpolation = expect_interpolation(source)
        attributes[attribute_name] = interpolation
        source, _ = source.eat_whitespace()

    if source.starts_with("/>"):
        raise ParsingError("<Template> cannot be self-closing", source.offset)

    source = source.expect_string(">")
    source, children = expect_children(source)
    closing_source_start = source.offset
    source = source.expect_string("</")
    source, _ = source.eat_whitespace()
    source, closing_name = source.expect_regex(HTML_IDENTIFIER, "element name")

    if closing_name != "Template":
        raise ParsingError(f"Element closed ({closing_name!r}) is not the same as currently opened element ('Template')", closing_source_start)

    source, _ = source.eat_whitespace()
    source = source.expect_string(">")

    return source, ASTControlNode[ASTTemplate].wrap_child(
        ASTTemplate(source_start, source.offset, children),
        attributes.get("if"),
        attributes.get("for"),
    )


def expect_component(source: Source) -> tuple[Source, ASTComponent | ASTControlNode[ASTComponent]]:
    """An pseudo-element that actually resolves into a user-defined function call."""
    source_start = source.offset
    source = source.expect_string("<")
    source, name = expect_component_name(source)
    source, _ = source.eat_whitespace()

    arguments: dict[str, ASTComponentArgument] = {}
    while not source.starts_with(">") and not source.starts_with("/>"):
        argument_source_start = source.offset
        source, argument_name = source.expect_regex(COMPONENT_ARGUMENT_NAME, "python argument name")
        source = source.expect_string("=")
        string_literal, interpolation = None, None
        if source.start_matches(STRING_LITERAL_OPENING):
            source, string_literal = expect_string_literal(source)
        elif source.starts_with("{{"):
            source, interpolation = expect_interpolation(source)
        arguments[argument_name] = ASTComponentArgument(argument_source_start, source.offset, argument_name, string_literal, interpolation)
        source, _ = source.eat_whitespace()

    if_argument = arguments.pop("if") if "if" in arguments else None
    for_argument = arguments.pop("for") if "for" in arguments else None

    if source.starts_with("/>"):
        source = source.expect_string("/>")
        return source, ASTControlNode[ASTComponent].wrap_child(
            ASTComponent(source_start, source.offset, name, arguments, [], self_closing=True),
            if_argument.interpolation if if_argument is not None else None,
            for_argument.interpolation if for_argument is not None else None,
        )

    source = source.expect_string(">")
    source, children = expect_children(source)
    source = source.expect_string("</")
    source, closing_name = expect_component_name(source)
    source, _ = source.eat_whitespace()
    source = source.expect_string(">")

    if name.name != closing_name.name:
        raise ParsingError(f"Element closed ({closing_name.name}) is not the same as currently opened element ({name.name})", source.offset)

    return source, ASTControlNode[ASTComponent].wrap_child(
        ASTComponent(source_start=source_start, source_end=source.offset, name=name, arguments=arguments, children=children, self_closing=False),
        if_argument.interpolation if if_argument is not None else None,
        for_argument.interpolation if for_argument is not None else None,
    )


def expect_component_name(source: Source) -> tuple[Source, ASTComponentName]:
    """An identifier corresponding with a Python function."""
    source_start = source.offset
    source, name = source.expect_regex(COMPONENT_NAME, "component name")
    return source, ASTComponentName(source_start, source.offset, name)


def expect_doctype(source: Source) -> tuple[Source, ASTDoctype]:
    source_start = source.offset
    source = source.expect_string("<!DOCTYPE html>")
    return source, ASTDoctype(source_start, source.offset)


def expect_html_comment(source: Source) -> tuple[Source, ASTHTMLComment]:
    source_start = source.offset
    source = source.expect_string("<!--")
    source, content = source.expect_regex(HTML_COMMENT_CONTENT, "comment content")
    source = source.expect_string("-->")
    return source, ASTHTMLComment(source_start, source.offset, content)


def expect_html_element(source: Source) -> tuple[Source, ASTHTMLElement | ASTControlNode[ASTHTMLElement]]:
    """An HTML element that may appear in the fragment tree."""
    element_source_start = source.offset
    source = source.expect_string("<")
    source, _ = source.eat_whitespace()
    source, name = source.expect_regex(HTML_IDENTIFIER, "element name")
    source, _ = source.eat_whitespace()
    source, attributes = expect_html_attributes(source)

    if_attribute = attributes.pop("if") if "if" in attributes else None
    for_attribute = attributes.pop("for") if "for" in attributes else None

    if source.starts_with("/>"):
        source = source.expect_string("/>")
        html_element = ASTControlNode[ASTHTMLElement].wrap_child(
            ASTHTMLElement(element_source_start, source.offset, name, attributes, [], True),
            if_attribute.interpolation if if_attribute is not None else None,
            for_attribute.interpolation if for_attribute is not None else None,
        )
        return source, html_element

    source = source.expect_string(">")
    source, _ = source.eat_whitespace()
    source, children = expect_children(source)
    source = source.expect_string("</")
    source, _ = source.eat_whitespace()
    source, closing_name = source.expect_regex(HTML_IDENTIFIER, "element name")

    if name != closing_name:
        raise ParsingError(f"Element closed ({closing_name!r}) is not the same as currently opened element ({name!r})", source.offset)

    source, _ = source.eat_whitespace()
    source = source.expect_string(">")

    html_element = ASTControlNode[ASTHTMLElement].wrap_child(
        ASTHTMLElement(element_source_start, source.offset, name, attributes, children, False),
        if_attribute.interpolation if if_attribute is not None else None,
        for_attribute.interpolation if for_attribute is not None else None,
    )
    return source, html_element


def expect_html_attributes(source: Source) -> tuple[Source, dict[str, ASTHTMLAttribute]]:
    """The attributes of an HTML opening tag, up to (but not including) the closing `>` or `/>`."""
    attributes: dict[str, ASTHTMLAttribute] = {}
    while not (source.starts_with(">") or source.starts_with("/>")):
        attribute_source_start = source.offset
        source, attribute_name = source.expect_regex(HTML_ATTRIBUTE_NAME, "attribute name")
        if not source.starts_with("="):
            attribute = ASTHTMLAttribute(attribute_source_start, source.offset, attribute_name, None, None)
            attributes[attribute_name] = attribute
            source, _ = source.eat_whitespace()
            continue
        source = source.expect_string("=")

        if source.starts_with('"'):
            source, string_literal = expect_string_literal(source)
            attribute = ASTHTMLAttribute(attribute_source_start, source.offset, attribute_name, string_literal, None)
            attributes[attribute_name] = attribute
        elif source.starts_with("{{"):
            source, interpolation = expect_interpolation(source)
            attribute = ASTHTMLAttribute(attribute_source_start, source.offset, attribute_name, None, interpolation)
            attributes[attribute_name] = attribute

        source, _ = source.eat_whitespace()

    return source, attributes


def expect_script(source: Source) -> tuple[Source, ASTScript | ASTControlNode[ASTScript]]:
    """A `<script>` element. Its body is raw JavaScript, passed through verbatim up to the closing `</script>`."""
    source_start = source.offset
    source, _ = source.expect_regex(SCRIPT_OPENING, "<script")
    source, _ = source.eat_whitespace()
    source, attributes = expect_html_attributes(source)

    if_attribute = attributes.pop("if") if "if" in attributes else None
    for_attribute = attributes.pop("for") if "for" in attributes else None

    if source.starts_with("/>"):
        source = source.expect_string("/>")
        return source, ASTControlNode[ASTScript].wrap_child(
            ASTScript(source_start, source.offset, attributes, None),
            if_attribute.interpolation if if_attribute is not None else None,
            for_attribute.interpolation if for_attribute is not None else None,
        )

    source = source.expect_string(">")
    body_start: int = source.offset
    source, body_text = source.optional_regex(SCRIPT_BODY)
    if body_text is None:
        raise ParsingError("Unclosed <script> element", source_start)

    body = ASTJSText(body_start, source.offset, body_text)
    source, _ = source.expect_regex(SCRIPT_CLOSING, "</script>")

    return source, ASTControlNode[ASTScript].wrap_child(
        ASTScript(source_start, source.offset, attributes, body),
        if_attribute.interpolation if if_attribute is not None else None,
        for_attribute.interpolation if for_attribute is not None else None,
    )


def expect_style(source: Source) -> tuple[Source, ASTStyle | ASTControlNode[ASTStyle]]:
    """A `<style>` element. Its body is raw CSS, passed through verbatim up to the closing `</style>`."""
    source_start = source.offset
    source, _ = source.expect_regex(STYLE_OPENING, "<style")
    source, _ = source.eat_whitespace()
    source, attributes = expect_html_attributes(source)

    if_attribute = attributes.pop("if") if "if" in attributes else None
    for_attribute = attributes.pop("for") if "for" in attributes else None

    if source.starts_with("/>"):
        source = source.expect_string("/>")
        return source, ASTControlNode[ASTStyle].wrap_child(
            ASTStyle(source_start, source.offset, attributes, None),
            if_attribute.interpolation if if_attribute is not None else None,
            for_attribute.interpolation if for_attribute is not None else None,
        )

    source = source.expect_string(">")
    body_start: int = source.offset
    source, body_text = source.optional_regex(STYLE_BODY)
    if body_text is None:
        raise ParsingError("Unclosed <style> element", source_start)

    body = ASTCSSText(body_start, source.offset, body_text)
    source, _ = source.expect_regex(STYLE_CLOSING, "</style>")

    return source, ASTControlNode[ASTStyle].wrap_child(
        ASTStyle(source_start, source.offset, attributes, body),
        if_attribute.interpolation if if_attribute is not None else None,
        for_attribute.interpolation if for_attribute is not None else None,
    )


def expect_children(source: Source) -> tuple[Source, list[ASTHTMLChild]]:
    children: list[ASTHTMLChild] = []
    source, _ = source.eat_whitespace()
    while not source.starts_with("</"):
        source, child = expect_child(source)
        children.append(child)
        source_after_whitespace, _ = source.eat_whitespace()
        if source_after_whitespace.starts_with("<"):
            source = source_after_whitespace
    return source, children


def expect_interpolation(source: Source) -> tuple[Source, ASTInterpolation]:
    """An interpolation block."""
    source_start = source.offset
    source = source.expect_string("{{")
    source, _ = source.eat_whitespace()
    expression_start = source.offset
    source, expression = source.expect_regex(INTERPOLATION_EXPRESSION, "expression")
    source, _ = source.eat_whitespace()
    source = source.expect_string("}}")
    return source, ASTInterpolation(source_start, source.offset, expression_start, expression)


def expect_html_text(source: Source) -> tuple[Source, ASTHTMLText]:
    """Text as the child of an HTML expression."""
    source_start = source.offset
    source, text = source.expect_regex(HTML_TEXT, "text")
    return source, ASTHTMLText(source_start, source.offset, text)


def expect_string_literal(source: Source) -> tuple[Source, str]:
    return source.expect_regex(STRING_LITERAL, "string literal")
