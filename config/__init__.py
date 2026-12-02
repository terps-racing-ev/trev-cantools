"""Read and write application configuration over CAN."""

from .client import ConfigError, read_variable, write_variable

__all__ = ["ConfigError", "read_variable", "write_variable"]
