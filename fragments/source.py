from dataclasses import dataclass
import re

from fragments.exceptions import ParsingError

WHITESPACE: re.Pattern[str] = re.compile(r"\s*")


@dataclass(slots=True, frozen=True)
class Source:
    content: str
    offset: int

    def eat(self, chars: int) -> "Source":
        return Source(self.content, self.offset + chars)

    def eat_whitespace(self) -> "tuple[Source, str]":
        result: re.Match[str] | None = WHITESPACE.match(self.content, self.offset)
        if result is None:
            return self, ""
        return Source(self.content, result.end()), result.group(0)

    def at_end(self) -> bool:
        return self.offset == len(self.content)

    def starts_with(self, string: str) -> bool:
        return self.content.startswith(string, self.offset)

    def start_matches(self, pattern: re.Pattern[str]) -> bool:
        return pattern.match(self.content, self.offset) is not None

    def optional_regex(self, pattern: re.Pattern[str]) -> "tuple[Source, str | None]":
        """Match the pattern at the current offset, return the source after the match and the matched text (if any)."""
        result: re.Match[str] | None = pattern.match(self.content, self.offset)
        if result is None:
            return self, None
        return Source(self.content, result.end()), result.group(0)

    def expect_regex(self, pattern: re.Pattern[str], label: str) -> "tuple[Source, str]":
        """Match the pattern at the current offset, return the source after the match and the matched text."""
        source, result = self.optional_regex(pattern)
        if result is None:
            raise ParsingError(f"Expected {label}", self.offset)
        return source, result

    def expect_string(self, string: str) -> "Source":
        """Expect the given string at the current offset, return the source after the string."""
        if not self.starts_with(string):
            raise ParsingError(f"Expected {string}", self.offset)
        return self.eat(len(string))

    @classmethod
    def from_string(cls, string: str) -> "Source":
        return Source(string, 0)
