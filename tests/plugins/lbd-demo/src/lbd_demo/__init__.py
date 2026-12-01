"""LBD's test plugin (plan 30): one item in every place a plugin can use. For LBD's tests only.

Importing this package does nothing (a plugin's import must have no side effects). The functions
named in `lbd-plugin.toml` live in the modules beside it; until LBD's plugin support exists they
are placeholders that return fixed, made-up results.
"""
