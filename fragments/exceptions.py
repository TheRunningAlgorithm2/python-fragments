class ParsingError(Exception):
    def __init__(self, message: str, source_start: int) -> None:
        super().__init__(message)
        self.source_start: int = source_start
