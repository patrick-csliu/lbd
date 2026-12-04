"""The demo's reader (plan 30e, 3b): the same demo text table as the converter, opened read-only
in Explore without converting it. It hands LBD one dataset; LBD writes nothing next to the file."""

from .converter import dataset


def read(path, ctx=None):
    return dataset(path)
